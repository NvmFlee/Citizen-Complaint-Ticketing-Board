from datetime import timedelta
from pathlib import Path
import json
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, send_from_directory, current_app
from flask_login import current_user, login_required
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from extensions import db, limiter
from models import Complaint, Region, StatusHistory, SupportVote, ComplaintPhoto, Notification, utcnow
from services.workflow import CATEGORIES, STATUSES, recalculate, set_status, can_confirm, notify_admins, audit, notify, invalidate_briefs, delete_report, mark_support_origin
from services.ai_priority import analyse, check_photo
from services.uploads import store_photos
from routes.common import role_required, visible_complaint, my_query, scoped_query

bp = Blueprint('citizen', __name__)

FORM_FIELDS = ('title', 'description', 'category', 'area_id', 'campus_part_id', 'latitude', 'longitude', 'accurate')
EDIT_FIELDS = ('title', 'description', 'category', 'area_id', 'campus_part_id', 'latitude', 'longitude')


def _form_values(item=None):
    if request.method == 'POST':
        return {field: request.form.get(field, '') for field in FORM_FIELDS}
    if item:
        return {field: '' if field == 'accurate' or getattr(item, field, None) is None else str(getattr(item, field)) for field in FORM_FIELDS}
    values = {field: '' for field in FORM_FIELDS}
    values.update(category='Other', area_id=str(current_user.area_id or ''))
    return values


def _form_context(item=None, values=None):
    areas = Region.query.filter_by(level='area', active=True).order_by(Region.id).all()
    parts = Region.query.filter_by(level='campus_part', active=True).all()
    # A retired area/part may remain selected for an existing report.
    if item and item.area and item.area not in areas:
        areas.append(item.area)
    if item and item.campus_part and item.campus_part not in parts:
        parts.append(item.campus_part)
    shared = [report for report in item.merged_reports if report.status != 'deleted'] if item else []
    return {'areas': areas, 'parts': parts, 'editing': item is not None, 'item': item, 'form_values': values if values is not None else _form_values(item), 'has_shared_reports': bool(shared), 'existing_photos': [photo for photo in item.photos if photo.kind == 'before'] if item else [], 'selected_remove_photo_ids': request.form.getlist('remove_photo_ids') if request.method == 'POST' else []}


def _parse_id(value):
    try:
        number = int(value)
        return number if number > 0 else None
    except (TypeError, ValueError):
        return None


def _validate_complaint(values, item=None):
    errors = []
    title = values['title'].strip()
    description = values['description'].strip()
    category = values['category']
    area_id = _parse_id(values['area_id'])
    area = db.session.get(Region, area_id) if area_id else None
    part_id = _parse_id(values['campus_part_id'])
    part = db.session.get(Region, part_id) if part_id else None
    if not 8 <= len(title) <= 150: errors.append('Use a title between 8 and 150 characters.')
    if not 20 <= len(description) <= 4000: errors.append('Describe the issue in 20–4,000 characters.')
    if category not in CATEGORIES: errors.append('Choose a valid category.')
    if not area or area.level != 'area' or (not area.active and (not item or item.area_id != area.id)):
        errors.append('Choose an active area.')
    if values['campus_part_id'] and (not part or part.level != 'campus_part' or not area or part.parent_id != area.id or (not part.active and (not item or item.campus_part_id != part.id))):
        errors.append('Choose a campus part within the selected area.')
    latitude = longitude = None
    lat_s, lng_s = values['latitude'].strip(), values['longitude'].strip()
    if lat_s or lng_s:
        try:
            latitude, longitude = float(lat_s), float(lng_s)
            if not 28.2 <= latitude <= 29.0 or not 76.9 <= longitude <= 78.0: raise ValueError()
        except ValueError:
            errors.append('Place your map pin within the Ghaziabad region.')
    if values['accurate'].lower() not in ('on', 'yes', 'true', '1'):
        errors.append('Confirm that this is an accurate report.')
    if item and any(report.status != 'deleted' for report in item.merged_reports):
        if area_id != item.area_id or category != item.category:
            errors.append('The area and category cannot change while other reports are linked to this complaint.')
    data = {'title': title, 'description': description, 'category': category, 'area_id': area_id, 'campus_part_id': part_id, 'latitude': latitude, 'longitude': longitude, 'area': area, 'campus_part': part}
    return data, errors


def _owned_complaint(ticket):
    return Complaint.query.filter(Complaint.ticket == ticket, Complaint.citizen_id == current_user.id, Complaint.status != 'deleted').first_or_404()


