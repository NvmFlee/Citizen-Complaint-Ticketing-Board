import json
from datetime import timedelta
from io import BytesIO
from pathlib import Path
from PIL import Image
import pytest
import requests
from extensions import db
from models import User, Complaint, ComplaintPhoto, OTPCode, Region, SupportVote, AILog, utcnow
from services.ai_priority import analyse, check_photo, complete_json, reserve_build_call
from services.workflow import affected_users
from services.duplicates import merge


class JSONResponse:
    def __init__(self, content): self.content = content
    def raise_for_status(self): pass
    def json(self): return {'choices': [{'message': {'content': json.dumps(self.content)}}]}


def test_valid_ai_response_updates_scoring(app, monkeypatch):
    app.config.update(AI_ENABLED=True, AI_MODEL='test-model')
    payload = {'urgency': 85, 'importance': 70, 'emergency': False, 'suggested_category': 'Street Lighting', 'language': 'English', 'english_summary': 'The library light is not working.', 'people_affected': 12, 'reason': 'A dark route used by students needs prompt attention.'}
    monkeypatch.setattr(requests, 'post', lambda *a, **k: JSONResponse(payload))
    with app.app_context():
        item = Complaint.query.first(); analyse(item)
        assert item.ai_source == 'ai' and item.urgency == 85 and item.people_affected == 12
        assert item.summary == payload['english_summary']
        assert AILog.query.filter_by(purpose='priority', success=True).count() == 1


def test_invalid_ai_fields_fall_back(app, monkeypatch):
    app.config.update(AI_ENABLED=True, AI_MODEL='test-model')
    monkeypatch.setattr(requests, 'post', lambda *a, **k: JSONResponse({'urgency': 999, 'importance': 'high', 'emergency': 'yes'}))
    with app.app_context():
        item = Complaint.query.first(); analyse(item)
        assert item.ai_source == 'fallback' and 0 <= item.priority_score <= 100


def test_ai_outage_falls_back(app, monkeypatch):
    app.config.update(AI_ENABLED=True, AI_MODEL='test-model')
    def unavailable(*a, **k): raise requests.ConnectionError('Test connection failure')
    monkeypatch.setattr(requests, 'post', unavailable)
    with app.app_context():
        item = Complaint.query.first(); analyse(item)
        assert item.ai_source == 'fallback'
        assert AILog.query.filter_by(purpose='priority', success=False).count() == 1


def test_photo_analysis_and_explicit_unavailable(app, monkeypatch):
    app.config.update(AI_ENABLED=True, AI_VISION_MODEL='test-vision')
    with app.app_context():
        image_path = Path(app.config['UPLOAD_FOLDER']) / 'test.jpg'
        Image.new('RGB', (30, 30), '#777777').save(image_path, 'JPEG')
        image = ComplaintPhoto(complaint_id=Complaint.query.first().id, filename='test.jpg', kind='before')
        db.session.add(image); db.session.commit()
        monkeypatch.setattr(requests, 'post', lambda *a, **k: JSONResponse({'matches': True, 'reason': 'The image is consistent with the reported light fixture.'}))
        check_photo(image)
        assert image.check_status == 'consistent'
        app.config['AI_ENABLED'] = False
        check_photo(image)
        assert image.check_status == 'unavailable'
        assert 'data:image' not in AILog.query.filter_by(purpose='photo_check').one().request_json


def test_build_request_limit_is_durable_and_attempt_based(app):
    app.config['BUILD_AI_TEST_CALL_LIMIT'] = 2
    with app.app_context():
        reserve_build_call(); reserve_build_call()
        with pytest.raises(RuntimeError): reserve_build_call()
        assert json.loads(Path(app.config['BUILD_USAGE_FILE']).read_text())['ai_calls'] == 2


