from flask import Blueprint, render_template
from models import Complaint, User, Region
from routes.admin import report_data

bp = Blueprint('public', __name__)


@bp.get('/')
def home():
    report = report_data(Complaint.query)
    report['citizens'] = User.query.filter_by(role='citizen', email_verified=True).count()
    recent = Complaint.query.filter_by(status='closed', merged_into_id=None).order_by(Complaint.closed_at.desc()).limit(3).all()
    areas = Region.query.filter_by(level='area', active=True).count()
    return render_template('home.html', report=report, recent=recent, area_count=areas)


@bp.get('/area-reports')
def reports():
    rows = [(area, report_data(Complaint.query.filter_by(area_id=area.id))) for area in Region.query.filter_by(level='area', active=True).all()]
    return render_template('area_reports.html', rows=rows)


@bp.get('/guidelines')
def guidelines():
    return render_template('guidelines.html')
