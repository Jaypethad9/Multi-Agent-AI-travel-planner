const suggestions = [...document.querySelectorAll('#quick button')];

function isSelected(button) {
  return button.getAttribute('aria-pressed') === 'true';
}

const reviewFeedback = document.getElementById('feedback');

function updateReviewAction() {
  const hasChanges = Boolean(revisionNotes());
  document.getElementById('approve-btn').hidden = hasChanges;
  document.getElementById('revise-btn').hidden = !hasChanges;
}

function resetReview() {
  reviewFeedback.value = '';
  for (const button of suggestions) button.setAttribute('aria-pressed', 'false');
  updateReviewAction();
}

reviewFeedback.addEventListener('input', updateReviewAction);
resetReview();
for (const button of suggestions) {
  button.onclick = () => {
    button.setAttribute('aria-pressed', String(!isSelected(button)));
    updateReviewAction();
  };
}

function revisionNotes() {
  const notes = suggestions.filter(isSelected).map(button => button.textContent);
  const feedback = reviewFeedback.value.trim();
  if (feedback) notes.push(feedback);
  return notes.join('\n');
}

function parseWeather(value) {
  const text = toText(value);
  const now = text.match(/\*\*(.+?) right now:\*\* ([-.\d]+)°C \(feels like (.+?)°C\), (.*)/);
  const slots = [...text.matchAll(/^\| (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) \| ([-.\d]+)°C \| (.+?) \|/gm)];
  const readings = [];
  if (now) {
    const [, , temp, feelsLike, sky] = now;
    const details = [`Feels like ${feelsLike}°C`];
    for (const [, line] of text.matchAll(/^- ((?:Humidity|Wind): .+)$/gm)) {
      details.push(line);
    }
    readings.push({ label: 'Current', temp, sky, detail: details.join(' · ') });
  }

  for (const [, stamp, temp, sky] of slots) {
    const time = new Date(stamp.replace(' ', 'T') + 'Z');
    if (Number.isNaN(time.valueOf())) continue;
    const label = time.toLocaleString('en-IN', {
      day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit',
      timeZone: 'Asia/Kolkata'
    });
    readings.push({ label, temp, sky });
  }
  return { title: now?.[1] || 'Weather forecast', readings };
}

function weatherIcon(sky) {
  if (/rain|drizzle/i.test(sky)) return '☂';
  if (/snow/i.test(sky)) return '❄';
  if (/clear/i.test(sky)) return '☀';
  return '☁';
}

function packingTip(sky, temperature) {
  if (/rain|drizzle|storm/i.test(sky)) return 'Carry a rain layer.';
  if (temperature < 12) return 'Bring warm layers.';
  if (temperature > 28) return 'Carry water and sun protection.';
  return 'Pack a light layer.';
}

function renderWeather(root, value) {
  const { title, readings } = parseWeather(value);
  if (!readings.length) return;
  root.innerHTML = '<h4></h4><p>Short-term outlook · IST · Snapshot from planning time</p><div class="weather-focus" aria-live="polite"></div><div class="weather-slots"></div>';
  root.querySelector('h4').textContent = title;
  const focus = root.querySelector('.weather-focus');
  const strip = root.querySelector('.weather-slots');
  for (const { label, temp, sky, detail } of readings) {
    const icon = weatherIcon(sky);
    const button = document.createElement('button');
    button.innerHTML = `<span>${esc(label)}</span><b>${icon} ${esc(temp)}°C</b>${esc(sky)}`;
    button.onclick = () => {
      for (const choice of strip.children) choice.setAttribute('aria-pressed', String(choice === button));
      const tip = packingTip(sky, Number(temp));
      focus.innerHTML = `<div>${esc(label)} · ${esc(sky)}</div><strong>${icon} ${esc(temp)}°C</strong><div>${esc(detail || 'Forecast · IST')}</div><small>${tip}</small>`;
    };
    strip.append(button);
  }
  strip.firstElementChild.click();
}