def test_registration_verifies_email_before_access(app, client, monkeypatch):
    import services.email_otp as email_service
    monkeypatch.setattr(email_service, 'send_email', lambda *a, **k: True)
    with app.app_context(): area = Region.query.filter_by(name='ABES Campus', level='area').one().id
    response = client.post('/auth/register', data={'name': 'New Citizen', 'email': 'newcitizen@test.invalid', 'password': 'StrongPassword123', 'confirm_password': 'StrongPassword123', 'role': 'citizen', 'area_id': area, 'terms': 'on'})
    assert response.status_code == 302
    assert client.get('/portal').status_code == 302
    with app.app_context():
        user = User.query.filter_by(email='newcitizen@test.invalid').one()
        assert not user.email_verified
        token = OTPCode.query.filter_by(user_id=user.id).one()
        from werkzeug.security import generate_password_hash
        token.code_hash = generate_password_hash('654321'); db.session.commit()
    client.post('/auth/verify', data={'code': '654321'})
    assert client.get('/portal').status_code == 200


def test_ten_duplicate_reporters_remain_unique(app):
    with app.app_context():
        primary = Complaint.query.first()
        admin = User.query.filter_by(role='admin').first()
        password_hash = User.query.first().password_hash
        for i in range(9):
            reporter = User(name=f'Duplicate reporter {i}', email=f'dup{i}@test.invalid', role='citizen', area_id=primary.area_id, email_verified=True, status='active', password_hash=password_hash)
            db.session.add(reporter); db.session.flush()
            source = Complaint(ticket=f'CCB-2026-{i+3:05d}', citizen_id=reporter.id, area_id=primary.area_id, title=primary.title, description=primary.description, category=primary.category, due_at=primary.due_at)
            db.session.add(source); db.session.commit()
            merge(source, primary, admin, 'These reports describe the same issue at the same place.')
        assert len(affected_users(primary)) == 10
        assert SupportVote.query.filter_by(complaint_id=primary.id).count() == 9
        assert len(primary.merged_reports) == 9


def test_campus_part_cannot_belong_to_another_area(app, client, login):
    login('citizen@test.invalid')
    with app.app_context():
        other_area = Region.query.filter_by(name='Crossings Republik', level='area').one().id
        part = Region.query.filter_by(level='campus_part').first().id
    response = client.post('/complaints/new', data={'title': 'A broken light in the wrong part', 'description': 'A report with a mismatched campus sub-area should not be accepted.', 'category': 'Other', 'area_id': other_area, 'campus_part_id': part, 'accurate': 'on'})
    assert b'within the selected area' in response.data
    with app.app_context(): assert Complaint.query.count() == 2


def test_pagination_preserves_filter_arguments(app, client, login):
    login('super@test.invalid')
    with app.app_context():
        original = Complaint.query.first()
        for i in range(16):
            db.session.add(Complaint(ticket=f'CCB-2026-{i+3:05d}', citizen_id=original.citizen_id, area_id=original.area_id, title=original.title, description=original.description, category=original.category, due_at=original.due_at))
        db.session.commit()
    response = client.get('/admin/complaints?category=Street+Lighting&sort=priority')
    assert response.status_code == 200
    assert b'page=2' in response.data and b'category=Street+Lighting' in response.data


def test_reassessment_is_role_area_scoped_and_audited(app, client, login):
    from models import ActivityLog
    login('citizen@test.invalid')
    assert client.post('/admin/complaints/CCB-2026-00001/analyse').status_code == 403
    login('admin@test.invalid')
    assert client.post('/admin/complaints/CCB-2026-00002/analyse').status_code == 404
    assert client.post('/admin/complaints/CCB-2026-00001/analyse').status_code == 302
    with app.app_context():
        assert Complaint.query.first().ai_source == 'fallback'
        assert ActivityLog.query.filter_by(action='Complaint priority reassessed').count() == 1


def test_malformed_model_catalogue_fails_safely(app, monkeypatch):
    from services.ai_priority import discover_models
    class CatalogueResponse:
        def raise_for_status(self): pass
        def json(self): return {'data': None}
    monkeypatch.setattr(requests, 'get', lambda *a, **k: CatalogueResponse())
    with app.app_context(): assert discover_models() == []
