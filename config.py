import os
import secrets
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / '.env')


def local_secret():
    # Keep sessions valid across restarts without putting a secret in source code.
    directory = ROOT / 'private'
    directory.mkdir(exist_ok=True)
    path = directory / 'session.key'
    if not path.exists():
        try:
            with path.open('x', encoding='utf-8') as handle:
                handle.write(secrets.token_hex(32))
        except FileExistsError:
            pass
    return path.read_text(encoding='utf-8').strip()


class Config:
    SECRET_KEY = os.getenv('SECRET_KEY') or local_secret()
    SQLALCHEMY_DATABASE_URI = os.getenv('DATABASE_URL') or 'sqlite:///' + (ROOT / 'instance' / 'complaints.db').as_posix()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    MAX_CONTENT_LENGTH = 18 * 1024 * 1024
    UPLOAD_FOLDER = str(ROOT / 'instance' / 'uploads')
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    SESSION_COOKIE_SECURE = os.getenv('COOKIE_SECURE', 'false').lower() == 'true'
    REMEMBER_COOKIE_HTTPONLY = True
    WTF_CSRF_TIME_LIMIT = 3600
    RATELIMIT_STORAGE_URI = 'memory://'
    RATELIMIT_HEADERS_ENABLED = True
    SMTP_HOST = os.getenv('SMTP_HOST', 'smtp.gmail.com')
    SMTP_PORT = int(os.getenv('SMTP_PORT', '587'))
    SMTP_USERNAME = os.getenv('SMTP_USERNAME', '')
    SMTP_PASSWORD = os.getenv('SMTP_PASSWORD', '').replace(' ', '')
    MAIL_FROM_NAME = os.getenv('MAIL_FROM_NAME', 'Citizen Complaint Board')
    SMTP_TEST_RECIPIENT = os.getenv('SMTP_TEST_RECIPIENT', '')
    AGENTROUTER_BASE_URL = os.getenv('AGENTROUTER_BASE_URL', 'https://co.agentrouter.org/v1').rstrip('/')
    AGENTROUTER_API_KEY = os.getenv('AGENTROUTER_API_KEY', '')
    AI_MODEL = os.getenv('AI_MODEL', '')
    AI_VISION_MODEL = os.getenv('AI_VISION_MODEL', '')
    BUILD_AI_TEST_CALL_LIMIT = int(os.getenv('BUILD_AI_TEST_CALL_LIMIT', '5'))
    BUILD_EMAIL_TEST_LIMIT = int(os.getenv('BUILD_EMAIL_TEST_LIMIT', '3'))
    BUILD_USAGE_FILE = str(ROOT / 'private' / 'build_usage.json')
    EMAIL_ENABLED = True
    AI_ENABLED = True
    SCHEDULER_ENABLED = True
    PUBLIC_BASE_URL = os.getenv('PUBLIC_BASE_URL', 'http://127.0.0.1:5000')
    OTP_TTL_SECONDS = 600
    OTP_MAX_ATTEMPTS = 5
    COMPLAINTS_PER_HOUR = 5
    TESTING = False
