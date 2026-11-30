# Free dependencies and assets

The app uses open-source libraries and free font assets; none requires a paid subscription for this local project.

- Flask, Werkzeug, Jinja, and related Pallets libraries: BSD licences, https://palletsprojects.com/
- Flask-SQLAlchemy and SQLAlchemy: BSD/MIT licences, https://www.sqlalchemy.org/
- Flask-Login: MIT licence, https://github.com/maxcountryman/flask-login
- Flask-WTF / WTForms: BSD licences, https://flask-wtf.readthedocs.io/
- Flask-Limiter / limits: MIT licences, https://flask-limiter.readthedocs.io/
- python-dotenv: BSD licence, https://github.com/theskumar/python-dotenv
- Requests: Apache 2.0 licence, https://requests.readthedocs.io/
- Pillow: HPND licence, https://python-pillow.org/
- Waitress: ZPL 2.1 licence, https://docs.pylonsproject.org/projects/waitress/
- pytest: MIT licence, https://pytest.org/
- Leaflet 1.9.4: BSD 2-Clause licence. Local licence file: `static/vendor/leaflet-LICENSE.txt`. https://leafletjs.com/
- Leaflet.heat 0.2.0: BSD 2-Clause licence. https://github.com/Leaflet/Leaflet.heat
- Chart.js 4.4.8: MIT licence. Local licence file: `static/vendor/chart-LICENSE.txt`. https://www.chartjs.org/
- Three.js 0.170.0: MIT licence. The free browser runtime is cached locally in `static/vendor/`; local licence file: `static/vendor/three-LICENSE.txt`. https://threejs.org/ and https://github.com/mrdoob/three.js/blob/r170/LICENSE
- Geist, Space Grotesk, and JetBrains Mono: SIL Open Font License 1.1; served initially by Google Fonts and downloaded locally for this project. https://fonts.google.com/
- Source Serif 4: SIL Open Font License 1.1, cached locally from Google Fonts for the inactive light-design study. It is not required by the restored dark layout. https://fonts.google.com/specimen/Source+Serif+4
- Open Peeps community illustrations by Pablo Stanley, remixed through DiceBear 9.x: CC0 1.0. Eight SVG illustrations remain locally cached from the inactive light-design study in `static/illustrations/people/`; creator and licence metadata is embedded in each asset. They are not required by the restored dark layout. https://www.openpeeps.com/ and https://www.dicebear.com/styles/open-peeps/
- Map tiles/data: OpenStreetMap contributors, ODbL attribution appears on each map. Public tile usage policy: https://operations.osmfoundation.org/policies/tiles/

The reference ZIP supplies design inspiration. Its analytics branding, customer claims, and testimonials were not adopted as claims about this civic project.

The earlier light-design study used the publicly viewable Cold Email Crowd Hero by floodesign as a visual reference: https://preview.21st.dev/@floodesign/components/cold-email-crowd-hero. That layout has been reverted. No React runtime, paid 21st service, or gated component source is needed by the application.

The supplied video and palette image guide the current motion direction and blue-violet styling. The new floating geometry, flowing ribbon, and glass hourglass are generated in the browser using Three.js; the reference video is not redistributed as a website asset. Local animation does not require a paid generative service or API calls.