def _remove_upload_files(filenames):
    folder = Path(current_app.config['UPLOAD_FOLDER']).resolve()
    for filename in set(filenames):
        if not filename or Path(filename).name != filename or filename in ('.', '..'):
            continue
        path = (folder / filename).resolve()
        if path.parent != folder:
            continue
        try:
            path.unlink(missing_ok=True)
        except OSError:
            current_app.logger.warning('An unlinked complaint image could not be removed from local storage.')


def _pending_upload_names(item):
    return [photo.filename for photo in db.session.new if isinstance(photo, ComplaintPhoto) and photo.complaint_id == item.id]


def _snapshot(item):
    result = {field: getattr(item, field) for field in EDIT_FIELDS}
    result.update(status=item.status, before_photo_ids=sorted(photo.id for photo in item.photos if photo.kind == 'before'))
    return result


@bp.get('/portal')
@role_required('citizen')
def dashboard():
    items = my_query().order_by(Complaint.created_at.desc()).limit(5).all()
    counts = {status: my_query().filter_by(status=status).count() for status in STATUSES}
    community = scoped_query().filter(Complaint.merged_into_id.is_(None), Complaint.status.in_(['submitted', 'in_progress', 'reopened'])).order_by(Complaint.priority_score.desc()).limit(3).all()
    return render_template('citizen/dashboard.html', items=items, counts=counts, community=community)


def filtered(query):
    status, category, search = request.args.get('status', ''), request.args.get('category', ''), request.args.get('q', '').strip()[:150]
    if status in STATUSES: query = query.filter_by(status=status)
    if category in CATEGORIES: query = query.filter_by(category=category)
    if search:
        safe = search.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
        query = query.filter(or_(Complaint.title.ilike(f'%{safe}%', escape='\\'), Complaint.ticket.ilike(f'%{safe}%', escape='\\')))
    if request.args.get('sort') == 'priority':
        query = query.order_by(Complaint.priority_score.desc(), Complaint.created_at)
    else:
        query = query.order_by(Complaint.created_at.desc())
    return query.paginate(page=max(1, request.args.get('page', 1, type=int)), per_page=12, error_out=False)


@bp.get('/my-complaints')
@role_required('citizen')
def complaints():
    return render_template('complaints/list.html', pagination=filtered(my_query()), community=False, admin=False)


@bp.get('/community')
@role_required('citizen')
def community():
    return render_template('complaints/list.html', pagination=filtered(scoped_query().filter(Complaint.merged_into_id.is_(None))), community=True, admin=False)


@bp.route('/complaints/new', methods=['GET', 'POST'])
@role_required('citizen')
def new_complaint():
    values = _form_values()
    if request.method == 'POST':
        # Removed reports still count toward the submission limit.
        count = Complaint.query.filter(Complaint.citizen_id == current_user.id, Complaint.created_at >= utcnow() - timedelta(hours=1)).count()
        if count >= current_app.config['COMPLAINTS_PER_HOUR']:
            abort(429, description='You can submit up to five complaints per hour. Support an existing report or try later.')
        data, errors = _validate_complaint(values)
        if errors:
            for error in errors: flash(error, 'error')
        else:
            uploaded_names = []
            item = Complaint(citizen_id=current_user.id, **{field: data[field] for field in EDIT_FIELDS}, due_at=utcnow() + timedelta(days=CATEGORIES[data['category']]))
            try:
                db.session.add(item)
                db.session.flush()
                item.ticket = f'CCB-{item.created_at.year}-{item.id:05d}'
                item.area = data['area']
                item.campus_part = data['campus_part']
                uploaded_names = [photo.filename for photo in store_photos(request.files.getlist('photos'), item)]
                db.session.add(StatusHistory(complaint_id=item.id, new_status='submitted', actor_id=current_user.id, note='Report submitted. The area team will review it.'))
                analyse(item, commit=False)
                notify_admins(item)
                invalidate_briefs(item.area_id)
                db.session.commit()
            except ValueError as exc:
                uploaded_names.extend(_pending_upload_names(item))
                db.session.rollback()
                _remove_upload_files(uploaded_names)
                flash(str(exc), 'error')
            except Exception as exc:
                uploaded_names.extend(_pending_upload_names(item))
                db.session.rollback()
                _remove_upload_files(uploaded_names)
                current_app.logger.error('Complaint submission failed (%s).', type(exc).__name__)
                flash('Your report could not be saved. Please try again.', 'error')
            else:
                flash(f'{item.ticket} has been submitted. You can follow every update here.', 'success')
                return redirect(url_for('citizen.detail', ticket=item.ticket))
    return render_template('complaints/new.html', **_form_context(values=values))


