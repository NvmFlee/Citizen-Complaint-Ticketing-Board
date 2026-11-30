import pytest
from app import create_app
from extensions import db
from models import User, Region, Complaint, utcnow
from datetime import timedelta


@pytest.fixture
def app(tmp_path):
    app = create_app({'TESTING': True, 'SQLALCHEMY_DATABASE_URI': 'sqlite:///' + (tmp_path / 'test.db').as_posix(), 'UPLOAD_FOLDER': str(tmp_path / 'uploads'), 'BUILD_USAGE_FILE': str(tmp_path / 'usage.json'), 'SECRET_KEY': 'test-only-session-key', 'WTF_CSRF_ENABLED': False, 'EMAIL_ENABLED': False, 'AI_ENABLED': False, 'SCHEDULER_ENABLED': False, 'RATELIMIT_ENABLED': False})
    with app.app_context():
        campus = Region.query.filter_by(name='ABES Campus', level='area').one()
        crossing = Region.query.filter_by(name='Crossings Republik', level='area').one()
        for email, role, area, status in [('citizen@test.invalid', 'citizen', campus, 'active'), ('neighbour@test.invalid', 'citizen', campus, 'active'), ('outsider@test.invalid', 'citizen', crossing, 'active'), ('admin@test.invalid', 'admin', campus, 'active'), ('otheradmin@test.invalid', 'admin', crossing, 'active'), ('pending@test.invalid', 'admin', campus, 'pending'), ('super@test.invalid', 'superadmin', None, 'active')]:
            user = User(name=email.split('@')[0].capitalize(), email=email, role=role, area_id=area.id if area else None, status=status, email_verified=True)
            user.set_password('Password12345')
            db.session.add(user)
        db.session.commit()
        owner = User.query.filter_by(email='citizen@test.invalid').one()
        for index, area in enumerate([campus, crossing], 1):
            c = Complaint(ticket=f'CCB-2026-{index:05d}', citizen_id=owner.id, area_id=area.id, title='A broken streetlight by the entrance', description='The streetlight has been broken for several evenings. The path needs lighting.', category='Street Lighting', due_at=utcnow()+timedelta(days=5))
            db.session.add(c)
        db.session.commit()
    yield app
    with app.app_context(): db.session.remove()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def login(app, client):
    def sign_in(email):
        with app.app_context(): user = User.query.filter_by(email=email).one(); uid = user.id
        with client.session_transaction() as session:
            session.clear()
            session['_user_id'] = str(uid)
            session['_fresh'] = True
        return uid
    return sign_in
