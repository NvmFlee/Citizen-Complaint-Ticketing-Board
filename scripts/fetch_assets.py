"""Download free public libraries and fonts for reliable local app startup."""
import re
from pathlib import Path
import requests

root = Path(__file__).resolve().parents[1] / 'static' / 'vendor'
root.mkdir(parents=True, exist_ok=True)
urls = {
    'leaflet.js': 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.js',
    'leaflet.css': 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css',
    'chart.umd.js': 'https://cdn.jsdelivr.net/npm/chart.js@4.4.8/dist/chart.umd.js',
    'leaflet-heat.js': 'https://unpkg.com/leaflet.heat@0.2.0/dist/leaflet-heat.js',
    'leaflet-LICENSE.txt': 'https://unpkg.com/leaflet@1.9.4/LICENSE',
    'chart-LICENSE.txt': 'https://cdn.jsdelivr.net/npm/chart.js@4.4.8/LICENSE.md',
    'three.module.min.js': 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.min.js',
    'three-LICENSE.txt': 'https://cdn.jsdelivr.net/npm/three@0.170.0/LICENSE',
}
for name in ['marker-icon.png', 'marker-icon-2x.png', 'marker-shadow.png', 'layers.png', 'layers-2x.png']:
    urls['images/' + name] = 'https://unpkg.com/leaflet@1.9.4/dist/images/' + name
for filename, url in urls.items():
    target = root / filename
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists(): continue
    try:
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        target.write_bytes(response.content)
        print('Downloaded', filename)
    except requests.RequestException:
        print('Could not download', filename)
font_url = 'https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&family=Space+Grotesk:wght@400;500;600;700&display=swap'
try:
    response = requests.get(font_url, headers={'User-Agent': 'Mozilla/5.0'}, timeout=30)
    response.raise_for_status()
    css = response.text
    for index, url in enumerate(dict.fromkeys(re.findall(r'url\((https://[^)]+)\)', css))):
        name = 'font-' + str(index) + '.' + url.rsplit('.', 1)[-1]
        asset = requests.get(url, timeout=30)
        asset.raise_for_status()
        (root / name).write_bytes(asset.content)
        css = css.replace(url, '/static/vendor/' + name)
    (root / 'fonts.css').write_text(css, encoding='utf-8')
    print('Fonts saved locally.')
except requests.RequestException:
    if not (root / 'fonts.css').exists(): (root / 'fonts.css').write_text('/* System font fallbacks remain available. */')
    print('Font download unavailable; system fallbacks enabled.')
