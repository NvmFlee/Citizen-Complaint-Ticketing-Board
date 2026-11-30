"""Issue local signed sessions for read-only UI quality checks.

This is a developer script with filesystem access, not a website route.
Its output is captured by browser_check.cjs and never written to build logs.
"""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import create_app
from models import User

app = create_app({'SCHEDULER_ENABLED': False})
with app.app_context():
    serializer = app.session_interface.get_signing_serializer(app)
    result = {}
    for name, user in [('citizen', User.query.filter_by(role='citizen', is_sample=True).first()), ('superadmin', User.query.filter_by(role='superadmin').first())]:
        if user:
            result[name] = serializer.dumps({'_user_id': str(user.id), '_fresh': True})
    print(json.dumps(result))
