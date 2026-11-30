from flask import Blueprint, jsonify, request
from flask_login import current_user
from extensions import db
from models import Region, Complaint, utcnow
from routes.common import role_required, scoped_query
from services.workflow import STATUSES

bp = Blueprint('api', __name__, url_prefix='/api')


@bp.get('/regions')
def regions():
    rows = Region.query.filter_by(active=True).order_by(Region.id).all()
    return jsonify([{'id': r.id, 'name': r.name, 'level': r.level, 'parent_id': r.parent_id, 'lat': r.lat, 'lng': r.lng} for r in rows])


@bp.get('/heatmap')
@role_required('admin', 'superadmin')
def heatmap():
    rows = scoped_query().filter(Complaint.merged_into_id.is_(None), Complaint.status.in_(['submitted', 'in_progress', 'reopened'])).all()
    # Return civic issue metadata, never names, emails, or complaint body text.
    return jsonify([{'lat': c.latitude or c.area.lat, 'lng': c.longitude or c.area.lng, 'weight': max(.15, c.priority_score / 100), 'ticket': c.ticket, 'title': c.title, 'priority': c.priority_label, 'area': c.area.name} for c in rows if (c.latitude or c.area.lat) and (c.longitude or c.area.lng)])
