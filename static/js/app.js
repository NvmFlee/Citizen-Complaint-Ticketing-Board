/* Small, progressive enhancements: the forms also work without JavaScript. */
document.addEventListener('DOMContentLoaded', () => {
  const sidebar = document.querySelector('#sidebar');
  const menu = document.querySelector('#menu-toggle');
  const scrim = document.querySelector('#sidebar-scrim');
  const closeMenu = () => { sidebar?.classList.remove('open'); scrim?.classList.remove('open'); menu?.setAttribute('aria-expanded', 'false'); };
  menu?.addEventListener('click', () => { const opened = sidebar.classList.toggle('open'); scrim.classList.toggle('open', opened); menu.setAttribute('aria-expanded', String(opened)); });
  scrim?.addEventListener('click', closeMenu);
  document.addEventListener('keydown', e => { if (e.key === 'Escape') closeMenu(); });
  document.querySelectorAll('.flash-close').forEach(btn => btn.addEventListener('click', () => btn.closest('.flash').remove()));
  document.querySelectorAll('.password-toggle').forEach(btn => btn.addEventListener('click', () => { const input = btn.parentElement.querySelector('input'); input.type = input.type === 'password' ? 'text' : 'password'; btn.setAttribute('aria-label', input.type === 'password' ? 'Show password' : 'Hide password'); }));
  document.querySelector('#print-report')?.addEventListener('click', () => window.print());

  const description = document.querySelector('#description');
  const updateCount = () => { const counter = document.querySelector('#char-count'); if (counter) counter.textContent = `${description.value.length.toLocaleString()} / 4,000`; };
  description?.addEventListener('input', updateCount);
  if (description) updateCount();
  const voiceButton = document.querySelector('#voice-button');
  const voiceStatus = document.querySelector('#voice-status');
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (voiceButton && !Recognition) { voiceButton.disabled = true; voiceButton.title = 'Speech recognition is unavailable in this browser. You can type your report.'; }
  if (voiceButton && Recognition) {
    const recognition = new Recognition(); recognition.lang = 'en-IN'; recognition.interimResults = false; recognition.continuous = false;
    let active = false;
    voiceButton.addEventListener('click', () => { if (active) recognition.stop(); else { try { recognition.start(); } catch { voiceStatus.textContent = 'Voice input could not start. You can type instead.'; } } });
    recognition.onstart = () => { active = true; voiceButton.classList.add('listening'); voiceStatus.textContent = 'Listening in English… Click Voice input to stop.'; };
    recognition.onend = () => { active = false; voiceButton.classList.remove('listening'); if (voiceStatus.textContent.startsWith('Listening')) voiceStatus.textContent = 'Voice input stopped. Review the text before submitting.'; };
    recognition.onresult = event => { const transcript = Array.from(event.results).map(result => result[0].transcript).join(' '); description.value = (description.value + ' ' + transcript).trim().slice(0, 4000); updateCount(); voiceStatus.textContent = 'Text added. Review it before submitting.'; };
    recognition.onerror = () => { voiceStatus.textContent = 'Microphone permission or speech service unavailable. You can type instead.'; active = false; voiceButton.classList.remove('listening'); };
  }
  const photos = document.querySelector('#photos');
  let previewUrls = [];
  photos?.addEventListener('change', () => {
    previewUrls.forEach(URL.revokeObjectURL); previewUrls = [];
    const previews = document.querySelector('#upload-previews'); previews.replaceChildren();
    const files = Array.from(photos.files);
    if (files.length > 3 || files.some(file => file.size > 5 * 1024 * 1024 || !['image/jpeg', 'image/png', 'image/webp'].includes(file.type))) {
      photos.setCustomValidity('Choose up to three JPG, PNG, or WebP photos under 5 MB each.'); photos.reportValidity(); return;
    }
    photos.setCustomValidity('');
    files.forEach(file => { const img = document.createElement('img'); const url = URL.createObjectURL(file); previewUrls.push(url); img.src = url; img.alt = `Preview of ${file.name}`; previews.append(img); });
  });

  document.querySelectorAll('[data-map]').forEach(element => initialiseMap(element));
  document.querySelectorAll('canvas[data-chart]').forEach(element => initialiseChart(element));
  document.querySelectorAll('details').forEach(section => section.addEventListener('toggle', () => {
    if (!section.open) return;
    section.querySelectorAll('[data-map]').forEach(element => setTimeout(() => element.ccbMap?.invalidateSize(), 30));
    section.querySelectorAll('canvas[data-chart]').forEach(element => window.Chart?.getChart(element)?.resize());
  }));
  // Prevent accidental duplicate form submissions, while preserving clicked decisions.
  document.querySelectorAll('form[method="post"]').forEach(form => form.addEventListener('submit', event => {
    if (form.dataset.submitting === 'true') { event.preventDefault(); return; }
    if (!form.checkValidity()) return;
    form.dataset.submitting = 'true';
    setTimeout(() => { form.querySelectorAll('button[type="submit"]').forEach(button => { button.disabled = true; }); }, 0);
  }));
});