@bp.route('/complaints/<ticket>/edit', methods=['GET', 'POST'])
@role_required('citizen')
def edit_complaint(ticket):
    item = _owned_complaint(ticket)
    if item.merged_into_id or item.status == 'merged':
        flash('This report is linked to a shared complaint. Follow the shared ticket for updates, or delete your original report.', 'info')
        return redirect(url_for('citizen.detail', ticket=ticket))
    values = _form_values(item)
    if request.method == 'POST':
        data, errors = _validate_complaint(values, item)
        before_photos = {photo.id: photo for photo in item.photos if photo.kind == 'before'}
        removal_values = request.form.getlist('remove_photo_ids')
        removal_ids = {_parse_id(value) for value in removal_values}
        if None in removal_ids or not removal_ids.issubset(before_photos):
            errors.append('Choose only existing report photos to remove. After-fix evidence cannot be removed here.')
        uploads = [upload for upload in request.files.getlist('photos') if upload and upload.filename]
        if len(before_photos) - len(removal_ids & before_photos.keys()) + len(uploads) > 3:
            errors.append('Keep up to three report photos in total. Remove an existing photo before adding another.')
        if errors:
            for error in errors: flash(error, 'error')
        else:
            material = bool(removal_ids or uploads or any(getattr(item, field) != data[field] for field in EDIT_FIELDS))
            if not material:
                flash('There are no changes to save.', 'info')
                return redirect(url_for('citizen.detail', ticket=ticket))
            previous = _snapshot(item)
            old_area_id = item.area_id
            uploaded_names = []
            removed_names = [before_photos[photo_id].filename for photo_id in removal_ids]
            try:
                # Validate/upload the full batch before changing stored evidence.
                uploaded_names = [photo.filename for photo in store_photos(uploads, item)]
                for field in EDIT_FIELDS:
                    setattr(item, field, data[field])
                if previous['category'] != item.category:
                    item.due_at = item.created_at + timedelta(days=CATEGORIES[item.category])
                item.area = data['area']
                item.campus_part = data['campus_part']
                for photo_id in removal_ids:
                    db.session.delete(before_photos[photo_id])
                for photo in item.photos:
                    if photo.id not in removal_ids:
                        photo.check_status = 'not_checked'
                        photo.check_reason = ''
                if item.status in ('resolved', 'closed'):
                    set_status(item, 'reopened', current_user, 'The reporting citizen updated this complaint with new information. The area team will review it again.')
                else:
                    db.session.add(StatusHistory(complaint_id=item.id, old_status=item.status, new_status=item.status, actor_id=current_user.id, note='The reporting citizen updated the complaint details or report photos.'))
                db.session.flush()
                db.session.expire(item, ['photos'])
                analyse(item, commit=False, preserve_deadline=True, preserve_category=True)
                audit(current_user, 'Complaint edited', item.ticket, json.dumps({'before': previous, 'after': _snapshot(item)}, sort_keys=True))
                notify(item, f'{item.ticket}: The reporting citizen updated the complaint details. The area team will review the latest information.')
                notify_admins(item, f'{item.ticket}: The citizen updated this report. Review the latest details and evidence.', email=False)
                if old_area_id != item.area_id:
                    notify_admins(item, f'{item.ticket}: The citizen corrected the area and this report is now assigned to another area team.', area_id=old_area_id, link=False, email=False)
                invalidate_briefs(old_area_id, item.area_id)
                db.session.commit()
            except ValueError as exc:
                uploaded_names.extend(_pending_upload_names(item))
                db.session.rollback()
                _remove_upload_files(uploaded_names)
                flash(str(exc), 'error')
            except Exception as exc:
                uploaded_names.extend(_pending_upload_names(item))
                db.session.rollback()
                _remove_upload_files(uploaded_names)
                current_app.logger.error('Complaint update failed (%s).', type(exc).__name__)
                flash('Your changes could not be saved. Please try again.', 'error')
            else:
                _remove_upload_files(removed_names)
                flash('Your complaint has been updated. You can follow every update on the original ticket.', 'success')
                return redirect(url_for('citizen.detail', ticket=ticket))
    return render_template('complaints/new.html', **_form_context(item, values))


@bp.route('/complaints/<ticket>/delete', methods=['GET', 'POST'])
@role_required('citizen')
def delete_complaint(ticket):
    item = _owned_complaint(ticket)
    if request.method == 'POST':
        if request.form.get('confirm_delete') != 'yes':
            flash('Confirm that you want to delete this complaint.', 'error')
        else:
            try:
                delete_report(item, current_user)
                db.session.commit()
            except Exception as exc:
                db.session.rollback()
                current_app.logger.error('Complaint deletion failed (%s).', type(exc).__name__)
                flash('Your complaint could not be deleted. Please try again.', 'error')
            else:
                flash('Your complaint has been removed from the board.', 'success')
                return redirect(url_for('citizen.complaints'))
    return render_template('complaints/delete.html', item=item, merged_target=item.merged_into, shared_reports=[report for report in item.merged_reports if report.status != 'deleted'])


