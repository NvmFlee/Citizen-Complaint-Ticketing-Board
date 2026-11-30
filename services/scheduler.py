import threading
import time
from extensions import db


def start_scheduler(app):
    if not app.config['SCHEDULER_ENABLED'] or app.config['TESTING']:
        return

    def worker():
        last_refresh = 0
        while True:
            with app.app_context():
                try:
                    if time.monotonic() - last_refresh >= 3600:
                        from services.workflow import maintenance
                        maintenance()
                        last_refresh = time.monotonic()
                    if app.config['EMAIL_ENABLED']:
                        from models import Notification
                        from services.email_otp import send_email
                        pending = Notification.query.filter_by(emailed=False).filter(Notification.email_attempts < 3).order_by(Notification.id).limit(5).all()
                        for row in pending:
                            # Clearly fake demo accounts never receive real mail.
                            if row.user.is_sample or (row.complaint and row.complaint.is_sample):
                                row.emailed = True
                                continue
                            row.email_attempts += 1
                            if send_email(row.user.email, 'Citizen Complaint Board update', row.message + '\n\nOpen your portal to view the timeline.\n' + app.config['PUBLIC_BASE_URL'] + '/notifications'):
                                row.emailed = True
                        db.session.commit()
                except Exception:
                    db.session.rollback()
                    app.logger.warning('Background refresh failed; it will retry on the next cycle.')
                finally:
                    db.session.remove()
            time.sleep(60)
    threading.Thread(target=worker, name='complaint-board-maintenance', daemon=True).start()
