from datetime import datetime, timezone
from flask_login import UserMixin
from sqlalchemy import event
from werkzeug.security import generate_password_hash, check_password_hash
from extensions import db


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Region(db.Model):
    __tablename__ = 'regions'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    parent_id = db.Column(db.Integer, db.ForeignKey('regions.id'))
    level = db.Column(db.String(20), nullable=False)
    active = db.Column(db.Boolean, default=True, nullable=False)
    lat = db.Column(db.Float)
    lng = db.Column(db.Float)
    parent = db.relationship('Region', remote_side=[id], backref='children')
    __table_args__ = (db.UniqueConstraint('parent_id', 'name', 'level'),)


class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(254), unique=True, nullable=False)
    phone = db.Column(db.String(20), default='')
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default='citizen')
    area_id = db.Column(db.Integer, db.ForeignKey('regions.id'))
    status = db.Column(db.String(20), nullable=False, default='active')
    email_verified = db.Column(db.Boolean, nullable=False, default=False)
    is_sample = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    area = db.relationship('Region')

    @property
    def is_active(self):
        return self.status == 'active' and self.email_verified

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class OTPCode(db.Model):
    __tablename__ = 'otp_codes'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    purpose = db.Column(db.String(30), nullable=False)
    code_hash = db.Column(db.String(255), nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
    wrong_tries = db.Column(db.Integer, default=0, nullable=False)
    consumed = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)


class Complaint(db.Model):
    __tablename__ = 'complaints'
    id = db.Column(db.Integer, primary_key=True)
    ticket = db.Column(db.String(30), unique=True)
    citizen_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    area_id = db.Column(db.Integer, db.ForeignKey('regions.id'), nullable=False)
    campus_part_id = db.Column(db.Integer, db.ForeignKey('regions.id'))
    category = db.Column(db.String(40), nullable=False)
    title = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, nullable=False)
    language = db.Column(db.String(30), default='English')
    summary = db.Column(db.Text, default='')
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    status = db.Column(db.String(25), nullable=False, default='submitted')
    urgency = db.Column(db.Float, default=30, nullable=False)
    importance = db.Column(db.Float, default=30, nullable=False)
    priority_score = db.Column(db.Float, default=0, nullable=False)
    priority_label = db.Column(db.String(15), default='Low', nullable=False)
    priority_reason = db.Column(db.Text, default='Awaiting analysis')
    ai_source = db.Column(db.String(30), default='fallback')
    emergency = db.Column(db.Boolean, default=False, nullable=False)
    people_affected = db.Column(db.Integer, default=1, nullable=False)
    override_score = db.Column(db.Float)
    override_reason = db.Column(db.Text)
    merged_into_id = db.Column(db.Integer, db.ForeignKey('complaints.id'))
    reopen_count = db.Column(db.Integer, default=0, nullable=False)
    is_sample = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    resolved_at = db.Column(db.DateTime)
    closed_at = db.Column(db.DateTime)
    due_at = db.Column(db.DateTime, nullable=False)
    citizen = db.relationship('User', foreign_keys=[citizen_id])
    area = db.relationship('Region', foreign_keys=[area_id])
    campus_part = db.relationship('Region', foreign_keys=[campus_part_id])
    merged_into = db.relationship('Complaint', remote_side=[id], backref='merged_reports')
    photos = db.relationship('ComplaintPhoto', backref='complaint', lazy=True)
    history = db.relationship('StatusHistory', backref='complaint', order_by='StatusHistory.created_at')
    votes = db.relationship('SupportVote', backref='complaint')


class ComplaintPhoto(db.Model):
    __tablename__ = 'complaint_photos'
    id = db.Column(db.Integer, primary_key=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey('complaints.id'), nullable=False)
    filename = db.Column(db.String(100), unique=True, nullable=False)
    kind = db.Column(db.String(15), nullable=False, default='before')
    check_status = db.Column(db.String(30), default='not_checked')
    check_reason = db.Column(db.Text, default='')
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)


class StatusHistory(db.Model):
    __tablename__ = 'status_history'
    id = db.Column(db.Integer, primary_key=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey('complaints.id'), nullable=False)
    old_status = db.Column(db.String(25))
    new_status = db.Column(db.String(25), nullable=False)
    actor_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    note = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    actor = db.relationship('User')


class SupportVote(db.Model):
    __tablename__ = 'support_votes'
    id = db.Column(db.Integer, primary_key=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey('complaints.id'), nullable=False)
    citizen_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    __table_args__ = (db.UniqueConstraint('complaint_id', 'citizen_id'),)


class Notification(db.Model):
    __tablename__ = 'notifications'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    complaint_id = db.Column(db.Integer, db.ForeignKey('complaints.id'))
    message = db.Column(db.String(500), nullable=False)
    read = db.Column(db.Boolean, default=False, nullable=False)
    emailed = db.Column(db.Boolean, default=False, nullable=False)
    email_attempts = db.Column(db.Integer, default=0, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    user = db.relationship('User')
    complaint = db.relationship('Complaint')


class Escalation(db.Model):
    __tablename__ = 'escalations'
    id = db.Column(db.Integer, primary_key=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey('complaints.id'), nullable=False)
    from_admin_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    to_admin_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    reason = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    complaint = db.relationship('Complaint', backref='escalations')
    __table_args__ = (db.UniqueConstraint('complaint_id'),)


class AILog(db.Model):
    __tablename__ = 'ai_logs'
    id = db.Column(db.Integer, primary_key=True)
    complaint_id = db.Column(db.Integer, db.ForeignKey('complaints.id'))
    purpose = db.Column(db.String(30), nullable=False)
    model = db.Column(db.String(100), nullable=False)
    request_json = db.Column(db.Text, nullable=False)
    response_json = db.Column(db.Text, nullable=False)
    success = db.Column(db.Boolean, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)


class ActivityLog(db.Model):
    __tablename__ = 'activity_log'
    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    action = db.Column(db.String(100), nullable=False)
    target = db.Column(db.String(150), nullable=False)
    detail = db.Column(db.Text, default='')
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    actor = db.relationship('User')


# Settings also hold cached daily briefs and service-health results.
class Setting(db.Model):
    __tablename__ = 'settings'
    key = db.Column(db.String(120), primary_key=True)
    value = db.Column(db.Text, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)


@event.listens_for(ActivityLog, 'before_update')
@event.listens_for(ActivityLog, 'before_delete')
def protect_log(mapper, connection, target):
    raise ValueError('Activity records cannot be edited or deleted.')
