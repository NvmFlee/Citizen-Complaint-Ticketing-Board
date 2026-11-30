import uuid
import warnings
from pathlib import Path
from PIL import Image, ImageOps, UnidentifiedImageError
from flask import current_app
from models import ComplaintPhoto
from extensions import db

MAX_IMAGE_BYTES = 5 * 1024 * 1024
Image.MAX_IMAGE_PIXELS = 24_000_000


def store_photos(files, complaint, kind='before'):
    files = [f for f in files if f and f.filename]
    if len(files) > 3:
        raise ValueError('Upload up to three photos, each no larger than 5 MB.')
    prepared = []
    # Validate the entire batch before creating files.
    for upload in files:
        from io import BytesIO
        data = upload.read(MAX_IMAGE_BYTES + 1)
        if len(data) > MAX_IMAGE_BYTES:
            raise ValueError('Each photo must be no larger than 5 MB.')
        try:
            with warnings.catch_warnings():
                warnings.simplefilter('error', Image.DecompressionBombWarning)
                with Image.open(BytesIO(data)) as img:
                    if img.format not in ('JPEG', 'PNG', 'WEBP'):
                        raise ValueError('Use a JPG, PNG, or WebP photo.')
                    img.load()
                    img = ImageOps.exif_transpose(img).convert('RGB')
                    img.thumbnail((1800, 1800))
                    prepared.append(img.copy())
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
            raise ValueError('One of the files is not a valid image.') from exc
    folder = Path(current_app.config['UPLOAD_FOLDER'])
    folder.mkdir(parents=True, exist_ok=True)
    created = []
    try:
        for img in prepared:
            filename = f'{uuid.uuid4().hex}.jpg'
            img.save(folder / filename, 'JPEG', quality=85)
            photo = ComplaintPhoto(complaint_id=complaint.id, filename=filename, kind=kind)
            db.session.add(photo)
            created.append(photo)
    except Exception:
        for photo in created:
            (folder / photo.filename).unlink(missing_ok=True)
        raise
    return created
