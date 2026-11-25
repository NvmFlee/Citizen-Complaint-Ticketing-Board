import os
import secrets
from pathlib import Path
from app import create_app
from extensions import db
from models import User


def setup_superadmin(app):
    with app.app_context():
        email = os.getenv('SUPERADMIN_EMAIL', '').strip().lower()
        if not email:
            raise SystemExit('Fill SUPERADMIN_EMAIL in .env first.')
        user = User.query.filter_by(email=email).first()
        if user:
            if user.role != 'superadmin':
                raise SystemExit('That email belongs to another account. Choose a separate Super Admin email.')
            print('Super Admin already exists. No password was changed.')
            return
        password = secrets.token_urlsafe(18) + '7a'
        user = User(name=os.getenv('SUPERADMIN_NAME', 'Super Admin'), email=email, role='superadmin', status='active', email_verified=True)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        path = Path(app.root_path) / 'private' / 'initial-logins.md'
        path.parent.mkdir(exist_ok=True)
        with path.open('a', encoding='utf-8') as handle:
            handle.write(f'# Initial local login details\n\nKeep this file private.\n\n## Super Admin\n\nEmail: {email}\nPassword: {password}\n\nSign in at http://127.0.0.1:5000/auth/login. Admin sign-in also requires an email OTP.\n')
        print('Super Admin created. Credentials saved in private/initial-logins.md.')


if __name__ == '__main__':
    setup_superadmin(create_app())
