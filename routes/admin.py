import json
from datetime import timedelta
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from flask_login import current_user
from extensions import db, limiter
from models import Complaint, Escalation, StatusHistory, utcnow
from services.workflow import set_status, recalculate, audit, STATUSES
from services.uploads import store_photos
from services.duplicates import merge
from services.ai_priority import daily_brief, get_setting
from routes.common import role_required, scoped_query, visible_complaint
from routes.citizen import filtered

bp = Blueprint('admin', __name__, url_prefix='/admin')


def report_data(query):
    items = query.filter(Complaint.merged_into_id.is_(None), Complaint.status != 'deleted').all()
    total = len(items)
    closed = [c for c in items if c.status == 'closed']
    times = [(c.closed_at - c.created_at).total_seconds() / 86400 for c in closed if c.closed_at]
    counts = {s: sum(c.status == s for c in items) for s in STATUSES if s != 'merged'}
    categories = {}
    for c in items: categories[c.category] = categories.get(c.category, 0) + 1
    return {'total': total, 'closed': len(closed), 'rate': round(len(closed) / total * 100) if total else 0, 'average_days': round(sum(times) / len(times), 1) if times else None, 'counts': counts, 'categories': categories, 'overdue': sum(c.due_at < utcnow() and c.status in ('submitted', 'in_progress', 'reopened') for c in items), 'sample': sum(c.is_sample for c in items)}


@bp.get('')
@bp.get('/')
@role_required('admin', 'superadmin')
def dashboard():
    query = scoped_query().filter(Complaint.merged_into_id.is_(None))
    report = report_data(query)
    items = query.filter(Complaint.status.in_(['submitted', 'in_progress', 'reopened'])).order_by(Complaint.priority_score.desc(), Complaint.created_at).limit(7).all()
    urgent = query.filter(Complaint.priority_score >= 80, Complaint.status.in_(['submitted', 'in_progress', 'reopened'])).limit(4).all()
    key = f"brief:{'all' if current_user.role == 'superadmin' else current_user.area_id}:{(utcnow() + timedelta(hours=5, minutes=30)).date().isoformat()}"
    brief = json.loads(get_setting(key, '{}'))
    return render_template('admin/dashboard.html', report=report, items=items, urgent=urgent, brief=brief)


@bp.get('/complaints')
@role_required('admin', 'superadmin')
def complaints():
    query = scoped_query()
    if request.args.get('view') == 'overdue':
        query = query.filter(Complaint.due_at < utcnow(), Complaint.status.in_(['submitted', 'in_progress', 'reopened']))
    elif request.args.get('view') == 'escalated':
        query = query.join(Escalation)
    elif request.args.get('view') == 'urgent':
        query = query.filter(Complaint.priority_score >= 80, Complaint.status.in_(['submitted', 'in_progress', 'reopened']))
    area_id = request.args.get('area', type=int)
    if area_id and current_user.role == 'superadmin': query = query.filter_by(area_id=area_id)
    return render_template('complaints/list.html', pagination=filtered(query), community=False, admin=True)


@bp.post('/complaints/<ticket>/update')
@role_required('admin', 'superadmin')
def update(ticket):
    item = visible_complaint(ticket)
    status = request.form.get('status')
    note = request.form.get('note', '').strip()
    transitions = {'submitted': {'in_progress'}, 'in_progress': {'resolved'}, 'reopened': {'in_progress', 'resolved'}}
    if not 10 <= len(note) <= 1000:
        flash('Write an update between 10 and 1,000 characters.', 'error')
    elif status != item.status and status not in transitions.get(item.status, set()):
        flash('This status change is unavailable. Only the citizen can close a complaint.', 'error')
    elif item.status in ('merged', 'closed', 'resolved'):
        flash('This complaint cannot receive an admin status update in its current state.', 'error')
    else:
        try:
            store_photos(request.files.getlist('photos'), item, 'after')
            if status == item.status:
                db.session.add(StatusHistory(complaint_id=item.id, old_status=item.status, new_status=item.status, actor_id=current_user.id, note=note))
                from services.workflow import notify
                notify(item, f'{item.ticket}: {note}')
                audit(current_user, 'Complaint note added', item.ticket, note)
            else:
                set_status(item, status, current_user, note)
            db.session.commit()
            flash('The update has been saved and the citizen has been notified.', 'success')
        except ValueError as exc:
            db.session.rollback()
            flash(str(exc), 'error')
    return redirect(url_for('citizen.detail', ticket=ticket))


@bp.post('/complaints/<ticket>/priority')
@role_required('admin', 'superadmin')
def priority(ticket):
    item = visible_complaint(ticket)
    reason = request.form.get('reason', '').strip()
    score = request.form.get('score', type=float)
    if item.merged_into_id or item.status == 'closed': abort(400)
    if not 10 <= len(reason) <= 500 or score is None or not 0 <= score <= 100:
        flash('Enter a score from 0 to 100 and a reason of 10–500 characters.', 'error')
    else:
        item.override_score = score
        item.override_reason = reason
        recalculate(item)
        audit(current_user, 'Priority overridden', ticket, f'Score {score}: {reason}')
        db.session.commit()
        flash('Priority updated. Emergency tickets remain at least 90.', 'success')
    return redirect(url_for('citizen.detail', ticket=ticket))


@bp.post('/complaints/<ticket>/merge')
@role_required('admin', 'superadmin')
def merge_complaint(ticket):
    source = visible_complaint(ticket)
    target = visible_complaint(request.form.get('target_ticket', '').strip())
    reason = request.form.get('reason', '').strip()
    if not 10 <= len(reason) <= 500:
        flash('Explain why these reports describe the same issue.', 'error')
    else:
        try:
            merge(source, target, current_user, reason)
            flash(f'This report is now linked to {target.ticket}.', 'success')
        except ValueError as exc:
            db.session.rollback()
            flash(str(exc), 'error')
    return redirect(url_for('citizen.detail', ticket=ticket))


@bp.post('/brief')
@role_required('admin', 'superadmin')
def brief():
    daily_brief(None if current_user.role == 'superadmin' else current_user.area_id)
    return redirect(url_for('admin.dashboard'))


@bp.post('/complaints/<ticket>/analyse')
@role_required('admin', 'superadmin')
@limiter.limit('3 per hour', key_func=lambda: str(current_user.id))
def reassess(ticket):
    from services.ai_priority import analyse
    item = visible_complaint(ticket)
    if item.merged_into_id or item.status == 'closed': abort(400)
    analyse(item)
    audit(current_user, 'Complaint priority reassessed', ticket, f'Assessment source: {item.ai_source}; score: {item.priority_score}')
    db.session.commit()
    flash('Assessment refreshed using AI.' if item.ai_source == 'ai' else 'The provider is unavailable. The keyword assessment has been refreshed.', 'success' if item.ai_source == 'ai' else 'info')
    return redirect(url_for('citizen.detail', ticket=ticket))


@bp.get('/report')
@role_required('admin', 'superadmin')
def report():
    return render_template('admin/report.html', report=report_data(scoped_query()))
