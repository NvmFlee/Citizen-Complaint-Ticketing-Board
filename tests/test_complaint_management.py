"""Ownership, lifecycle, and atomicity checks for citizen edit/delete actions."""
from datetime import timedelta
from html import unescape
from io import BytesIO
from pathlib import Path
import re

from PIL import Image
import pytest
import requests

from extensions import db
from models import ActivityLog, AILog, Complaint, ComplaintPhoto, Notification, Region, StatusHistory, SupportVote, User, utcnow
from services.ai_priority import daily_brief
from services.duplicates import merge
from services.workflow import CATEGORIES, affected_users


TICKET = 'CCB-2026-00001'
OTHER_AREA_TICKET = 'CCB-2026-00002'
MERGED_TICKET = 'CCB-2026-00003'


@pytest.fixture(autouse=True)
def prevent_live_requests(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError('Complaint-management tests must not call external services.')
    monkeypatch.setattr(requests.sessions.Session, 'request', blocked)


def edit_payload(app, complaint_ticket=TICKET, **changes):
    with app.app_context():
        item = Complaint.query.filter_by(ticket=complaint_ticket).one()
        values = {
            'title': item.title,
            'description': item.description,
            'category': item.category,
            'area_id': str(item.area_id),
            'campus_part_id': str(item.campus_part_id or ''),
            'latitude': str(item.latitude) if item.latitude is not None else '',
            'longitude': str(item.longitude) if item.longitude is not None else '',
            'accurate': 'on',
        }
    values.update(changes)
    return values


def record_snapshot(app, ticket=TICKET):
    fields = ('id', 'ticket', 'citizen_id', 'title', 'description', 'category', 'area_id', 'campus_part_id', 'latitude', 'longitude', 'status', 'created_at', 'due_at', 'resolved_at', 'closed_at', 'reopen_count', 'merged_into_id', 'priority_score', 'urgency', 'importance', 'summary', 'override_score', 'is_sample')
    with app.app_context():
        item = Complaint.query.filter_by(ticket=ticket).one()
        return {field: getattr(item, field) for field in fields}


def valid_upload(name='replacement.png'):
    stream = BytesIO()
    Image.new('RGB', (32, 32), '#777777').save(stream, 'PNG')
    stream.seek(0)
    return stream, name


def attach_photos(app, ticket=TICKET, before=1, after=0):
    result = {'before': [], 'after': []}
    with app.app_context():
        item = Complaint.query.filter_by(ticket=ticket).one()
        for kind, count in [('before', before), ('after', after)]:
            for index in range(count):
                filename = f'existing-{item.id}-{kind}-{index}.jpg'
                path = Path(app.config['UPLOAD_FOLDER']) / filename
                Image.new('RGB', (32, 32), '#555555').save(path, 'JPEG')
                photo = ComplaintPhoto(complaint_id=item.id, filename=filename, kind=kind)
                db.session.add(photo)
                db.session.flush()
                result[kind].append((photo.id, filename))
        db.session.commit()
    return result


def complaint_links(response):
    return set(re.findall(r'href="(/complaints/CCB-[^"]+)"', response.get_data(as_text=True)))


def csrf_token(response):
    html = response.get_data(as_text=True)
    field = re.search(r'<input\b[^>]*\bname="csrf_token"[^>]*>', html)
    assert field, 'The management form must include a CSRF field.'
    value = re.search(r'\bvalue="([^"]+)"', field.group(0))
    assert value
    return unescape(value.group(1))


def linked_source(app, reporter_email='outsider@test.invalid'):
    """Use the real merge service so implicit-vote provenance is recorded."""
    with app.app_context():
        target = Complaint.query.filter_by(ticket=TICKET).one()
        reporter = User.query.filter_by(email=reporter_email).one()
        admin = User.query.filter_by(email='admin@test.invalid').one()
        created = utcnow() - timedelta(days=1)
        source = Complaint(ticket=MERGED_TICKET, citizen_id=reporter.id, area_id=target.area_id, title=target.title, description=target.description, category=target.category, created_at=created, due_at=created + timedelta(days=CATEGORIES[target.category]))
        db.session.add(source)
        db.session.commit()
        merge(source, target, admin, 'Both reports describe the same broken light in the same location.')
        return source.id, target.id, reporter.id, source.created_at, source.due_at


def test_anonymous_edit_and_delete_require_login(client):
    for action in ('edit', 'delete'):
        assert client.get(f'/complaints/{TICKET}/{action}').status_code == 302
        assert client.post(f'/complaints/{TICKET}/{action}', data={'confirm_delete': 'yes'}).status_code == 302


@pytest.mark.parametrize('email', ['neighbour@test.invalid', 'outsider@test.invalid', 'admin@test.invalid', 'otheradmin@test.invalid', 'super@test.invalid'])
def test_foreign_owners_and_non_citizen_roles_cannot_manage(app, client, login, email):
    before = record_snapshot(app)
    login(email)
    for action in ('edit', 'delete'):
        get = client.get(f'/complaints/{TICKET}/{action}')
        assert get.status_code in (403, 404), (email, action, 'GET')
        data = edit_payload(app, title='An unauthorised replacement title') if action == 'edit' else {'confirm_delete': 'yes'}
        post = client.post(f'/complaints/{TICKET}/{action}', data=data)
        assert post.status_code in (403, 404), (email, action, 'POST')
    assert record_snapshot(app) == before


def test_owner_can_edit_their_report_outside_their_home_area(app, client, login):
    login('citizen@test.invalid')
    before = record_snapshot(app, OTHER_AREA_TICKET)
    assert client.get(f'/complaints/{OTHER_AREA_TICKET}/edit').status_code == 200
    response = client.post(f'/complaints/{OTHER_AREA_TICKET}/edit', data=edit_payload(app, OTHER_AREA_TICKET, title='The entrance light still needs urgent inspection'))
    assert response.status_code == 302
    after = record_snapshot(app, OTHER_AREA_TICKET)
    assert after['title'] != before['title']
    assert after['area_id'] == before['area_id']
    assert after['citizen_id'] == before['citizen_id']


def test_edit_get_preloads_values_without_mutating(app, client, login):
    login('citizen@test.invalid')
    before = record_snapshot(app)
    response = client.get(f'/complaints/{TICKET}/edit')
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    field = re.search(r'<input\b[^>]*\bname="title"[^>]*>', html)
    assert field
    assert f'value="{before["title"]}"' in field.group(0)
    assert before['description'] in html
    assert record_snapshot(app) == before
    with app.app_context():
        assert AILog.query.count() == 0
        assert ActivityLog.query.count() == 0
        assert StatusHistory.query.count() == 0


def test_valid_edit_preserves_identity_and_age_and_records_history(app, client, login):
    owner_id = login('citizen@test.invalid')
    with app.app_context():
        item = Complaint.query.filter_by(ticket=TICKET).one()
        item.created_at = utcnow() - timedelta(days=3)
        item.due_at = item.created_at + timedelta(days=CATEGORIES[item.category])
        created = item.created_at
        original_id = item.id
        other_user = User.query.filter_by(email='neighbour@test.invalid').one().id
        campus = Region.query.filter_by(name='Hostel', level='campus_part').one().id
        db.session.commit()
    data = edit_payload(app, title='No drinking water is available in the hostel', description='No drinking water is available in the hostel. About 40 students have been affected since yesterday.', category='Water Supply', campus_part_id=str(campus), latitude='28.6348', longitude='77.4494', ticket='CCB-2099-99999', citizen_id=str(other_user), created_at='2099-01-01', status='closed', override_score='100', priority_score='100')
    assert client.post(f'/complaints/{TICKET}/edit', data=data).status_code == 302
    with app.app_context():
        item = Complaint.query.filter_by(ticket=TICKET).one()
        assert item.id == original_id and item.citizen_id == owner_id
        assert item.created_at == created and item.ticket == TICKET
        assert item.title == data['title'] and item.description == data['description']
        assert item.category == 'Water Supply' and item.campus_part_id == campus
        assert item.latitude == pytest.approx(28.6348) and item.longitude == pytest.approx(77.4494)
        assert item.due_at == created + timedelta(days=CATEGORIES['Water Supply'])
        assert item.status == 'submitted' and item.override_score is None
        assert item.ai_source == 'fallback' and item.summary
        assert item.priority_reason and 0 <= item.priority_score <= 100
        assert ActivityLog.query.filter_by(target=TICKET).count() >= 1
        history = StatusHistory.query.filter_by(complaint_id=item.id).all()
        assert history and any(row.actor_id == owner_id for row in history)
        assert AILog.query.filter_by(complaint_id=item.id).count() >= 1


def test_edit_retains_keyword_emergency_when_valid_provider_response_downgrades_it(app, client, login, monkeypatch):
    login('citizen@test.invalid')
    calls = []
    provider_payload = {
        'urgency': 10,
        'importance': 10,
        'emergency': False,
        'suggested_category': 'Street Lighting',
        'language': 'English',
        'english_summary': 'A maintenance issue needs routine review.',
        'people_affected': 1,
        'reason': 'Routine maintenance can be reviewed during normal working hours.',
    }

    def low_priority_response(purpose, user_content, **kwargs):
        calls.append((purpose, user_content, kwargs['complaint'].ticket))
        return provider_payload.copy()

    monkeypatch.setattr('services.ai_priority.complete_json', low_priority_response)
    data = edit_payload(app, description='There is a gas leak next to the entrance. A strong smell is spreading near the walkway and needs immediate attention.')
    assert client.post(f'/complaints/{TICKET}/edit', data=data).status_code == 302
    assert len(calls) == 1 and calls[0][0] == 'priority' and calls[0][2] == TICKET
    assert 'gas leak' in calls[0][1]
    with app.app_context():
        item = Complaint.query.filter_by(ticket=TICKET).one()
        assert item.description == data['description'] and item.ai_source == 'ai'
        assert item.emergency is True
        assert item.priority_score >= 90 and item.priority_label == 'Critical'
        # Later age refreshes must retain the effective emergency assessment.
        from services.workflow import recalculate
        recalculate(item)
        db.session.commit()
        assert item.emergency is True and item.priority_score >= 90


def test_invalid_edit_fields_leave_every_record_value_unchanged(app, client, login):
    login('citizen@test.invalid')
    before = record_snapshot(app)
    with app.app_context():
        crossing = Region.query.filter_by(name='Crossings Republik', level='area').one().id
        campus_part = Region.query.filter_by(level='campus_part').first().id
    invalid = [
        ('short title', {'title': 'Short'}),
        ('short description', {'description': 'Too short'}),
        ('invalid category', {'category': 'Not a category'}),
        ('invalid area', {'area_id': '999999'}),
        ('mismatched campus part', {'area_id': str(crossing), 'campus_part_id': str(campus_part)}),
        ('invalid coordinates', {'latitude': 'nan', 'longitude': '77.4494'}),
        ('missing confirmation', {'accurate': ''}),
    ]
    for case, changes in invalid:
        data = edit_payload(app, title='This title must not be saved by an invalid request')
        data.update(changes)
        response = client.post(f'/complaints/{TICKET}/edit', data=data)
        assert response.status_code in (200, 302, 400), case
        assert record_snapshot(app) == before, case
    with app.app_context():
        assert ActivityLog.query.count() == 0
        assert StatusHistory.query.count() == 0
        assert AILog.query.count() == 0


def test_invalid_photo_replacement_is_atomic_and_keeps_original_file(app, client, login):
    login('citizen@test.invalid')
    photos = attach_photos(app)
    photo_id, filename = photos['before'][0]
    before = record_snapshot(app)
    files_before = {p.name for p in Path(app.config['UPLOAD_FOLDER']).iterdir()}
    data = edit_payload(app, title='This title must not survive a rejected photo replacement', remove_photo_ids=[str(photo_id)])
    data['photos'] = (BytesIO(b'<script>This is not a photograph.</script>'), 'fake.jpg')
    response = client.post(f'/complaints/{TICKET}/edit', data=data, content_type='multipart/form-data')
    assert response.status_code in (200, 302, 400)
    assert record_snapshot(app) == before
    assert {p.name for p in Path(app.config['UPLOAD_FOLDER']).iterdir()} == files_before
    with app.app_context():
        assert db.session.get(ComplaintPhoto, photo_id) is not None
        assert ComplaintPhoto.query.count() == 1
        assert ActivityLog.query.count() == 0
    assert (Path(app.config['UPLOAD_FOLDER']) / filename).exists()


def test_before_photo_limit_does_not_remove_or_leave_orphan_uploads(app, client, login):
    login('citizen@test.invalid')
    attach_photos(app, before=3, after=1)
    before = record_snapshot(app)
    files_before = {p.name for p in Path(app.config['UPLOAD_FOLDER']).iterdir()}
    data = edit_payload(app, title='A fourth before photo must not change this report')
    data['photos'] = valid_upload()
    response = client.post(f'/complaints/{TICKET}/edit', data=data, content_type='multipart/form-data')
    assert response.status_code in (200, 302, 400)
    assert record_snapshot(app) == before
    assert {p.name for p in Path(app.config['UPLOAD_FOLDER']).iterdir()} == files_before
    with app.app_context(): assert ComplaintPhoto.query.count() == 4


def test_photo_removal_and_replacement_allow_three_before_plus_after(app, client, login):
    login('citizen@test.invalid')
    photos = attach_photos(app, before=3, after=1)
    remove_id, remove_name = photos['before'][0]
    old_ids = {pid for group in photos.values() for pid, _ in group}
    data = edit_payload(app, title='Updated issue with a current replacement photograph', remove_photo_ids=[str(remove_id)])
    data['photos'] = valid_upload('../../replacement.png')
    assert client.post(f'/complaints/{TICKET}/edit', data=data, content_type='multipart/form-data').status_code == 302
    with app.app_context():
        item = Complaint.query.filter_by(ticket=TICKET).one()
        assert len([p for p in item.photos if p.kind == 'before']) == 3
        assert len([p for p in item.photos if p.kind == 'after']) == 1
        assert db.session.get(ComplaintPhoto, remove_id) is None
        added = [p for p in item.photos if p.id not in old_ids]
        assert len(added) == 1 and added[0].filename.endswith('.jpg')
        assert '/' not in added[0].filename and '\\' not in added[0].filename
        assert (Path(app.config['UPLOAD_FOLDER']) / added[0].filename).exists()
    assert not (Path(app.config['UPLOAD_FOLDER']) / remove_name).exists()
    for _, filename in photos['before'][1:] + photos['after']:
        assert (Path(app.config['UPLOAD_FOLDER']) / filename).exists()


def test_photo_ids_from_other_reports_or_after_fix_cannot_be_removed(app, client, login):
    login('citizen@test.invalid')
    own = attach_photos(app, before=1, after=1)
    other = attach_photos(app, OTHER_AREA_TICKET)
    before = record_snapshot(app)
    for photo_id, filename in other['before'] + own['after']:
        data = edit_payload(app, title='An invalid removal must not edit this report', remove_photo_ids=[str(photo_id)])
        response = client.post(f'/complaints/{TICKET}/edit', data=data)
        assert response.status_code in (200, 302, 400, 403, 404)
        assert record_snapshot(app) == before
        assert (Path(app.config['UPLOAD_FOLDER']) / filename).exists()
        with app.app_context(): assert db.session.get(ComplaintPhoto, photo_id) is not None


@pytest.mark.parametrize('status', ['resolved', 'closed'])
def test_material_edit_reopens_completed_report_without_resetting_age(app, client, login, status):
    owner_id = login('citizen@test.invalid')
    with app.app_context():
        item = Complaint.query.filter_by(ticket=TICKET).one()
        item.created_at = utcnow() - timedelta(days=2)
        item.due_at = item.created_at + timedelta(days=CATEGORIES[item.category])
        item.status = status
        item.resolved_at = item.created_at + timedelta(days=1)
        item.closed_at = item.resolved_at + timedelta(hours=1) if status == 'closed' else None
        item.reopen_count = 2
        created, due = item.created_at, item.due_at
        db.session.commit()
    data = edit_payload(app, title='The repaired light still fails during the evening', description='The light worked after repair but now fails again in the evening. The path remains dark and needs another inspection.')
    assert client.post(f'/complaints/{TICKET}/edit', data=data).status_code == 302
    with app.app_context():
        item = Complaint.query.filter_by(ticket=TICKET).one()
        assert item.status == 'reopened' and item.reopen_count == 3
        assert item.resolved_at is None and item.closed_at is None
        assert item.created_at == created and item.due_at == due
        assert StatusHistory.query.filter_by(complaint_id=item.id, new_status='reopened', actor_id=owner_id).count() >= 1


def test_unchanged_completed_form_does_not_reopen_a_ticket(app, client, login):
    login('citizen@test.invalid')
    with app.app_context():
        item = Complaint.query.filter_by(ticket=TICKET).one()
        item.status = 'closed'
        item.resolved_at = utcnow() - timedelta(hours=2)
        item.closed_at = utcnow() - timedelta(hours=1)
        item.reopen_count = 1
        db.session.commit()
    before = record_snapshot(app)
    response = client.post(f'/complaints/{TICKET}/edit', data=edit_payload(app))
    assert response.status_code in (200, 302)
    after = record_snapshot(app)
    assert after['status'] == 'closed' and after['reopen_count'] == 1
    assert after['closed_at'] == before['closed_at']


def test_shared_primary_cannot_change_area_or_category_but_can_correct_text(app, client, login):
    linked_source(app, 'neighbour@test.invalid')
    login('citizen@test.invalid')
    with app.app_context():
        crossing = Region.query.filter_by(name='Crossings Republik', level='area').one().id
    before = record_snapshot(app)
    for changes in ({'area_id': str(crossing)}, {'category': 'Roads'}):
        data = edit_payload(app, title='This shared report must not be moved to another queue')
        data.update(changes)
        response = client.post(f'/complaints/{TICKET}/edit', data=data)
        assert response.status_code in (200, 302, 400, 403)
        assert record_snapshot(app) == before
    data = edit_payload(app, title='The broken light is next to the library entrance')
    assert client.post(f'/complaints/{TICKET}/edit', data=data).status_code == 302
    with app.app_context():
        item = Complaint.query.filter_by(ticket=TICKET).one()
        assert item.title == data['title'] and item.area_id == before['area_id'] and item.category == before['category']
        assert SupportVote.query.filter_by(complaint_id=item.id).count() == 1


def test_merged_source_cannot_edit_the_shared_issue(app, client, login):
    linked_source(app)
    login('outsider@test.invalid')
    before = record_snapshot(app, MERGED_TICKET)
    get = client.get(f'/complaints/{MERGED_TICKET}/edit')
    assert get.status_code in (302, 400, 403, 404)
    data = edit_payload(app, MERGED_TICKET, title='A merged report must not edit the primary issue')
    post = client.post(f'/complaints/{MERGED_TICKET}/edit', data=data)
    assert post.status_code in (200, 302, 400, 403, 404)
    assert record_snapshot(app, MERGED_TICKET) == before


def test_delete_get_is_confirmation_only_and_post_requires_yes(app, client, login):
    login('citizen@test.invalid')
    before = record_snapshot(app)
    response = client.get(f'/complaints/{TICKET}/delete')
    assert response.status_code == 200
    assert TICKET in response.get_data(as_text=True)
    assert record_snapshot(app) == before
    for confirmation in ({}, {'confirm_delete': 'no'}, {'confirm_delete': 'true'}):
        response = client.post(f'/complaints/{TICKET}/delete', data=confirmation)
        assert response.status_code in (200, 302, 400)
        assert record_snapshot(app) == before
    with app.app_context():
        assert ActivityLog.query.count() == 0
        assert StatusHistory.query.count() == 0
    assert client.post(f'/complaints/{TICKET}/delete', data={'confirm_delete': 'yes'}).status_code == 302
    with app.app_context():
        item = Complaint.query.filter_by(ticket=TICKET).one()
        assert item.status == 'deleted' and item.ticket == before['ticket']
        assert item.created_at == before['created_at']
        assert ActivityLog.query.filter_by(target=TICKET).count() >= 1
        assert StatusHistory.query.filter_by(complaint_id=item.id, new_status='deleted').count() >= 1


def test_deleting_a_recent_report_does_not_free_an_hourly_submission_slot(app, client, login):
    owner_id = login('citizen@test.invalid')
    app.config['COMPLAINTS_PER_HOUR'] = 2
    with app.app_context():
        reports = Complaint.query.filter_by(citizen_id=owner_id).all()
        assert len(reports) == 2
        assert all(item.created_at >= utcnow() - timedelta(hours=1) for item in reports)
    data = edit_payload(app, title='Another streetlight near the entrance needs attention')
    assert client.post(f'/complaints/{TICKET}/delete', data={'confirm_delete': 'yes'}).status_code == 302
    assert client.post('/complaints/new', data=data).status_code == 429
    with app.app_context():
        assert Complaint.query.filter_by(citizen_id=owner_id).count() == 2
        assert Complaint.query.filter_by(ticket=TICKET).one().status == 'deleted'
        assert AILog.query.count() == 0


def test_deleted_ticket_and_photos_are_hidden_and_counts_refresh(app, client, login):
    login('citizen@test.invalid')
    photo_id, _ = attach_photos(app)['before'][0]
    assert client.get(f'/photos/{photo_id}').status_code == 200
    assert client.post(f'/complaints/{TICKET}/delete', data={'confirm_delete': 'yes'}).status_code == 302
    for path in (f'/complaints/{TICKET}', f'/photos/{photo_id}', f'/complaints/{TICKET}/edit', f'/complaints/{TICKET}/delete'):
        assert client.get(path).status_code == 404
    for path in ('/my-complaints', '/community', '/portal'):
        assert f'/complaints/{TICKET}' not in complaint_links(client.get(path))
    login('super@test.invalid')
    assert f'/complaints/{TICKET}' not in complaint_links(client.get('/admin/complaints'))
    heatmap = client.get('/api/heatmap').get_json()
    assert [row['ticket'] for row in heatmap] == [OTHER_AREA_TICKET]
    with app.app_context():
        from routes.admin import report_data
        assert report_data(Complaint.query)['total'] == 1
        assert Complaint.query.count() == 2  # Soft deletion retains the historical record.
    assert client.get('/').status_code == 200
    assert client.get('/area-reports').status_code == 200


def test_delete_invalidates_cached_briefs_and_detaches_old_notification_links(app, client, login):
    owner_id = login('citizen@test.invalid')
    with app.app_context():
        item = Complaint.query.filter_by(ticket=TICKET).one()
        notification = Notification(user_id=owner_id, complaint_id=item.id, message='A prior update for this complaint.')
        db.session.add(notification)
        db.session.commit()
        notification_id = notification.id
        brief = daily_brief(None)
        assert TICKET in {job['ticket'] for job in brief['jobs']}
    client.post(f'/complaints/{TICKET}/delete', data={'confirm_delete': 'yes'})
    with app.app_context():
        assert TICKET not in {job['ticket'] for job in daily_brief(None)['jobs']}
        old_notice = db.session.get(Notification, notification_id)
        assert old_notice is not None and old_notice.complaint_id is None
    assert f'/complaints/{TICKET}' not in complaint_links(client.get('/notifications'))


def test_deleting_primary_detaches_and_reopens_live_merged_report(app, client, login):
    source_id, target_id, _, created, due = linked_source(app, 'neighbour@test.invalid')
    login('citizen@test.invalid')
    assert client.post(f'/complaints/{TICKET}/delete', data={'confirm_delete': 'yes'}).status_code == 302
    with app.app_context():
        target = db.session.get(Complaint, target_id)
        source = db.session.get(Complaint, source_id)
        assert target.status == 'deleted'
        assert source.status == 'reopened' and source.merged_into_id is None
        assert source.ticket == MERGED_TICKET and source.created_at == created and source.due_at == due
        assert StatusHistory.query.filter_by(complaint_id=source_id, new_status='reopened').count() >= 1
    login('neighbour@test.invalid')
    assert client.get(f'/complaints/{MERGED_TICKET}').status_code == 200
    assert f'/complaints/{MERGED_TICKET}' in complaint_links(client.get('/my-complaints'))


def test_deleting_merged_source_removes_only_its_implicit_vote(app, client, login):
    with app.app_context():
        target = Complaint.query.filter_by(ticket=TICKET).one()
        neighbour_id = User.query.filter_by(email='neighbour@test.invalid').one().id
        db.session.add(SupportVote(complaint_id=target.id, citizen_id=neighbour_id))
        db.session.commit()
    source_id, target_id, reporter_id, _, _ = linked_source(app)
    login('outsider@test.invalid')
    assert client.post(f'/complaints/{MERGED_TICKET}/delete', data={'confirm_delete': 'yes'}).status_code == 302
    with app.app_context():
        target = db.session.get(Complaint, target_id)
        assert db.session.get(Complaint, source_id).status == 'deleted'
        assert target.status == 'submitted' and target.ticket == TICKET
        votes = {v.citizen_id for v in SupportVote.query.filter_by(complaint_id=target_id).all()}
        assert reporter_id not in votes and neighbour_id in votes
        assert affected_users(target) == {target.citizen_id, neighbour_id}


def test_deleting_merged_source_preserves_its_preexisting_explicit_support(app, client, login):
    reporter_id = login('neighbour@test.invalid')
    assert client.post(f'/complaints/{TICKET}/support').status_code == 302
    source_id, target_id, _, _, _ = linked_source(app, 'neighbour@test.invalid')
    assert client.post(f'/complaints/{MERGED_TICKET}/delete', data={'confirm_delete': 'yes'}).status_code == 302
    with app.app_context():
        target = db.session.get(Complaint, target_id)
        assert db.session.get(Complaint, source_id).status == 'deleted'
        assert SupportVote.query.filter_by(complaint_id=target_id, citizen_id=reporter_id).count() == 1
        assert reporter_id in affected_users(target)


def test_legacy_merge_without_vote_provenance_preserves_support_conservatively(app, client, login):
    reporter_id = login('neighbour@test.invalid')
    with app.app_context():
        target = Complaint.query.filter_by(ticket=TICKET).one()
        source = Complaint(ticket=MERGED_TICKET, citizen_id=reporter_id, area_id=target.area_id, category=target.category, title=target.title, description=target.description, due_at=target.due_at, status='merged', merged_into=target)
        db.session.add(source)
        db.session.add(SupportVote(complaint_id=target.id, citizen_id=reporter_id))
        db.session.commit()
        target_id = target.id
    assert client.post(f'/complaints/{MERGED_TICKET}/delete', data={'confirm_delete': 'yes'}).status_code == 302
    with app.app_context():
        assert SupportVote.query.filter_by(complaint_id=target_id, citizen_id=reporter_id).count() == 1
        assert reporter_id in affected_users(db.session.get(Complaint, target_id))


def test_edit_and_delete_enforce_csrf_then_accept_valid_tokens(app, client, login):
    login('citizen@test.invalid')
    app.config['WTF_CSRF_ENABLED'] = True
    before = record_snapshot(app)
    assert client.post(f'/complaints/{TICKET}/edit', data=edit_payload(app, title='A forged form must not edit this complaint')).status_code == 400
    assert client.post(f'/complaints/{TICKET}/delete', data={'confirm_delete': 'yes'}).status_code == 400
    assert record_snapshot(app) == before
    data = edit_payload(app, title='A valid protected form updates this complaint')
    data['csrf_token'] = csrf_token(client.get(f'/complaints/{TICKET}/edit'))
    assert client.post(f'/complaints/{TICKET}/edit', data=data).status_code == 302
    token = csrf_token(client.get(f'/complaints/{TICKET}/delete'))
    assert client.post(f'/complaints/{TICKET}/delete', data={'confirm_delete': 'yes', 'csrf_token': token}).status_code == 302
    assert record_snapshot(app)['status'] == 'deleted'
