from datetime import timedelta
from io import BytesIO
from pathlib import Path
import pytest
from PIL import Image
from sqlalchemy.exc import DatabaseError
from werkzeug.security import generate_password_hash
from extensions import db
from models import User, Complaint, OTPCode, ActivityLog, Notification, ComplaintPhoto, Region, utcnow
from services.email_otp import verify_otp, issue_otp
from services.workflow import audit


def test_anonymous_portal_requires_login(client):
    assert client.get('/portal').status_code == 302
    assert client.get('/api/heatmap').status_code == 302


@pytest.mark.parametrize('route', ['/admin/', '/admin/complaints', '/admin/report', '/superadmin/approvals', '/superadmin/areas', '/superadmin/activity', '/superadmin/overview', '/api/heatmap'])
def test_citizen_cannot_open_admin_routes(client, login, route):
    login('citizen@test.invalid')
    assert client.get(route).status_code == 403


def test_pending_admin_cannot_sign_in(client):
    response = client.post('/auth/login', data={'email': 'pending@test.invalid', 'password': 'Password12345'}, follow_redirects=True)
    assert b'awaiting Super Admin approval' in response.data
    assert client.get('/admin/').status_code == 302


def test_sessions_recheck_revoked_status(app, client, login):
    uid = login('admin@test.invalid')
    with app.app_context(): user = db.session.get(User, uid); user.status = 'rejected'; db.session.commit()
    assert client.get('/admin/').status_code == 302


@pytest.mark.parametrize('method,url,data', [
    ('GET', '/complaints/CCB-2026-00002', None),
    ('POST', '/admin/complaints/CCB-2026-00002/update', {'status': 'in_progress', 'note': 'Inspecting this complaint.'}),
    ('POST', '/admin/complaints/CCB-2026-00002/priority', {'score': '99', 'reason': 'This is an attempted override.'}),
])
def test_admin_area_lock(client, login, method, url, data):
    login('admin@test.invalid')
    assert client.open(url, method=method, data=data).status_code == 404


def test_admin_heatmap_is_area_scoped(client, login):
    login('admin@test.invalid')
    result = client.get('/api/heatmap').get_json()
    assert [r['ticket'] for r in result] == ['CCB-2026-00001']


def test_admin_cannot_use_superadmin_mutations(client, login):
    login('admin@test.invalid')
    assert client.post('/superadmin/areas', data={'name': 'Fake area'}).status_code == 403


def test_registration_cannot_create_superadmin(app, client):
    with app.app_context(): area = Region.query.filter_by(level='area').first().id
    response = client.post('/auth/register', data={'name': 'Imposter', 'email': 'new@test.invalid', 'password': 'Password12345', 'confirm_password': 'Password12345', 'role': 'superadmin', 'area_id': area, 'terms': 'on'})
    assert b'Choose a citizen or area admin account' in response.data
    with app.app_context(): assert User.query.filter_by(email='new@test.invalid').count() == 0


def test_csrf_blocks_forged_mutation(app, client, login):
    login('citizen@test.invalid')
    app.config['WTF_CSRF_ENABLED'] = True
    assert client.post('/auth/logout').status_code == 400


def test_passwords_are_hashed(app):
    with app.app_context():
        user = User.query.first()
        assert user.password_hash != 'Password12345'
        assert user.check_password('Password12345')


def test_otp_expiry_lock_and_single_use(app):
    with app.app_context():
        user = User.query.first()
        token = OTPCode(user_id=user.id, purpose='admin_login', code_hash=generate_password_hash('123456'), expires_at=utcnow()+timedelta(minutes=10))
        db.session.add(token); db.session.commit()
        for _ in range(5): assert verify_otp(user.id, 'admin_login', '000000')[0] is False
        assert verify_otp(user.id, 'admin_login', '123456')[0] is False
        token.consumed = True
        expired = OTPCode(user_id=user.id, purpose='admin_login', code_hash=generate_password_hash('123456'), expires_at=utcnow()-timedelta(seconds=1))
        db.session.add(expired); db.session.commit()
        assert verify_otp(user.id, 'admin_login', '123456')[0] is False
        expired.consumed = True
        fresh = OTPCode(user_id=user.id, purpose='admin_login', code_hash=generate_password_hash('654321'), expires_at=utcnow()+timedelta(minutes=10))
        db.session.add(fresh); db.session.commit()
        assert verify_otp(user.id, 'admin_login', '654321')[0] is True
        assert verify_otp(user.id, 'admin_login', '654321')[0] is False


