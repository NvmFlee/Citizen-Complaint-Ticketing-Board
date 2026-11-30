from functools import wraps
from flask import abort, redirect, url_for
from flask_login import current_user, login_required
from sqlalchemy import or_
from models import Complaint, SupportVote


def role_required(*roles):
    def decorate(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if not current_user.is_active or current_user.role not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorate


def scoped_query():
    query = Complaint.query.filter(Complaint.status != 'deleted')
    if current_user.role == 'admin':
        query = query.filter(Complaint.area_id == current_user.area_id)
    elif current_user.role != 'superadmin':
        # Community access is limited to the citizen's selected home area.
        query = query.filter(Complaint.area_id == current_user.area_id)
    return query


def visible_complaint(ticket):
    if current_user.role == 'citizen':
        # Citizens may follow their own report outside their home area too.
        from extensions import db
        linked = db.select(Complaint.merged_into_id).where(Complaint.citizen_id == current_user.id, Complaint.merged_into_id.is_not(None), Complaint.status != 'deleted')
        item = Complaint.query.filter(Complaint.status != 'deleted', Complaint.ticket == ticket, or_(Complaint.area_id == current_user.area_id, Complaint.citizen_id == current_user.id, Complaint.id.in_(linked))).first_or_404()
    else:
        item = scoped_query().filter_by(ticket=ticket).first_or_404()
    return item


def my_query():
    return Complaint.query.filter(Complaint.citizen_id == current_user.id, Complaint.status != 'deleted')


def dashboard_url():
    return url_for('citizen.dashboard' if current_user.role == 'citizen' else 'admin.dashboard')
