"""Create a source-only ZIP for college handoff; exclude every local secret."""
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
destination = root / 'output'
destination.mkdir(exist_ok=True)
archive = destination / 'citizen-complaint-board-source.zip'
root_files = ['.env.example', '.gitignore', 'requirements.txt', 'pytest.ini', 'app.py', 'config.py', 'extensions.py', 'models.py', 'create_superadmin.py', 'seed_data.py', 'run.ps1', 'setup.ps1', 'README.md', 'PROJECT_PLAN.md', 'THIRD_PARTY_NOTICES.md', 'BUILD_STATUS.md']
folders = ['routes', 'services', 'templates', 'static', 'tests', 'scripts']
files = [root / name for name in root_files if (root / name).is_file()]
for folder in folders:
    files.extend(path for path in (root / folder).rglob('*') if path.is_file() and '__pycache__' not in path.parts and path.suffix not in ('.pyc', '.log'))
with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as output:
    for file in sorted(files):
        output.write(file, 'citizen-complaint-board/' + file.relative_to(root).as_posix())
with zipfile.ZipFile(archive) as output:
    names = output.namelist()
    assert not any('/private/' in name or '/instance/' in name or name.endswith('/.env') for name in names)
print(f'Source-only package created: {archive}. {len(files)} files, no local credentials or database.')
