import secrets
from datetime import timedelta
from pathlib import Path
from app import create_app
from extensions import db
from models import User, Region, Complaint, StatusHistory, SupportVote, Notification, utcnow
from services.ai_priority import fallback_analysis
from services.workflow import CATEGORIES, recalculate

SAMPLES = [
    ('ABES Campus', 'Water Supply', 'No drinking water in the hostel since yesterday', 'The hostel drinking water dispenser has stopped working. About 60 students are affected and there is no water available on the ground floor.', 'submitted', 1),
    ('ABES Campus', 'Street Lighting', 'Broken lights on the path to the library', 'Three streetlights between the library entrance and the academic block are not working. The path gets very dark after evening classes.', 'in_progress', 3),
    ('ABES Campus', 'Sanitation', 'Overflowing bins near the canteen entrance', 'The bins near the canteen have been overflowing for two days. Please arrange collection and clean the surrounding area.', 'resolved', 2),
    ('ABES Campus', 'Roads', 'Damaged paving at the parking entrance', 'A section of paving at the parking entrance is uneven and causes bicycles to wobble. The damaged section is next to the main signboard.', 'closed', 6),
    ('ABES Campus', 'Public Safety', 'Loose exposed wire near the academic block', 'A live wire is exposed next to the academic block stairway. Students pass through here throughout the day. Immediate safety attention is needed.', 'submitted', 0),
    ('Crossings Republik', 'Roads', 'Deep pothole near the main roundabout', 'A deep pothole has formed near the main roundabout. Vehicles swerve into the opposite lane to avoid it. The surface needs repair.', 'in_progress', 4),
    ('Crossings Republik', 'Sanitation', 'Blocked drain outside the shopping arcade', 'The open drain outside the shopping arcade is blocked with rubbish. Sewage water is collecting on the footpath used by children.', 'submitted', 4),
    ('Indirapuram', 'Water Supply', 'Low water pressure in the evening', 'Residents near the central park are experiencing very low water pressure every evening. The supply line needs checking.', 'closed', 5),
    ('Raj Nagar Extension', 'Street Lighting', 'Streetlights restored near the bus stop', 'The streetlights at the bus stop were not working for a week. This sample report shows a completed repair confirmed by the citizen.', 'closed', 9),
    ('Sahibabad', 'Electricity', 'Intermittent power supply on the market lane', 'Shops on the market lane have intermittent power supply. The connection appears to fail during peak hours. Please inspect it.', 'in_progress', 3),
    ('NH-9 side', 'Roads', 'Missing road markings at a busy crossing', 'Road markings at the crossing have faded. Traffic is confusing for vehicles turning towards the service lane, especially after dark.', 'submitted', 2),
    ('ABES Campus', 'Other', 'Water dispenser at the library repaired', 'The library water dispenser was leaking into the corridor. This sample records its repair and citizen confirmation.', 'closed', 4),
]


def seed_samples(app):
    with app.app_context():
        if Complaint.query.filter_by(is_sample=True).first():
            print('Sample data already exists. No records were added.')
            return
        campus = Region.query.filter_by(name='ABES Campus', level='area').one()
        citizens = []
        credentials = []
        for name, email in [('Aarav Sharma', 'aarav.sample@example.invalid'), ('Ishita Verma', 'ishita.sample@example.invalid'), ('Kabir Singh', 'kabir.sample@example.invalid')]:
            password = secrets.token_urlsafe(12) + '9a'
            user = User(name=name, email=email, role='citizen', area_id=campus.id, email_verified=True, status='active', is_sample=True)
            user.set_password(password)
            db.session.add(user)
            citizens.append(user)
            credentials.append((name, email, password))
        db.session.flush()
        for index, (area_name, category, title, description, status, age) in enumerate(SAMPLES):
            area = Region.query.filter_by(name=area_name, level='area').one()
            created = utcnow() - timedelta(days=age, hours=2)
            citizen = citizens[index % len(citizens)]
            item = Complaint(citizen_id=citizen.id, area_id=area.id, category=category, title=title, description=description, status=status, is_sample=True, created_at=created, due_at=created + timedelta(days=CATEGORIES[category]), latitude=area.lat + (index % 3) * .0006, longitude=area.lng + (index % 2) * .0005)
            result = fallback_analysis(title, description, category)
            item.urgency, item.importance = result['urgency'], result['importance']
            item.emergency, item.people_affected = result['emergency'], result['people_affected']
            item.priority_reason, item.summary = result['reason'], result['english_summary']
            db.session.add(item)
            db.session.flush()
            item.ticket = f'CCB-{created.year}-{item.id:05d}'
            db.session.add(StatusHistory(complaint_id=item.id, new_status='submitted', actor_id=citizen.id, note='SAMPLE: This is invented demonstration data, not a real incident.', created_at=created))
            if status in ('in_progress', 'resolved', 'closed'):
                db.session.add(StatusHistory(complaint_id=item.id, old_status='submitted', new_status='in_progress', note='SAMPLE: The area team has inspected the issue and started work.', created_at=created + timedelta(hours=4)))
            if status in ('resolved', 'closed'):
                item.resolved_at = created + timedelta(days=1)
                db.session.add(StatusHistory(complaint_id=item.id, old_status='in_progress', new_status='resolved', note='SAMPLE: The repair is complete. Please review and confirm.', created_at=item.resolved_at))
            if status == 'closed':
                item.closed_at = created + timedelta(days=1, hours=5)
                db.session.add(StatusHistory(complaint_id=item.id, old_status='resolved', new_status='closed', actor_id=citizen.id, note='SAMPLE: I checked the issue and confirmed the repair.', created_at=item.closed_at))
            if index in (0, 1, 4):
                for other in citizens:
                    if other.id != citizen.id: db.session.add(SupportVote(complaint_id=item.id, citizen_id=other.id))
            db.session.flush()
            recalculate(item)
            if status == 'resolved':
                db.session.add(Notification(user_id=citizen.id, complaint_id=item.id, message=f'SAMPLE: {item.ticket} is ready for your confirmation.', emailed=True))
        db.session.commit()
        path = Path(app.root_path) / 'private' / 'initial-logins.md'
        with path.open('a', encoding='utf-8') as handle:
            handle.write('\n## Labelled sample citizen accounts\n\nThese are seeded demonstration accounts. Their inboxes are fake and receive no mail.\n\n')
            for name, email, password in credentials:
                handle.write(f'{name}\nEmail: {email}\nPassword: {password}\n\n')
        print(f'{len(SAMPLES)} labelled sample complaints created. Demo credentials saved privately.')


if __name__ == '__main__':
    seed_samples(create_app())
