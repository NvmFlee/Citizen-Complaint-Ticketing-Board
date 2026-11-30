import json
from datetime import timedelta
import pytest
from extensions import db
from models import Complaint, User, Region, SupportVote, Escalation, ActivityLog, Notification, utcnow
from services.ai_priority import analyse, fallback_analysis, daily_brief
from services.workflow import recalculate, maintenance
from services.duplicates import merge, suggestions


def test_admin_can_resolve_but_cannot_close(app, client, login):
    login('admin@test.invalid')
    client.post('/admin/complaints/CCB-2026-00001/update', data={'status': 'closed', 'note': 'I tried to close it myself.'})
    with app.app_context(): assert Complaint.query.filter_by(ticket='CCB-2026-00001').one().status == 'submitted'
    client.post('/admin/complaints/CCB-2026-00001/update', data={'status': 'in_progress', 'note': 'The team has started inspecting the light.'})
    client.post('/admin/complaints/CCB-2026-00001/update', data={'status': 'resolved', 'note': 'The light has been replaced. Please confirm.'})
    with app.app_context(): assert Complaint.query.filter_by(ticket='CCB-2026-00001').one().status == 'resolved'
    assert client.post('/complaints/CCB-2026-00001/confirm', data={'decision': 'fixed'}).status_code == 403
    login('neighbour@test.invalid')
    assert client.post('/complaints/CCB-2026-00001/confirm', data={'decision': 'fixed'}).status_code == 403
    login('citizen@test.invalid')
    client.post('/complaints/CCB-2026-00001/confirm', data={'decision': 'fixed'})
    with app.app_context():
        item = Complaint.query.filter_by(ticket='CCB-2026-00001').one()
        assert item.status == 'closed' and item.closed_at is not None


def test_reopening_requires_reason_and_boosts_priority(app, client, login):
    with app.app_context(): item = Complaint.query.first(); item.status = 'resolved'; db.session.commit()
    login('citizen@test.invalid')
    client.post('/complaints/CCB-2026-00001/confirm', data={'decision': 'reopen', 'note': ''})
    with app.app_context(): assert Complaint.query.first().status == 'resolved'
    client.post('/complaints/CCB-2026-00001/confirm', data={'decision': 'reopen', 'note': 'The light is still not working after dark.'})
    with app.app_context():
        item = Complaint.query.first()
        assert item.status == 'reopened' and item.reopen_count == 1


def test_support_is_unique_and_updates_score(app, client, login):
    login('neighbour@test.invalid')
    client.post('/complaints/CCB-2026-00001/support')
    client.post('/complaints/CCB-2026-00001/support')
    with app.app_context():
        assert SupportVote.query.count() == 1
        assert Complaint.query.first().priority_score > 0


def test_emergency_fallback_cannot_be_overridden_below_90(app, client, login):
    with app.app_context():
        item = Complaint.query.first(); item.title = 'Gas leak near the library'; item.description = 'There is a gas leak near the library entrance.'
        analyse(item)
        assert item.emergency and item.priority_score >= 90 and item.ai_source == 'fallback'
    login('admin@test.invalid')
    client.post('/admin/complaints/CCB-2026-00001/priority', data={'score': '1', 'reason': 'This is a test of emergency protection.'})
    with app.app_context():
        assert Complaint.query.first().priority_score >= 90
        assert ActivityLog.query.filter_by(action='Priority overridden').count() == 1
    assert b'Call 112' in client.get('/complaints/CCB-2026-00001').data


def test_no_false_fire_for_fire_drill():
    assert not fallback_analysis('Fire drill sign missing', 'A sign for the upcoming fire drill is missing.', 'Other')['emergency']


def test_age_increases_priority_without_ai(app):
    with app.app_context():
        item = Complaint.query.first(); recalculate(item); first = item.priority_score
        item.created_at = utcnow() - timedelta(days=10); recalculate(item)
        assert item.priority_score > first


def test_overdue_escalation_is_idempotent(app):
    with app.app_context():
        item = Complaint.query.first(); item.due_at = utcnow() - timedelta(days=1); db.session.commit()
        maintenance(); maintenance()
        assert Escalation.query.count() == 1
        assert Notification.query.filter(Notification.message.contains('overdue')).count() >= 1
        assert item.status == 'submitted'


def test_duplicate_merge_preserves_report_and_access(app, client, login):
    with app.app_context():
        primary = Complaint.query.first()
        outsider = User.query.filter_by(email='outsider@test.invalid').one()
        admin = User.query.filter_by(email='admin@test.invalid').one()
        source = Complaint(ticket='CCB-2026-00003', citizen_id=outsider.id, area_id=primary.area_id, title=primary.title, description=primary.description, category=primary.category, due_at=primary.due_at)
        db.session.add(source); db.session.commit()
        assert suggestions(source)
        merge(source, primary, admin, 'These describe the same broken light at the same location.')
        assert source.status == 'merged' and source.merged_into_id == primary.id
        assert SupportVote.query.filter_by(complaint_id=primary.id, citizen_id=outsider.id).count() == 1
        with pytest.raises(ValueError): merge(primary, source, admin, 'Cannot create a merge cycle.')
    login('outsider@test.invalid')
    assert client.get('/complaints/CCB-2026-00001').status_code == 200
    assert client.get('/complaints/CCB-2026-00003').status_code == 200


def test_cross_area_merge_is_rejected(app):
    with app.app_context():
        source, target = Complaint.query.order_by(Complaint.id).all()
        with pytest.raises(ValueError): merge(source, target, User.query.filter_by(role='superadmin').one(), 'An invalid cross-area merge attempt.')


def test_daily_brief_local_fallback_and_cache(app):
    with app.app_context():
        area = Region.query.filter_by(name='ABES Campus', level='area').one()
        first = daily_brief(area.id)
        second = daily_brief(area.id)
        assert first == second and first['source'] == 'local'
        assert [j['ticket'] for j in first['jobs']] == ['CCB-2026-00001']


@pytest.mark.parametrize('email,paths', [
    ('citizen@test.invalid', ['/portal', '/my-complaints', '/community', '/complaints/new', '/complaints/CCB-2026-00001', '/notifications']),
    ('admin@test.invalid', ['/admin/', '/admin/complaints', '/admin/report', '/complaints/CCB-2026-00001']),
    ('super@test.invalid', ['/admin/', '/superadmin/approvals', '/superadmin/areas', '/superadmin/activity', '/superadmin/overview']),
])
def test_all_role_pages_render(client, login, email, paths):
    login(email)
    for path in paths: assert client.get(path).status_code == 200, path


@pytest.mark.parametrize('path', ['/', '/area-reports', '/guidelines', '/auth/login', '/auth/register'])
def test_public_pages_render(client, path):
    assert client.get(path).status_code == 200


def test_xss_in_complaint_is_escaped(app, client, login):
    with app.app_context(): item = Complaint.query.first(); item.title = '<script>alert(1)</script>'; db.session.commit()
    login('citizen@test.invalid')
    response = client.get('/complaints/CCB-2026-00001')
    assert b'&lt;script&gt;alert(1)&lt;/script&gt;' in response.data
    assert b'<script>alert(1)</script>' not in response.data