function initialiseMap(element) {
  if (!window.L) { element.classList.add('map-fallback'); element.textContent = 'The map is unavailable. You can still report using the selected area.'; return; }
  const picking = element.dataset.map === 'pick';
  const heat = element.dataset.map === 'heatmap';
  const map = L.map(element, { scrollWheelZoom: false }).setView([Number(element.dataset.lat) || 28.647, Number(element.dataset.lng) || 77.431], heat ? 12 : 15);
  element.ccbMap = map;
  const tiles = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' }).addTo(map);
  const hint = document.querySelector('#map-hint');
  tiles.on('tileerror', () => { if (hint) hint.textContent = 'Some map tiles could not load. Area selection still works without a pin.'; });
  let marker;
  if (element.dataset.lat && element.dataset.lng) marker = L.marker([Number(element.dataset.lat), Number(element.dataset.lng)]).addTo(map);
  if (picking) {
    const area = document.querySelector('#area-select');
    const campusField = document.querySelector('#campus-field');
    const campus = document.querySelector('#campus-select');
    const changeArea = (resetPin) => {
      const option = area.selectedOptions[0];
      campusField.hidden = option?.dataset.campus !== 'true';
      if (campusField.hidden) campus.value = '';
      Array.from(campus.options).forEach(opt => { if (opt.value) opt.hidden = opt.dataset.parent !== area.value; });
      if (!resetPin && marker) map.setView(marker.getLatLng(), 16);
      else if (option?.dataset.lat) map.setView([Number(option.dataset.lat), Number(option.dataset.lng)], 15);
      if (resetPin) { if (marker) map.removeLayer(marker); marker = null; document.querySelector('#latitude').value = ''; document.querySelector('#longitude').value = ''; }
    };
    area.addEventListener('change', () => changeArea(true)); changeArea(false);
    const placePin = latlng => {
      if (latlng.lat < 28.2 || latlng.lat > 29 || latlng.lng < 76.9 || latlng.lng > 78) { hint.textContent = 'Place the pin within the Ghaziabad region.'; return; }
      if (marker) marker.setLatLng(latlng); else marker = L.marker(latlng).addTo(map);
      document.querySelector('#latitude').value = latlng.lat.toFixed(6); document.querySelector('#longitude').value = latlng.lng.toFixed(6);
      hint.textContent = `Pin placed: ${latlng.lat.toFixed(5)}, ${latlng.lng.toFixed(5)}. Click again to move it.`;
    };
    map.on('click', event => placePin(event.latlng));
    document.querySelector('#locate-button')?.addEventListener('click', () => {
      if (!navigator.geolocation) { hint.textContent = 'Location is unavailable. Click the map instead.'; return; }
      hint.textContent = 'Finding your location…';
      navigator.geolocation.getCurrentPosition(position => { const point = { lat: position.coords.latitude, lng: position.coords.longitude }; placePin(point); if (point.lat >= 28.2 && point.lat <= 29 && point.lng >= 76.9 && point.lng <= 78) map.setView(point, 16); }, () => { hint.textContent = 'Location permission was unavailable. Click the map to place a pin.'; }, { timeout: 10000 });
    });
  }
  if (heat) {
    fetch('/api/heatmap').then(response => { if (!response.ok) throw new Error(); return response.json(); }).then(points => {
      if (L.heatLayer) L.heatLayer(points.map(point => [point.lat, point.lng, point.weight]), { radius: 30, blur: 22, maxZoom: 12, minOpacity: .35 }).addTo(map);
      points.forEach(point => {
        const content = document.createElement('div'); const heading = document.createElement('strong'); heading.textContent = `${point.ticket} · ${point.priority}`;
        const text = document.createElement('p'); text.textContent = point.title; const link = document.createElement('a'); link.textContent = 'View report →'; link.href = '/complaints/' + encodeURIComponent(point.ticket); content.append(heading, text, link);
        L.circleMarker([point.lat, point.lng], { radius: 4, color: '#a791fa', fillColor: '#a791fa', fillOpacity: .7, weight: 1 }).bindPopup(content).addTo(map);
      });
    }).catch(() => { const message = document.createElement('div'); message.className = 'map-fallback'; message.textContent = 'Heatmap data could not load. The complaint queue remains available.'; element.after(message); });
  }
  setTimeout(() => map.invalidateSize(), 100);
}

function initialiseChart(element) {
  if (!window.Chart) { const note = document.createElement('p'); note.textContent = 'Chart is unavailable. The summary figures remain above.'; element.replaceWith(note); return; }
  const values = JSON.parse(element.dataset.values || '{}');
  const statusNames = { submitted: 'Submitted', in_progress: 'In progress', resolved: 'Awaiting confirmation', closed: 'Closed', reopened: 'Reopened' };
  const keys = Object.keys(values); const labels = keys.map(key => statusNames[key] || key);
  const palette = ['#a18ced', '#7189e3', '#b3a4d8', '#d2b587', '#8b90b2', '#ca929d', '#8898d0'];
  const bars = element.dataset.chart === 'category-bars';
  const noData = !Object.values(values).some(Boolean);
  if (noData) { const note = document.createElement('div'); note.className = 'empty-state'; note.style.padding = '35px 15px'; note.textContent = 'No report data yet.'; element.replaceWith(note); return; }
  new Chart(element, { type: bars ? 'bar' : 'doughnut', data: { labels, datasets: [{ data: Object.values(values), backgroundColor: palette, borderWidth: 0, borderRadius: bars ? 5 : 0, hoverOffset: 3 }] }, options: { responsive: true, maintainAspectRatio: false, cutout: '76%', plugins: { legend: { display: !bars, position: 'bottom', labels: { color: '#aaa5ba', boxWidth: 7, boxHeight: 7, padding: 15, font: { family: 'Geist', size: 11 }, usePointStyle: true } } }, scales: bars ? { x: { grid: { display: false }, ticks: { color: '#9691a6', font: { size: 8 }, maxRotation: 30 } }, y: { grid: { color: '#ffffff08' }, ticks: { color: '#9691a6', stepSize: 1, font: { size: 9 } }, beginAtZero: true } } : undefined } });
}
