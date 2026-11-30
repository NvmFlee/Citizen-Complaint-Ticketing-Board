import re
from difflib import SequenceMatcher
from sqlalchemy.exc import IntegrityError
from extensions import db
from models import Complaint, SupportVote, StatusHistory, utcnow
from services.workflow import audit, notify, affected_users, recalculate, related_reports, remember_own_assessment, mark_support_origin, invalidate_briefs


def normalise(text):
    return re.sub(r'\W+', ' ', text.lower()).strip()


def suggestions(item):
    pool = Complaint.query.filter(Complaint.area_id == item.area_id, Complaint.category == item.category, Complaint.id != item.id, Complaint.merged_into_id.is_(None), Complaint.status.in_(['submitted', 'in_progress', 'reopened'])).order_by(Complaint.created_at.desc()).limit(150).all()
    source = normalise(item.title + ' ' + item.description)
    matches = []
    for other in pool:
        score = SequenceMatcher(None, source, normalise(other.title + ' ' + other.description)).ratio()
        if score >= .43:
            matches.append((round(score * 100), other))
    return sorted(matches, key=lambda result: result[0], reverse=True)[:5]


def merge(source, target, actor, reason):
    if source.id == target.id or source.area_id != target.area_id:
        raise ValueError('Merge only different complaints within the same area.')
    if source.merged_into_id or target.merged_into_id or source.status not in ('submitted', 'in_progress', 'reopened') or target.status not in ('submitted', 'in_progress', 'reopened'):
        raise ValueError('Only open, primary complaints can be merged.')
    remember_own_assessment(target)
    source_reports = related_reports(source)
    for report in source_reports:
        remember_own_assessment(report)
    participants = affected_users(source)
    reporters = {report.citizen_id for report in source_reports}
    existing = {v.citizen_id for v in target.votes} | {target.citizen_id}
    for uid in participants - existing:
        db.session.add(SupportVote(complaint_id=target.id, citizen_id=uid))
        mark_support_origin(target.id, uid, implicit=uid in reporters)
    previous = source.status
    source.status = 'merged'
    source.merged_into = target
    # Flatten an earlier merge so every original report remains traceable.
    for child in [report for report in source.merged_reports if report.status != 'deleted']:
        child.merged_into = target
    target.people_affected = max(target.people_affected, source.people_affected, len(participants | affected_users(target)))
    target.emergency = target.emergency or source.emergency
    target.urgency = max(source.urgency, target.urgency)
    target.importance = max(source.importance, target.importance)
    target.due_at = min(source.due_at, target.due_at)
    db.session.add(StatusHistory(complaint_id=source.id, old_status=previous, new_status='merged', actor_id=actor.id, note=f'Merged into {target.ticket}. {reason}'))
    audit(actor, 'Complaints merged', source.ticket, f'Linked to {target.ticket}. {reason}')
    db.session.flush()
    db.session.expire(target, ['votes', 'merged_reports'])
    notify(target, f'{source.ticket} has been linked to {target.ticket}. All reporters can follow the shared outcome. {reason}')
    recalculate(target)
    invalidate_briefs(target.area_id)
    db.session.commit()
