from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from flask_login import current_user
from sqlalchemy.exc import IntegrityError
from extensions import db
from models import User, Region, Complaint, ActivityLog, Notification, Escalation
from routes.common import role_required
from services.workflow import audit
from services.ai_priority import get_setting

bp = Blueprint('superadmin', __name__, url_prefix='/superadmin')


@bp.get('/approvals')
@role_required('superadmin')
def approvals():
    applicants = User.query.filter_by(role='admin').order_by(User.status.desc(), User.created_at.desc()).all()
    return render_template('superadmin/approvals.html', applicants=applicants)


@bp.post('/approvals/<int:user_id>')
@role_required('superadmin')
def decide(user_id):
    applicant = User.query.filter_by(id=user_id, role='admin').first_or_404()
    decision = request.form.get('decision')
    if decision not in ('approve', 'reject'): abort(400)
    if applicant.status != 'pending':
        flash('This application has already been reviewed.', 'info')
    elif decision == 'approve' and not applicant.email_verified:
        flash('The applicant must verify their email before approval.', 'error')
    elif decision == 'approve' and (not applicant.area or not applicant.area.active):
        flash('The requested area is inactive.', 'error')
    elif decision == 'approve' and User.query.filter_by(role='admin', area_id=applicant.area_id, status='active').first():
        flash('This area already has an approved admin. Each area has one admin.', 'error')
    else:
        applicant.status = 'active' if decision == 'approve' else 'rejected'
        audit(current_user, 'Admin approved' if decision == 'approve' else 'Admin rejected', applicant.email, applicant.area.name)
        db.session.add(Notification(user_id=applicant.id, message='Your area admin application was approved. Sign in with your password and email code.' if decision == 'approve' else 'Your area admin application was rejected. Contact the project administrator.'))
        db.session.commit()
        flash('The application has been reviewed.', 'success')
    return redirect(url_for('superadmin.approvals'))


@bp.route('/areas', methods=['GET', 'POST'])
@role_required('superadmin')
def areas():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        lat, lng = request.form.get('lat', type=float), request.form.get('lng', type=float)
        if not 2 <= len(name) <= 100 or lat is None or lng is None or not 28.2 <= lat <= 29.0 or not 76.9 <= lng <= 78.0:
            flash('Enter an area name and coordinates within Ghaziabad.', 'error')
        else:
            district = Region.query.filter_by(level='district', name='Ghaziabad').first()
            area = Region(name=name, parent_id=district.id, level='area', lat=lat, lng=lng)
            db.session.add(area)
            audit(current_user, 'Area added', name)
            try:
                db.session.commit()
                flash('The new area is available for registration and complaints.', 'success')
            except IntegrityError:
                db.session.rollback()
                flash('An area with that name already exists.', 'error')
    rows = Region.query.filter_by(level='area').order_by(Region.id).all()
    admins = {u.area_id: u for u in User.query.filter_by(role='admin', status='active').all()}
    return render_template('superadmin/areas.html', areas=rows, admins=admins)


@bp.post('/areas/<int:area_id>')
@role_required('superadmin')
def edit_area(area_id):
    area = Region.query.filter_by(id=area_id, level='area').first_or_404()
    name = request.form.get('name', '').strip()
    if not 2 <= len(name) <= 100:
        flash('Use an area name between 2 and 100 characters.', 'error')
    else:
        area.name = name
        area.active = request.form.get('active') == 'yes'
        audit(current_user, 'Area updated', str(area.id), f'{name}, active={area.active}')
        try:
            db.session.commit()
            flash('Area updated.', 'success')
        except IntegrityError:
            db.session.rollback()
            flash('That area name is already in use.', 'error')
    return redirect(url_for('superadmin.areas'))


@bp.get('/activity')
@role_required('superadmin')
def activity():
    query = ActivityLog.query
    if request.args.get('q'):
        query = query.filter(ActivityLog.action.contains(request.args['q'][:80], autoescape=True))
    pagination = query.order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc()).paginate(page=max(1, request.args.get('page', 1, type=int)), per_page=25, error_out=False)
    return render_template('superadmin/activity.html', pagination=pagination)


@bp.get('/overview')
@role_required('superadmin')
def overview():
    from routes.admin import report_data
    rows = [(area, report_data(Complaint.query.filter_by(area_id=area.id))) for area in Region.query.filter_by(level='area').all()]
    escalations = Escalation.query.join(Complaint, Escalation.complaint_id == Complaint.id).filter(Complaint.status != 'deleted').order_by(Escalation.created_at.desc()).limit(20).all()
    return render_template('superadmin/overview.html', rows=rows, escalations=escalations, ai_health=get_setting('ai_health', 'Not checked'))
