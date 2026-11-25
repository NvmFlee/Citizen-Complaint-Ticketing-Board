from pathlib import Path
from datetime import timedelta
from zoneinfo import ZoneInfo
from flask import Flask, render_template, request
from flask_login import current_user
from sqlalchemy import event
from sqlalchemy.engine import Engine
from config import Config
from extensions import db, login_manager, csrf, limiter


@event.listens_for(Engine, 'connect')
def sqlite_rules(connection, record):
    import sqlite3
    if isinstance(connection, sqlite3.Connection):
        connection.execute('PRAGMA foreign_keys=ON')
        connection.execute('PRAGMA busy_timeout=10000')


def create_app(overrides=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(Config)
    if overrides:
        app.config.update(overrides)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    Path(app.config['UPLOAD_FOLDER']).mkdir(parents=True, exist_ok=True)
    app.permanent_session_lifetime = timedelta(hours=8)
    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Sign in to open your complaint portal.'
    login_manager.login_message_category = 'info'
    from models import User, Notification, Region, utcnow
    from services.workflow import CATEGORIES, STATUSES

    @login_manager.user_loader
    def load_user(user_id):
        try:
            user = db.session.get(User, int(user_id))
        except (ValueError, TypeError):
            return None
        return user if user and user.is_active else None

    from routes import public, auth, citizen, admin, superadmin, api
    for module in (public, auth, citizen, admin, superadmin, api):
        app.register_blueprint(module.bp)

    @app.template_filter('localdate')
    def localdate(value, format='%d %b %Y'):
        if not value: return '—'
        # India has a fixed UTC+05:30 offset, including on Windows without tzdata.
        return (value + timedelta(hours=5, minutes=30)).strftime(format)

    @app.template_filter('relative')
    def relative(value):
        seconds = max(0, (utcnow() - value).total_seconds())
        if seconds < 60: return 'Just now'
        if seconds < 3600: return f'{int(seconds // 60)} min ago'
        if seconds < 86400: return f'{int(seconds // 3600)} hr ago'
        return f'{int(seconds // 86400)} days ago'

    @app.context_processor
    def context():
        from urllib.parse import urlencode
        from services.workflow import affected_users
        def query_with_page(page):
            args = request.args.to_dict()
            args['page'] = page
            return urlencode(args)
        unread = Notification.query.filter_by(user_id=current_user.id, read=False).count() if current_user.is_authenticated else 0
        return {'categories': CATEGORIES, 'statuses': STATUSES, 'now': utcnow(), 'unread_count': unread, 'all_areas': Region.query.filter_by(level='area', active=True).all(), 'site_name': 'Citizen Complaint Board', 'query_with_page': query_with_page, 'follower_count': lambda item: len(affected_users(item))}

    @app.before_request
    def session_lifetime():
        from flask import session
        if current_user.is_authenticated: session.permanent = True

    @app.after_request
    def headers(response):
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        if request.path != '/static/' and not request.path.startswith('/static/'):
            response.headers['Cache-Control'] = 'no-store'
        return response

    for code in (400, 403, 404, 413, 429, 500):
        def handler(error, code=code):
            if code == 500: db.session.rollback()
            descriptions = {400: 'The request could not be processed. Check the form and try again.', 403: 'Your account does not have access to this action.', 404: 'This page is unavailable or outside your account’s area.', 413: 'The upload is too large. Use up to three photos under 5 MB each.', 429: 'You have reached a request limit. Wait a little and try again.', 500: 'Something went wrong. Your existing reports are safe; please try again.'}
            return render_template('error.html', code=code, description=descriptions[code]), code
        app.register_error_handler(code, handler)

    with app.app_context():
        db.create_all()
        # Database triggers also protect activity logs from bulk SQL updates.
        db.session.execute(db.text("CREATE TRIGGER IF NOT EXISTS log_no_update BEFORE UPDATE ON activity_log BEGIN SELECT RAISE(ABORT, 'Activity log is read only'); END"))
        db.session.execute(db.text("CREATE TRIGGER IF NOT EXISTS log_no_delete BEFORE DELETE ON activity_log BEGIN SELECT RAISE(ABORT, 'Activity log is read only'); END"))
        db.session.execute(db.text("CREATE UNIQUE INDEX IF NOT EXISTS one_active_admin_per_area ON users(area_id) WHERE role='admin' AND status='active'"))
        db.session.commit()
        from services.regions import seed_regions
        seed_regions()
    return app


if __name__ == '__main__':
    from waitress import serve
    app = create_app()
    from services.scheduler import start_scheduler
    start_scheduler(app)
    print('Citizen Complaint Board: http://127.0.0.1:5000', flush=True)
    serve(app, host='127.0.0.1', port=5000, threads=6)
