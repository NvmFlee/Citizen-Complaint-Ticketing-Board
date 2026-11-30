"""Serve an isolated database copy for browser form tests, without email or AI."""
import sys
import sqlite3
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import create_app
from waitress import serve

root = Path(__file__).resolve().parents[1]
target = root / 'tmp' / 'browser-flow.db'
with sqlite3.connect(root / 'instance' / 'complaints.db') as source, sqlite3.connect(target) as destination:
    source.backup(destination)
app = create_app({'SQLALCHEMY_DATABASE_URI': 'sqlite:///' + target.as_posix(), 'UPLOAD_FOLDER': str(root / 'tmp' / 'flow-uploads'), 'SCHEDULER_ENABLED': False, 'EMAIL_ENABLED': False, 'AI_ENABLED': False, 'RATELIMIT_ENABLED': False})
print('Isolated browser-flow server: http://127.0.0.1:5001', flush=True)
serve(app, host='127.0.0.1', port=5001, threads=4)