// The form dates define trip length even when the model omits or merges headings.
function itineraryDays(data, cards, points) {
  const range = data?.user_query?.match(/^Depart on (\d{4}-\d{2}-\d{2}) and return on (\d{4}-\d{2}-\d{2})/m);
  const dates = range ? (Date.parse(range[2]) - Date.parse(range[1])) / 86400000 + 1 : 0;
  const duration = String(data?.trip_constraints?.duration || '').match(/^(\d+)\s*days?\b/i);
  const known = [...cards.map(c => Number(c.dataset.day)), ...points.map(p => p.day)];
  const length = Number.isInteger(dates) && dates > 0 ? dates :
    Math.max(0, Number(duration?.[1] || 0), ...known.filter(Number.isSafeInteger));
  // Avoid huge allocations for malformed generated day numbers.
  return length <= 3660 ? Array.from({length}, (_, i) => i + 1) :
    [...new Set(known.filter(n => Number.isSafeInteger(n) && n > 0))].sort((a,b)=>a-b);
}

let mapDays = [];
let travelMap, tripPoints = [], dayCards = [], selectedDay = 0;
function resetTripMap(data) {
  travelMap?.remove();
  travelMap = null;
  selectedDay = 0;
  $('#map-view').replaceChildren();
  tripPoints = data?.map_points || [];
  const finalCards = [...document.querySelectorAll('#final_response .day-card')];
  const finalNumbers = new Set(finalCards.map(c=>c.querySelector('summary span').textContent));
  dayCards = [...finalCards, ...[...document.querySelectorAll('#itinerary .day-card')]
    .filter(c=>!finalNumbers.has(c.querySelector('summary span').textContent))];
  dayCards.forEach(card=>{
    const day = Number(card.querySelector('summary span').textContent.split(' ')[1]);
    card.dataset.day = day;
    card.querySelector('summary').addEventListener('click',()=>{selectedDay = card.open ? 0 : day;});
    const button = document.createElement('button');
    button.className = 'map-day';
    button.textContent = 'View day on map ↗';
    button.onclick = ()=>{selectedDay = day; selectSection('map-view'); $('#sections').scrollIntoView();};
    card.querySelector('.day-body').append(button);
  });
  mapDays = itineraryDays(data, dayCards, tripPoints);
}

function mapsLink(label) {
  const link = document.createElement('a');
  link.href = 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent(label);
  link.textContent = 'Google Maps ↗';
  link.target = '_blank';
  link.rel = 'noopener noreferrer';
  return link;
}

