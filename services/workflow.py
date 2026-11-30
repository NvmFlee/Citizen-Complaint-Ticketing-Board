from datetime import timedelta
import json
from sqlalchemy import or_
from extensions import db
from models import Complaint, Notification, StatusHistory, ActivityLog, Escalation, User, SupportVote, Setting, AILog, utcnow

CATEGORIES = {'Public Safety': 1, 'Electricity': 2, 'Water Supply': 3, 'Sanitation': 3, 'Street Lighting': 5, 'Roads': 7, 'Other': 7}
STATUSES = {'submitted': 'Submitted', 'in_progress': 'In progress', 'resolved': 'Awaiting confirmation', 'closed': 'Closed', 'reopened': 'Reopened', 'merged': 'Merged'}


def audit(actor, action, target, detail=''):
    db.session.add(ActivityLog(actor_id=actor.id if actor else None, action=action, target=str(target), detail=detail))


def related_reports(item):
    if item.status == 'deleted':
        return []
    return [item] + [report for report in item.merged_reports if report.status != 'deleted']


def affected_users(item):
    if item.status == 'deleted':
        return set()
    user_ids = {c.citizen_id for c in related_reports(item)}
    user_ids.update(v.citizen_id for v in item.votes)
    return user_ids


def notify(item, message):
    for uid in affected_users(item):
        db.session.add(Notification(user_id=uid, complaint_id=item.id, message=message[:500]))


def notify_admins(item, message=None, *, area_id=None, link=True, email=True):
    area_id = item.area_id if area_id is None else area_id
    admins = User.query.filter_by(role='admin', area_id=area_id, status='active', email_verified=True).all()
    if not admins:
        admins = User.query.filter_by(role='superadmin', status='active').all()
    for admin in admins:
        db.session.add(Notification(user_id=admin.id, complaint_id=item.id if link and item.status != 'deleted' else None, message=(message or f'{item.ticket}: New {item.category.lower()} complaint in {item.area.name}.')[:500], emailed=not email))


def _valid_assessment(value):
    if not isinstance(value, dict):
        return False
    for field in ('urgency', 'importance'):
        number = value.get(field)
        if isinstance(number, bool) or not isinstance(number, (int, float)) or not 0 <= number <= 100:
            return False
    affected = value.get('people_affected')
    return isinstance(value.get('emergency'), bool) and isinstance(affected, (int, float)) and not isinstance(affected, bool) and 1 <= affected <= 10000


def own_assessment(item):
    """Keep a primary report's assessment separate from merged contributions."""
    record = db.session.get(Setting, f'assessment:{item.id}')
    if record:
        try:
            value = json.loads(record.value)
            if _valid_assessment(value):
                return value
        except ValueError:
            pass
    # Older primary records may contain aggregated values. Their AI logs retain
    # their own assessment; seeded records can be recovered using local rules.
    if any(report.status != 'deleted' for report in item.merged_reports):
        logs = AILog.query.filter_by(complaint_id=item.id, success=True).filter(AILog.purpose.in_(['priority', 'fallback'])).order_by(AILog.id.desc()).all()
        for entry in logs:
            try:
                value = json.loads(entry.response_json)
                if _valid_assessment(value):
                    return value
            except ValueError:
                continue
        from services.ai_priority import fallback_analysis
        return fallback_analysis(item.title, item.description, item.category)
    return {'urgency': item.urgency, 'importance': item.importance, 'emergency': bool(item.emergency), 'people_affected': max(1, item.people_affected)}


def remember_own_assessment(item, values=None):
    data = values if values is not None else own_assessment(item)
    value = {key: data[key] for key in ('urgency', 'importance', 'emergency', 'people_affected')}
    key = f'assessment:{item.id}'
    record = db.session.get(Setting, key)
    if record is None:
        db.session.add(Setting(key=key, value=json.dumps(value)))
    else:
        record.value = json.dumps(value)
    return value


def invalidate_briefs(*area_ids):
    scopes = {'all'} | {str(area_id) for area_id in area_ids if area_id is not None}
    for scope in scopes:
        Setting.query.filter(Setting.key.like(f'brief:{scope}:%')).delete(synchronize_session=False)


def mark_support_origin(complaint_id, citizen_id, *, implicit=False):
    """Metadata distinguishes merge-created support from an explicit Me too."""
    key = f'support-origin:{complaint_id}:{citizen_id}'
    record = db.session.get(Setting, key)
    if record is None:
        db.session.add(Setting(key=key, value='implicit' if implicit else 'explicit'))
    elif not implicit:
        record.value = 'explicit'


def remove_implicit_support(primary, citizen_id):
    key = f'support-origin:{primary.id}:{citizen_id}'
    origin = db.session.get(Setting, key)
    if not origin or origin.value != 'implicit':
        # Legacy votes without origin information are retained conservatively.
        return
    another_report = Complaint.query.filter(Complaint.merged_into_id == primary.id, Complaint.citizen_id == citizen_id, Complaint.status != 'deleted').first()
    if another_report or primary.citizen_id == citizen_id:
        return
    SupportVote.query.filter_by(complaint_id=primary.id, citizen_id=citizen_id).delete(synchronize_session=False)
    db.session.delete(origin)
    db.session.expire(primary, ['votes', 'merged_reports'])