def test_failed_email_does_not_create_token(app):
    with app.app_context():
        assert issue_otp(User.query.first(), 'register') is False
        assert OTPCode.query.count() == 0


def test_admin_login_requires_otp_even_with_correct_password(client):
    response = client.post('/auth/login', data={'email': 'admin@test.invalid', 'password': 'Password12345'}, follow_redirects=True)
    assert b'Check your inbox' in response.data
    assert client.get('/admin/').status_code == 302


def test_admin_approval_needs_verified_email_and_single_admin(app, client, login):
    login('super@test.invalid')
    with app.app_context(): pending = User.query.filter_by(email='pending@test.invalid').one(); uid = pending.id
    response = client.post(f'/superadmin/approvals/{uid}', data={'decision': 'approve'}, follow_redirects=True)
    assert b'already has an approved admin' in response.data
    with app.app_context(): assert db.session.get(User, uid).status == 'pending'


def test_activity_log_cannot_be_changed_by_sql(app):
    with app.app_context():
        audit(User.query.first(), 'Test action', 'ticket'); db.session.commit()
        with pytest.raises(DatabaseError):
            db.session.execute(db.text("UPDATE activity_log SET action='tampered'")); db.session.commit()
        db.session.rollback()
        with pytest.raises(DatabaseError):
            db.session.execute(db.text('DELETE FROM activity_log')); db.session.commit()
        db.session.rollback()
        assert ActivityLog.query.first().action == 'Test action'


def submission(area):
    return {'title': 'A broken lamp outside the library', 'description': 'The lamp outside the library has stopped working. It is dark in the evening.', 'category': 'Street Lighting', 'area_id': str(area), 'accurate': 'on'}


def test_non_image_upload_rejected(app, client, login):
    login('citizen@test.invalid')
    with app.app_context(): area = Region.query.filter_by(level='area').first().id
    data = submission(area); data['photos'] = (BytesIO(b'<script>alert(1)</script>'), 'image.jpg')
    response = client.post('/complaints/new', data=data, content_type='multipart/form-data')
    assert b'not a valid image' in response.data
    with app.app_context(): assert Complaint.query.count() == 2


def test_real_image_is_reencoded_and_private(app, client, login):
    login('citizen@test.invalid')
    img = BytesIO(); Image.new('RGB', (32, 32), '#555555').save(img, 'PNG'); img.seek(0)
    with app.app_context(): area = Region.query.filter_by(level='area').first().id
    data = submission(area); data['photos'] = (img, '../../image.png')
    response = client.post('/complaints/new', data=data, content_type='multipart/form-data')
    assert response.status_code == 302
    with app.app_context():
        photo = ComplaintPhoto.query.one(); pid = photo.id
        assert '/' not in photo.filename and photo.filename.endswith('.jpg')
        assert (Path(app.config['UPLOAD_FOLDER']) / photo.filename).exists()
    assert client.get(f'/photos/{pid}').status_code == 200
    client.post('/auth/logout')
    assert client.get(f'/photos/{pid}').status_code == 302


def test_complaint_hourly_limit(app, client, login):
    login('citizen@test.invalid')
    with app.app_context(): area = Region.query.filter_by(level='area').first().id; before = Complaint.query.count()
    # Fixture owner already has two recent reports, so only three more are allowed.
    for _ in range(3): assert client.post('/complaints/new', data=submission(area)).status_code == 302
    assert client.post('/complaints/new', data=submission(area)).status_code == 429
    with app.app_context(): assert Complaint.query.count() == before + 3


def test_notification_read_is_user_scoped(app, client, login):
    uid = login('citizen@test.invalid')
    with app.app_context():
        other = User.query.filter_by(email='neighbour@test.invalid').one()
        db.session.add_all([Notification(user_id=uid, message='Mine'), Notification(user_id=other.id, message='Theirs')]); db.session.commit()
    client.post('/notifications/read')
    with app.app_context():
        assert Notification.query.filter_by(message='Mine').one().read
        assert not Notification.query.filter_by(message='Theirs').one().read
