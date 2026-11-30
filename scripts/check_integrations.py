"""Read-only connectivity checks plus an optional bounded live AI test.

Credentials are never printed. Email delivery is tested only when an authorised
recipient is filled in the local configuration and --send-test is supplied.
"""
import json
import smtplib
import ssl
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import create_app
from services.ai_priority import discover_models, choose_model, put_setting, get_setting, complete_json

app = create_app({'SCHEDULER_ENABLED': False})
with app.app_context():
    models = discover_models()
    print('Agent Router model discovery:', f'{len(models)} models available' if models else get_setting('ai_health'))
    print('Selected text model:', choose_model() or 'unavailable')
    print('Selected image model candidate:', choose_model(True) or 'unavailable')
    try:
        with smtplib.SMTP(app.config['SMTP_HOST'], app.config['SMTP_PORT'], timeout=15) as smtp:
            smtp.ehlo()
            smtp.starttls(context=ssl.create_default_context())
            smtp.ehlo()
            smtp.login(app.config['SMTP_USERNAME'], app.config['SMTP_PASSWORD'])
        health = 'Gmail SMTP authentication succeeded. Delivery has not been tested.'
    except smtplib.SMTPAuthenticationError:
        health = 'Gmail SMTP authentication failed. Check the Google App Password.'
    except (smtplib.SMTPException, OSError):
        health = 'Gmail SMTP connection unavailable.'
    put_setting('email_health', health)
    print(health)
    if '--ai-test' in sys.argv and choose_model():
        try:
            result = complete_json('build_test', 'Return JSON with ok=true and message="Integration ready".', build_test=True)
            print('Live AI test:', 'passed' if result.get('ok') is True else 'unexpected structured response')
        except RuntimeError as exc:
            print('Live AI test:', str(exc))
    if '--send-test' in sys.argv:
        if not app.config['SMTP_TEST_RECIPIENT']:
            print('No authorised test recipient; no email sent.')
        else:
            from services.email_otp import send_email
            path = Path(app.root_path) / 'private' / 'build_usage.json'
            counts = json.loads(path.read_text()) if path.exists() else {'ai_calls': 0, 'email_tests': 0}
            if counts['email_tests'] < app.config['BUILD_EMAIL_TEST_LIMIT']:
                counts['email_tests'] += 1
                path.write_text(json.dumps(counts), encoding='utf-8')
                ok = send_email(app.config['SMTP_TEST_RECIPIENT'], 'Citizen Complaint Board setup test', 'The project email integration is ready. This is an authorised setup test; no action is needed.')
                print('Test email:', 'sent' if ok else 'delivery failed')
                if ok: put_setting('email_health', 'Gmail authentication and authorised test-email delivery succeeded.')
            else:
                print('Email test limit reached; no email sent.')