def set_status(item, new_status, actor, note):
    old = item.status
    item.status = new_status
    if new_status == 'resolved':
        item.resolved_at = utcnow()
    elif new_status == 'reopened':
        item.reopen_count += 1
        item.resolved_at = None
        item.closed_at = None
    elif new_status == 'closed':
        item.closed_at = utcnow()
    db.session.add(StatusHistory(complaint_id=item.id, old_status=old, new_status=new_status, actor_id=actor.id if actor else None, note=note))
    audit(actor, 'Complaint status changed', item.ticket, f'{STATUSES.get(old, old)} → {STATUSES.get(new_status, new_status)}: {note}')
    notify(item, f'{item.ticket}: {STATUSES.get(new_status, new_status)}. {note}')


def can_confirm(item, user):
    # The primary complainant confirms the shared ticket after an explicit merge.
    return item.citizen_id == user.id and item.status == 'resolved'


def recalculate(item):
    if item.merged_into_id or item.status == 'deleted':
        return
    base = remember_own_assessment(item)
    reports = related_reports(item)
    children = reports[1:]
    item.urgency = max([base['urgency']] + [report.urgency for report in children])
    item.importance = max([base['importance']] + [report.importance for report in children])
    item.emergency = base['emergency'] or any(report.emergency for report in children)
    item.people_affected = max([int(base['people_affected']), len(affected_users(item)), 1] + [report.people_affected for report in children])
    days = CATEGORIES.get(item.category, 7)
    age = min(100, max(0, (utcnow() - item.created_at).total_seconds() / (days * 86400) * 100))
    count = len(affected_users(item))
    support = min(100, max(item.people_affected, count) * 10)
    score = .35 * item.urgency + .25 * item.importance + .20 * age + .15 * support + .05 * (100 if item.reopen_count else 0)
    if item.override_score is not None:
        score = item.override_score
    if item.emergency:
        score = max(90, score)
    item.priority_score = round(min(100, max(0, score)), 1)
    item.priority_label = 'Critical' if score >= 80 else 'High' if score >= 60 else 'Medium' if score >= 40 else 'Low'


def delete_report(item, actor):
    """Remove a report from the board while preserving its audit history."""
    if item.status == 'deleted':
        raise ValueError('This complaint has already been deleted.')
    primary = item.merged_into if item.merged_into and item.merged_into.status != 'deleted' else None
    children = [report for report in item.merged_reports if report.status != 'deleted']
    if primary:
        remember_own_assessment(primary)
    for child in children:
        remember_own_assessment(child)
    previous = item.status
    item.status = 'deleted'
    db.session.add(StatusHistory(complaint_id=item.id, old_status=previous, new_status='deleted', actor_id=actor.id, note='The reporting citizen removed this complaint from the board. Its audit history is retained.'))
    audit(actor, 'Complaint deleted', item.ticket, json.dumps({'previous_status': previous, 'area_id': item.area_id, 'merged_into': primary.ticket if primary else None, 'continued_tickets': [child.ticket for child in children]}, sort_keys=True))
    # Old updates no longer link to an unavailable ticket or remain queued mail.
    Notification.query.filter_by(complaint_id=item.id).update({'complaint_id': None, 'emailed': True, 'email_attempts': 3}, synchronize_session=False)
    if primary:
        db.session.flush()
        remove_implicit_support(primary, item.citizen_id)
        db.session.expire(primary, ['merged_reports', 'votes'])
        recalculate(primary)
        notify_admins(primary, f'{item.ticket}: A linked reporter removed their original report. {primary.ticket} remains active.', email=False)
    for child in children:
        child.merged_into = None
        set_status(child, 'reopened', actor, f'The primary report {item.ticket} was removed by its owner. Your original report remains available for review and resolution.')
        db.session.flush()
        recalculate(child)
        notify_admins(child, f'{child.ticket}: This original report has reopened after its primary ticket was removed.', email=False)
    notify_admins(item, f'{item.ticket}: The citizen removed this complaint from the board. Audit history is retained.', link=False, email=False)
    invalidate_briefs(item.area_id, primary.area_id if primary else None)
    db.session.flush()
    return children


def maintenance():
    active = Complaint.query.filter(Complaint.status.in_(['submitted', 'in_progress', 'reopened']), Complaint.merged_into_id.is_(None)).all()
    superadmin = User.query.filter_by(role='superadmin', status='active').first()
    for item in active:
        recalculate(item)
        if item.due_at < utcnow() and not item.escalations:
            admin = User.query.filter_by(role='admin', area_id=item.area_id, status='active').first()
            db.session.add(Escalation(complaint_id=item.id, from_admin_id=admin.id if admin else None, to_admin_id=superadmin.id if superadmin else None, reason='The category resolution deadline has passed.'))
            audit(None, 'Complaint escalated automatically', item.ticket, 'Category resolution deadline passed.')
            notify(item, f'{item.ticket}: Your complaint is overdue and has been escalated to the Super Admin.')
            if superadmin:
                db.session.add(Notification(user_id=superadmin.id, complaint_id=item.id, message=f'{item.ticket}: Overdue complaint escalated from {item.area.name}.'))
    db.session.commit()