@bp.get('/complaints/<ticket>')
@login_required
def detail(ticket):
    item = visible_complaint(ticket)
    target = item.merged_into
    if target and current_user.role == 'citizen':
        # Preserve access for a reporter whose home area differs from this ticket.
        if item.citizen_id != current_user.id and target.area_id != current_user.area_id:
            abort(404)
    from services.duplicates import suggestions
    matches = suggestions(item) if current_user.role in ('admin', 'superadmin') and not target else []
    supported = SupportVote.query.filter_by(complaint_id=item.id, citizen_id=current_user.id).first() is not None
    owner = current_user.role == 'citizen' and item.citizen_id == current_user.id
    editable = owner and not item.merged_into_id and item.status != 'merged'
    restriction = 'This report is linked to a shared complaint. Its details cannot be edited.' if owner and not editable else ''
    return render_template('complaints/detail.html', item=item, merged_target=target, matches=matches, supported=supported, can_confirm=can_confirm(item, current_user), can_edit=editable, can_delete=owner, edit_restriction=restriction)


@bp.post('/complaints/<ticket>/support')
@role_required('citizen')
def support(ticket):
    item = visible_complaint(ticket)
    if item.merged_into_id or item.status in ('closed', 'resolved', 'merged') or item.citizen_id == current_user.id:
        abort(400)
    existing = SupportVote.query.filter_by(complaint_id=item.id, citizen_id=current_user.id).first()
    if existing:
        mark_support_origin(item.id, current_user.id, implicit=False)
        db.session.commit()
        flash('You already support this complaint.', 'info')
        return redirect(url_for('citizen.detail', ticket=ticket))
    db.session.add(SupportVote(complaint_id=item.id, citizen_id=current_user.id))
    mark_support_origin(item.id, current_user.id, implicit=False)
    try:
        db.session.flush()
        db.session.expire(item, ['votes'])
        recalculate(item)
        invalidate_briefs(item.area_id)
        db.session.commit()
        flash('Your support has been recorded and the priority has been refreshed.', 'success')
    except IntegrityError:
        db.session.rollback()
        flash('You already support this complaint.', 'info')
    return redirect(url_for('citizen.detail', ticket=ticket))


@bp.post('/complaints/<ticket>/confirm')
@role_required('citizen')
def confirm(ticket):
    item = visible_complaint(ticket)
    if not can_confirm(item, current_user): abort(403)
    decision = request.form.get('decision')
    if decision not in ('fixed', 'reopen'): abort(400)
    note = request.form.get('note', '').strip()[:1000]
    if decision == 'reopen' and len(note) < 10:
        flash('Explain what still needs fixing in at least 10 characters.', 'error')
    else:
        set_status(item, 'closed' if decision == 'fixed' else 'reopened', current_user, note or 'The citizen has confirmed the fix.')
        recalculate(item)
        db.session.commit()
        flash('The complaint is closed. Thank you for confirming.' if decision == 'fixed' else 'The complaint has reopened and the area team has been notified.', 'success')
        if decision == 'reopen':
            notify_admins(item)
            db.session.commit()
    return redirect(url_for('citizen.detail', ticket=ticket))


@bp.get('/photos/<int:photo_id>')
@login_required
def photo(photo_id):
    from flask import current_app
    image = db.session.get(ComplaintPhoto, photo_id)
    if not image: abort(404)
    visible_complaint(image.complaint.ticket)
    return send_from_directory(current_app.config['UPLOAD_FOLDER'], image.filename, mimetype='image/jpeg', max_age=0)


@bp.post('/photos/<int:photo_id>/check')
@login_required
@limiter.limit('3 per hour', key_func=lambda: str(current_user.id))
def photo_check(photo_id):
    image = db.session.get(ComplaintPhoto, photo_id)
    if not image: abort(404)
    item = visible_complaint(image.complaint.ticket)
    if current_user.role == 'citizen' and item.citizen_id != current_user.id: abort(403)
    if image.check_status in ('not_checked', 'unavailable'):
        check_photo(image)
        audit(current_user, 'Photo consistency checked', item.ticket, image.check_status)
        db.session.commit()
    flash('Photo consistency result is shown below. It is a suggestion for manual review.', 'info')
    return redirect(url_for('citizen.detail', ticket=item.ticket))


@bp.get('/notifications')
@login_required
def notifications():
    rows = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc()).paginate(page=max(1, request.args.get('page', 1, type=int)), per_page=20, error_out=False)
    return render_template('notifications.html', pagination=rows)


@bp.post('/notifications/read')
@login_required
def read_notifications():
    Notification.query.filter_by(user_id=current_user.id, read=False).update({'read': True})
    db.session.commit()
    return redirect(url_for('citizen.notifications'))
