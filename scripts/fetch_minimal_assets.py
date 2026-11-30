"""Cache free CC0 community illustrations and the serif display font locally."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import sys
import requests

root = Path(__file__).resolve().parents[1] / 'static'
people = root / 'illustrations' / 'people'
people.mkdir(parents=True, exist_ok=True)
seeds = ['Aarav', 'Ishita', 'Kabir', 'Meera', 'Dev', 'Riya', 'Arjun', 'Sana']
heads = ['short2', 'long', 'turban', 'grayShort', 'mediumStraight', 'bun', 'short4', 'hijab']
faces = ['calm', 'smile', 'smileBig', 'smile', 'cheeky', 'calm', 'smile', 'smileBig']


def fetch_person(item):
    index, seed = item
    path = people / f'{index+1:02d}.svg'
    if path.exists() and '--refresh' not in sys.argv: return path.name
    response = requests.get('https://api.dicebear.com/9.x/open-peeps/svg', params={'seed': seed, 'head': heads[index], 'face': faces[index], 'scale': 90, 'backgroundColor': 'transparent', 'skinColor': 'ffffff', 'clothingColor': 'ffffff'}, timeout=25)
    response.raise_for_status()
    if '<svg' not in response.text or '<script' in response.text:
        raise ValueError('Expected an SVG illustration.')
    path.write_bytes(response.content)
    return path.name


with ThreadPoolExecutor(max_workers=4) as pool:
    for name in pool.map(fetch_person, enumerate(seeds)):
        print('Cached CC0 illustration', name)

vendor = root / 'vendor'
response = requests.get('https://fonts.googleapis.com/css2?family=Source+Serif+4:ital,wght@0,400;0,500;1,400&display=swap', headers={'User-Agent': 'Mozilla/5.0'}, timeout=25)
response.raise_for_status()
css = response.text
for index, url in enumerate(dict.fromkeys(re.findall(r'url\((https://[^)]+)\)', css))):
    filename = f'serif-{index}.' + url.rsplit('.', 1)[-1]
    data = requests.get(url, timeout=25)
    data.raise_for_status()
    (vendor / filename).write_bytes(data.content)
    css = css.replace(url, '/static/vendor/' + filename)
(vendor / 'serif.css').write_text(css, encoding='utf-8')
print('Cached Source Serif 4 locally.')
