from extensions import db
from models import Region

AREAS = [
    ('ABES Campus', 28.6345, 77.4492),
    ('Crossings Republik', 28.6315, 77.4378),
    ('Indirapuram', 28.6415, 77.3695),
    ('Raj Nagar Extension', 28.7150, 77.4270),
    ('Sahibabad', 28.6760, 77.3610),
    ('NH-9 side', 28.6370, 77.4600),
]
CAMPUS_PARTS = ['Hostel', 'Library', 'Canteen', 'Parking', 'Academic blocks', 'Ground', 'Gate and road']


def seed_regions():
    state = Region.query.filter_by(name='Uttar Pradesh', level='state').first()
    if not state:
        state = Region(name='Uttar Pradesh', level='state')
        db.session.add(state)
        db.session.flush()
    district = Region.query.filter_by(name='Ghaziabad', parent_id=state.id, level='district').first()
    if not district:
        district = Region(name='Ghaziabad', parent_id=state.id, level='district')
        db.session.add(district)
        db.session.flush()
    for name, lat, lng in AREAS:
        area = Region.query.filter_by(name=name, parent_id=district.id, level='area').first()
        if not area:
            area = Region(name=name, parent_id=district.id, level='area', lat=lat, lng=lng)
            db.session.add(area)
            db.session.flush()
        if name == 'ABES Campus':
            for part in CAMPUS_PARTS:
                if not Region.query.filter_by(parent_id=area.id, name=part).first():
                    db.session.add(Region(name=part, parent_id=area.id, level='campus_part'))
    db.session.commit()
