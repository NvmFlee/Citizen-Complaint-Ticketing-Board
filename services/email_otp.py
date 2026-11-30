import secrets
import smtplib
import ssl
from datetime import timedelta
from email.message import EmailMessage
from email.utils import formataddr
from flask import current_app
from werkzeug.security import generate_password_hash, check_password_hash
from extensions import db
from models import OTPCode, utcnow


def send_email(recipient, subject, text):
    config = current_app.config
    if not config['EMAIL_ENABLED']:
        return False
    if not config['SMTP_USERNAME'] or not config['SMTP_PASSWORD']:
        return False
    msg = EmailMessage()
    msg['From'] = formataddr((config['MAIL_FROM_NAME'], config['SMTP_USERNAME']))
    msg['To'] = recipient
    msg['Subject'] = subject
    msg.set_content(text)
    try:
        with smtplib.SMTP(config['SMTP_HOST'], config['SMTP_PORT'], timeout=15) as smtp:
            smtp.ehlo()
            smtp.starttls(context=ssl.create_default_context())
            smtp.ehlo()
            smtp.login(config['SMTP_USERNAME'], config['SMTP_PASSWORD'])
            smtp.send_message(msg)
        return True
    except (smtplib.SMTPException, OSError):
        current_app.logger.warning('Email delivery failed. Check SMTP configuration and connectivity.')
        return False


def issue_otp(user, purpose):
    # A replacement token is only activated after successful delivery.
    code = f'{secrets.randbelow(1000000):06d}'
    if not send_email(user.email, 'Your Citizen Complaint Board verification code', f'Hello {user.name},\n\nYour verification code is {code}.\nIt expires in 10 minutes and can be used once.\n\nIf you did not request this, you can ignore this email.\n\nCitizen Complaint Board'):
        return False
    OTPCode.query.filter_by(user_id=user.id, purpose=purpose, consumed=False).update({'consumed': True})
    db.session.add(OTPCode(user_id=user.id, purpose=purpose, code_hash=generate_password_hash(code), expires_at=utcnow() + timedelta(seconds=current_app.config['OTP_TTL_SECONDS'])))
    db.session.commit()
    return True


def verify_otp(user_id, purpose, code):
    token = OTPCode.query.filter_by(user_id=user_id, purpose=purpose, consumed=False).order_by(OTPCode.id.desc()).first()
    if not token or token.expires_at <= utcnow():
        return False, 'This code has expired. Request a new one.'
    if token.wrong_tries >= current_app.config['OTP_MAX_ATTEMPTS']:
        return False, 'This verification attempt is locked. Request a new code after the resend cooldown.'
    if not check_password_hash(token.code_hash, code):
        OTPCode.query.filter_by(id=token.id, consumed=False).filter(OTPCode.wrong_tries < current_app.config['OTP_MAX_ATTEMPTS']).update({'wrong_tries': OTPCode.wrong_tries + 1})
        db.session.commit()
        db.session.refresh(token)
        remaining = max(0, current_app.config['OTP_MAX_ATTEMPTS'] - token.wrong_tries)
        return False, f'Incorrect code. {remaining} attempts remaining.'
    # Atomic consume prevents concurrent requests from using a code twice.
    changed = OTPCode.query.filter_by(id=token.id, consumed=False).filter(OTPCode.wrong_tries < current_app.config['OTP_MAX_ATTEMPTS'], OTPCode.expires_at > utcnow()).update({'consumed': True})
    db.session.commit()
    return (True, '') if changed else (False, 'This code has already been used.')