function displayMap() {
  const root = $('#map-view');
  travelMap?.remove();
  travelMap = null;
  root.innerHTML = '<h4>Explore your route</h4><div class="day-filter"></div><div class="atlas-map" aria-label="Trip map"></div><p class="map-note"></p><div class="places"></div>';
  const note = root.querySelector('.map-note');
  const canvas = root.querySelector('.atlas-map');
  const list = root.querySelector('.places');
  if (!window.L) {
    canvas.hidden = true;
    note.textContent = 'No local map available for this trip. Search the destination instead. ';
    note.append(mapsLink($('#trip-title').textContent.split(' → ').pop()));
    return;
  }
  const map = travelMap = L.map(canvas,{scrollWheelZoom:false});
  // Django defaults to same-origin referrers. Identify the site to OSM
  // without sharing the page path, query string, credentials or itinerary.
  const tiles = L.gridLayer({maxZoom:19, updateWhenIdle:true, keepBuffer:1});
  map.attributionControl.addAttribution('&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> · <a href="https://www.geonames.org/">GeoNames</a> <a href="https://creativecommons.org/licenses/by/3.0/">CC BY 3.0</a>');
  tiles.createTile = function({x,y,z}, done) {
    const img = document.createElement('img');
    img.alt = '';
    img.controller = new AbortController();
    const signal = img.controller.signal;
    fetch(`https://tile.openstreetmap.org/${z}/${x}/${y}.png`, {
      credentials:'omit', referrerPolicy:'strict-origin', signal
    }).then(response => {
      // Block pages can be valid PNG images. Check HTTP status before decoding.
      if (!response.ok) throw Error('Tile unavailable');
      return response.blob();
    }).then(blob => {
      if (signal.aborted) return;
      img.onload = () => done(null, img);
      img.onerror = () => done(Error('Invalid tile'), img);
      img.src = URL.createObjectURL(blob);
    }).catch(error => {
      if (!signal.aborted) done(error, img);
    });
    return img;
  };
  tiles.on('tileunload', ({tile}) => {
    tile.controller.abort();
    tile.onload = tile.onerror = null;
    if (tile.src) URL.revokeObjectURL(tile.src);
  });
  const guidance = 'Approximate matches only. Dashed lines connect stops in mention order. Verify locations before traveling.';
  const unavailable = 'Map background unavailable. Showing approximate stops and connections only. Use the Google Maps links below for directions.';
  tiles.once('tileerror', () => {
    if (!map.hasLayer(tiles)) return;
    map.removeLayer(tiles);
    canvas.classList.add('route-only');
    if (!canvas.hidden) note.textContent = unavailable;
  });
  tiles.addTo(map);
  const layer = L.layerGroup().addTo(map);
  const filter = root.querySelector('.day-filter');
  function draw(day) {
    selectedDay = day;
    layer.clearLayers();
    list.replaceChildren();
    [...filter.children].forEach(b=>b.setAttribute('aria-pressed',String(Number(b.value)===day)));
    const points = tripPoints.filter(p=>!day || p.day===day);
    canvas.hidden = !points.length;
    if (!points.length) {
      const card = dayCards.find(c=>Number(c.dataset.day)===day);
      const label = card?.querySelector('summary')?.textContent.replace(/^Day\s+\d+/, '').trim();
      note.textContent = day ? 'No mapped stops for Day ' + day + '. ' : 'No mapped stops for this trip. ';
      note.append(mapsLink(label || $('#trip-title').textContent.split(' → ').pop()));
      return;
    }
    note.textContent = canvas.classList.contains('route-only') ? unavailable : guidance;
    map.invalidateSize({pan:false});
    const coords = points.map(p=>p.coords);
    const path = points.filter(p=>p.kind!=='Hotel').map(p=>p.coords);
    if (path.length>1) L.polyline(path,{color:'#155c4c',dashArray:'6 8',weight:3}).addTo(layer);
    points.forEach((p,i)=>{
      const row = document.createElement('div');
      const label = (p.day ? 'Day '+p.day+' · ' : '') + p.kind;
      const title = document.createElement('button');
      title.textContent = (i+1)+'. '+p.name;
      const popup = document.createElement('div');
      const name = document.createElement('strong');
      name.textContent = p.name;
      popup.append(name,document.createElement('br'),label,document.createElement('br'),mapsLink(p.name));
      const card = dayCards.find(c=>Number(c.dataset.day)===p.day);
      if (card) {
        const go = document.createElement('button');
        go.textContent = 'View day '+p.day;
        go.onclick = ()=>{
          selectSection(card.closest('#final')?'final':'itinerary-view');
          card.open=true;
          card.querySelector('summary').focus();
          card.scrollIntoView({block:'center'});
        };
        popup.append(go);
      }
      const icon=L.divIcon({className:'atlas-pin pin-'+p.kind,html:String(i+1),iconSize:[30,30]});
      const marker=L.marker(p.coords,{icon,title:p.name,alt:p.name}).addTo(layer).bindPopup(popup);
      marker.on('click',()=>{if(card)card.open=true;});
      title.onclick=()=>{map.setView(p.coords,14,{animate:false});marker.openPopup();canvas.scrollIntoView({block:'center'});};
      row.append(title,label,mapsLink(p.name));
      list.append(row);
    });
    map.fitBounds(coords,{padding:[34,34],maxZoom:13,animate:false});
  }
  for (const day of [0,...mapDays]) {
    const b=document.createElement('button');
    b.value=day;
    b.textContent=day?'Day '+day:'All days';
    b.onclick=()=>draw(day);
    filter.append(b);
  }
  draw(mapDays.includes(selectedDay) ? selectedDay : 0);
}
