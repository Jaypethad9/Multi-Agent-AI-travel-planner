/* Atlas travel planner front-end (single file: no duplicate globals) */
const $ = s => document.querySelector(s);
const RESULT_FIELDS = ['flight_results', 'hotel_results', 'weather_results', 'budget_results'];

/* ---------- tiny, safe markdown renderer ---------- */
const esc = v => String(v).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

function inline(v) {
  return esc(v)
    .replace(/`(.+?)`/g, '<code>$1</code>')
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[^*])\*(?!\s)(.+?)\*(?!\*)/g, '$1<em>$2</em>')
    .replace(/\[(.+?)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
}

const isTableSep = l => l.includes('|') && /^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?$/.test(l);
const splitRow = l => l.replace(/^\||\|$/g, '').split('|').map(c => c.trim());

function toText(value) {
  if (value == null || value === '') return '';
  if (typeof value === 'string') return value;
  return '```\n' + JSON.stringify(value, null, 2) + '\n```';
}

function md(value) {
  const src = toText(value);
  if (!src) return '<p class="empty">No notes returned yet.</p>';
  const lines = src
    .replace(/\\n/g, '\n')                 // literal "\n" sequences from double-encoded JSON
    .replace(/<br\s*\/?>/gi, ' · ')        // models sometimes emit <br> inside table cells
    .split(/\r?\n/);

  let out = '', inList = false, inTable = false, inCode = false;
  const closeBlocks = () => {
    if (inList) { out += '</ul>'; inList = false; }
    if (inTable) { out += '</tbody></table></div>'; inTable = false; }
  };

  for (let i = 0; i < lines.length; i++) {
    const raw = lines[i], l = raw.trim();

    if (l.startsWith('```')) { closeBlocks(); out += inCode ? '</pre>' : '<pre>'; inCode = !inCode; continue; }
    if (inCode) { out += esc(raw) + '\n'; continue; }
    if (!l) { closeBlocks(); continue; }

    // table: header row followed by a separator row
    if (!inTable && l.includes('|') && i + 1 < lines.length && isTableSep(lines[i + 1].trim())) {
      closeBlocks();
      out += '<div class="table-wrap"><table><thead><tr>' + splitRow(l).map(c => `<th>${inline(c)}</th>`).join('') + '</tr></thead><tbody>';
      inTable = true; i++; continue;
    }
    if (inTable) {
      if (l.includes('|')) { out += '<tr>' + splitRow(l).map(c => `<td>${inline(c)}</td>`).join('') + '</tr>'; continue; }
      closeBlocks();
    }

    const h = l.match(/^(#{1,6})\s+(.+)/);
    if (h) { closeBlocks(); const n = Math.min(h[1].length + 2, 6); out += `<h${n}>${inline(h[2])}</h${n}>`; continue; }

    if (/^(-{3,}|\*{3,}|_{3,})$/.test(l)) { closeBlocks(); out += '<hr>'; continue; }

    const b = l.match(/^(?:[-*•]|\d+[.)])\s+(.+)/);
    if (b) { if (!inList) { out += '<ul>'; inList = true; } out += '<li>' + inline(b[1]) + '</li>'; continue; }

    closeBlocks();
    out += '<p>' + inline(l) + '</p>';
  }
  if (inCode) out += '</pre>';
  closeBlocks();
  return out;
}

/* ---------- rendering ---------- */
const sections = {
  final: ['Final plan', 'M4 12l5 5L20 6'],
  'itinerary-view': ['Itinerary', 'M4 5h16v16H4zM4 10h16M8 3v4m8-4v4M8 15h2m4 0h2'],
  flight_results: ['Flights', 'M3 20h18M2 11l4 4 15-6a2 2 0 0 0-2-3l-6 2-6-5-2 1 4 6-3 2-2-2z'],
  hotel_results: ['Hotels', 'M3 19V5m0 11h18v3M3 12h18v4M6 12V8h5v4m2 0V8h5v4'],
  weather_results: ['Weather', 'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1'],
  'map-view': ['Map', 'M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2zM9 3v16m6-14v16'],
  budget_results: ['Budget', 'M6 4h12M6 9h12M7 4h3a5 5 0 0 1 0 10H7l8 7']
};

// Only interpret the flight agent's labeled per-adult ranges. Older free-form
// recommendations stay readable without guessing a price or multiplying a total.
function renderTicket(root, value, query) {
  const text = toText(value);
  const route = text.match(/^\*\*(.+?) → (.+?)\*\*/);
  if (!route || !text.includes('AI estimates per adult in economy')) return;
  const trip = describeTrip(query);
  const count = trip.travelers;
  const money = new Intl.NumberFormat('en-IN', {style:'currency', currency:'INR', maximumFractionDigits:0});
  const range = (pair, n = 1) => pair ? pair.map(v => money.format(v * n)).join(' – ') : 'Unavailable';
  function prices(label) {
    const line = text.split('\n').find(line => line.startsWith('- ' + label + ':'));
    const match = line?.match(/: INR ([\d,]+)\s*[–-]\s*([\d,]+)$/);
    if (!match) return null;
    const pair = match.slice(1).map(x => Number(x.replaceAll(',', '')));
    return pair.every(Number.isSafeInteger) && pair[0] > 0 && pair[0] <= pair[1] ? pair : null;
  }
  const round = prices('Round-trip');
  const total = round && count > 0 && Number.isSafeInteger(round[1] * count);
  const carriers = text.match(/^Carriers in matching AviationStack records: (.+)$/m)?.[1].split(', ') || [];
  const duration = text.match(/Estimated journey time: (\d+)–(\d+) minutes/);
  const time = n => [Math.floor(n / 60) && Math.floor(n / 60) + 'h', n % 60 && n % 60 + 'm'].filter(Boolean).join(' ');
  const endpoint = (code, city) => {
    const name = city?.replace(/\s*\([A-Z]{3}\)$/i, '').trim();
    return `<div><strong>${esc(code)}</strong>${name && name.toLowerCase() !== code.toLowerCase() ? esc(name) : ''}</div>`;
  };
  const date = day => new Date(day + 'T00:00:00').toLocaleDateString('en-GB', {day:'numeric', month:'short', year:'numeric'});
  const url = new URL('https://www.google.com/travel/flights');
  const from = trip.origin || route[1], to = trip.destination || route[2];
  const dates = trip.departure && trip.returnDate;
  const search = [`Round trip flights from ${from} to ${to}`,
    dates && `on ${trip.departure} returning ${trip.returnDate}`,
    count && `for ${count} traveler${count === 1 ? '' : 's'}`, 'economy'].filter(Boolean);
  url.searchParams.set('q', search.join(' '));
  url.searchParams.set('curr', 'INR');
  const tips = text.split(/\n\n/).slice(3).filter(line => !line.startsWith('- '));
  root.innerHTML = `<div class="ticket">
    <div class="ticket-top">
      <div class="ticket-brand"><b>✦ atlas.</b><span>Round trip · Economy</span></div>
      <div class="ticket-route">
        ${endpoint(route[1],trip.origin)}
        <div class="ticket-path"><div aria-hidden="true">✈</div>${duration ? time(duration[1]) + ' – ' + time(duration[2]) : ''}</div>
        ${endpoint(route[2],trip.destination)}
      </div>
      <div class="ticket-info">
        ${dates ? `<div>Departure<b>${date(trip.departure)}</b></div><div>Return<b>${date(trip.returnDate)}</b></div>` : ''}
        ${count ? `<div>Travelers<b>${count}</b></div>` : ''}
      </div>
    </div>
    <div class="ticket-stub">
      <div class="ticket-airlines">${carriers.length ? 'Airlines in matching flight records' : 'No matching airline records available'}
        <div>${carriers.map(name => `<span>${esc(name)}</span>`).join('')}</div>
      </div>
      <div class="ticket-prices">
        <div class="fare">One-way per adult<b>${range(prices('One-way'))}</b></div>
        <div class="fare">Round-trip per adult<b>${range(round)}</b></div>
      </div>
      ${total ? `<div class="ticket-total">Estimated round-trip airfare for ${count} traveler${count === 1 ? '' : 's'}<b>${range(round, count)}</b></div>` : ''}
      <div class="ticket-actions"><small>AI estimates at adult fares. No live price or seat availability check.</small>
        <a href="${esc(url.href)}" target="_blank" rel="noopener noreferrer">Search Google Flights ↗</a>
      </div>
    </div>
  </div>
  <details class="ticket-tips"><summary>Booking tips</summary>${tips.map(t => `<p>${esc(t)}</p>`).join('')}</details>`;
}

function renderStays(root, cards, query) {
  // Older plans stored the search results as linked Markdown bullets.
  if (!cards?.length) {
    cards = [...root.querySelectorAll('li, p')].flatMap(item => {
      const link = item.querySelector('a');
      const title = link || item.querySelector('strong');
      if (!title || !item.textContent.startsWith(title.textContent)) return [];
      return [{title: title.textContent, url: link?.href,
        description: item.textContent.slice(title.textContent.length).replace(/^\s*[-—:]\s*/, '')}];
    });
    if (!cards.length) return;
  }
  const grid = document.createElement('div');
  grid.className = 'stay-grid';
  const add = (parent, tag, text, cls) => {
    const node = document.createElement(tag);
    node.textContent = text;
    if (cls) node.className = cls;
    parent.append(node);
    return node;
  };
  for (const card of cards) {
    let url;
    try {
      const parsed = new URL(card.url);
      if (['http:', 'https:'].includes(parsed.protocol)) url = parsed;
    } catch { /* Keep recommendations without a valid booking link. */ }
    const guide = /\b(best hotels|top \d+|hotels in|where to stay|hotel guide|places to stay)\b/i.test(card.title);
    const box = add(grid, 'article', '', 'stay-card');
    const head = add(box, 'div', '', 'stay-head');
    add(head, 'span', guide ? 'Area guide' : 'Accommodation', 'stay-type');
    if (card.rating) add(head, 'span', '★ ' + card.rating, 'stay-rating');
    add(box, 'h4', card.title);
    if (card.location) add(box, 'div', card.location, 'stay-location');
    if (card.description) add(box, 'p', card.description);
    if (card.amenities) {
      const tags = add(box, 'div', '', 'stay-tags');
      for (const amenity of card.amenities.split(',').map(x => x.trim()).filter(Boolean)) add(tags, 'span', amenity);
    }
    const foot = add(box, 'div', '', 'stay-foot');
    if (!guide) {
      const place = card.location || describeTrip(query).destination;
      const locationLink = mapsLink([card.title, place].filter(Boolean).join(', '));
      locationLink.className = 'hotel-map-link';
      foot.append(locationLink);
    }
    if (card.price_per_night) add(foot, 'strong', card.price_per_night + ' / night');
    if (url) {
      add(foot, 'small', url.hostname.replace(/^www\./, ''));
      const link = add(foot, 'a', guide ? 'Read guide ↗' : 'View details ↗');
      link.href = url.href;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
    }
  }
  const title = document.createElement('h4');
  title.textContent = 'Places to stay';
  const note = document.createElement('p');
  note.textContent = 'Check rates and availability for your dates with the property.';
  root.replaceChildren(title, note, grid);
}

function renderSection(key, value, query, cards) {
  const root = $('#' + key);
  root.innerHTML = md(value);
  root.querySelectorAll('.table-wrap').forEach(box => box.tabIndex = 0);
  if (key === 'flight_results') renderTicket(root, value, query);
  if (key === 'hotel_results') renderStays(root, cards, query);
  if (key === 'weather_results') renderWeather(root, value);
  if (key === 'itinerary' || key === 'final_response') buildTimeline(root);
}

function buildTimeline(root) {
  const cards = [];
  const dayPattern = /^(?:[📅🗓]\uFE0F?\s*)?Day\s+(\d+)\b\s*[-‑–—:|.]?\s*(.*)$/iu;
  const closing = /^(?:\d+[.)]\s*)?(?:(?:estimated |total |trip )?(?:costs?|budget)(?: summary| breakdown)?|packing (?:list|tips)|next steps|travel tips|important notes|booking advice|summary|weather & packing)\b/i;
  const activity = /^(?:early morning|morning|breakfast|lunch|afternoon|evening|night|dinner|stay|overnight|\d{1,2}:\d{2})\b/i;
  // Some plans use list items for day headings. Split those lists without
  // touching nested table cells, links or the original activity formatting.
  for (const list of root.querySelectorAll(':scope > ul')) {
    if (![...list.children].some(li => dayPattern.test(li.textContent.trim()))) continue;
    let group;
    for (const li of [...list.children]) {
      if (dayPattern.test(li.textContent.trim()) || closing.test(li.textContent.trim())) {
        const heading = document.createElement('p');
        heading.append(...li.childNodes);
        list.before(heading);
        group = null;
      } else {
        if (!group) {
          group = document.createElement('ul');
          list.before(group);
        }
        group.append(li);
      }
    }
    list.remove();
  }

  let body, level;
  for (const node of [...root.children]) {
    const heading = /^H[3-6]$/.test(node.tagName);
    const text = node.textContent.trim();
    const label = heading || node.tagName === 'P';
    const match = label && text.match(dayPattern);
    if (match) {
      const card = document.createElement('details');
      card.className = 'day-card';
      card.open = cards.length === 0;
      const summary = document.createElement('summary');
      summary.className = 'day';
      const badge = document.createElement('span');
      badge.textContent = 'Day ' + match[1];
      summary.append(badge, match[2]);
      body = document.createElement('div');
      body.className = 'day-body';
      level = heading ? Number(node.tagName[1]) : 6;
      card.append(summary, body);
      node.replaceWith(card);
      if (node.querySelector('a')) body.append(node);
      cards.push(card);
      continue;
    }
    if (!body) continue;
    if (label && !activity.test(text) && (closing.test(text) ||
        (heading && Number(node.tagName[1]) <= level && body.childElementCount))) {
      body = null;
      continue;
    }
    if (node.tagName === 'P' && activity.test(text)) node.classList.add('activity');
    body.append(node);
  }
  if (!cards.length) return;
  const tools = document.createElement('div');
  tools.className = 'timeline-tools';
  const count = document.createElement('strong');
  count.textContent = cards.length === 1 ? '1 day' : cards.length + ' days';
  tools.append(count);
  for (const open of [true, false]) {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = open ? 'Expand all' : 'Collapse all';
    button.onclick = () => cards.forEach(card => card.open = open);
    tools.append(button);
  }
  cards[0].before(tools);
}

function selectSection(id) {
  for (const key of Object.keys(sections)) $('#' + key).hidden = key !== id;
  if (id === 'map-view') displayMap();
  $('#sections').querySelectorAll('button').forEach(button => {
    button.setAttribute('aria-pressed', String(button.getAttribute('aria-controls') === id));
  });
}

function showResult(data) {
  const draft = data.itinerary || data.__interrupt__?.[0]?.draft_itinerary || data.__interrupt__?.[0]?.value?.draft_itinerary;
  const final = data.final_response;
  const available = {final, 'itinerary-view': draft, ...Object.fromEntries(RESULT_FIELDS.map(k => [k, data[k]]))};
  if (draft || data.approved) available['map-view'] = true;
  const keys = Object.keys(available).filter(k => available[k]);
  if (!keys.length) throw Error('No plan returned. Check your trip details.');
  // Discard panels from a previously opened trip, including old timeline controls.
  for (const key of ['itinerary', 'final_response', ...RESULT_FIELDS]) {
    $('#' + key).replaceChildren();
  }
  const destination = describeTrip(data.user_query || '').destination || data.trip_constraints?.destination || '';
  const scene = /\b(japan|tokyo|kyoto|osaka|fuji|nara|hiroshima|yokohama)\b/i.test(destination) ? 'japan'
    : /\b(goa|bali|maldives|phuket|mauritius|seychelles|andaman|lakshadweep|hawaii|zanzibar)\b/i.test(destination) ? 'beach'
    : 'mountains';
  $('.results-heading').dataset.scene = scene;
  $('#results').hidden = false;
  $('#status').hidden = true;
  const approved = data.approved === true && !!final;
  $('#plan-stage').textContent = final ? (approved ? 'Approved' : 'Response') : 'Ready for review';
  configureExports(approved ? data : null);
  $('#approval').hidden = !!final || !draft;
  $('#review-status').textContent = '';
  $('#sections').replaceChildren();
  for (const key of keys) {
    if (key !== 'map-view') renderSection(key === 'itinerary-view' ? 'itinerary' : key === 'final' ? 'final_response' : key, available[key], data.user_query || '', data.hotel_cards);
    const [label, path] = sections[key];
    const button = document.createElement('button');
    button.setAttribute('aria-controls', key);
    button.innerHTML = `<svg aria-hidden="true" viewBox="0 0 24 24"><path d="${path}"/></svg>${key === 'final' && !approved ? 'Response' : final && key === 'itinerary-view' ? 'Draft' : label}`;
    button.onclick = () => selectSection(key);
    $('#sections').append(button);
  }
  resetTripMap(data);
  clearSuggestions();
  selectSection(keys[0]);
  $('#results').scrollIntoView({block:'start', behavior:matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth'});
}

const stages = {
  supervisor: 'Understand your trip',
  flight_agent: 'Compare flight options',
  hotel_agent: 'Find places to stay',
  weather_agent: 'Check the weather',
  budget_agent: 'Estimate expenses',
  itinerary_agent: 'Build your itinerary',
  revise_itinerary: 'Revise your itinerary',
  final_response: 'Prepare your final plan'
};
const specialists = ['flight_agent', 'hotel_agent', 'weather_agent', 'budget_agent'];
const progress = $('#planning');
const bar = $('#progress-bar');
let steps;

function drawProgress() {
  const list = $('#steps');
  list.replaceChildren();
  const labels = {queued:'Pending', running:'In progress', done:'Complete', failed:'Stopped'};
  for (const [id, state] of steps) {
    const row = document.createElement('li');
    row.dataset.state = state;
    const mark = document.createElement('span');
    mark.textContent = state === 'done' ? '✓' : state === 'failed' ? '!' : '';
    const label = document.createElement('small');
    label.textContent = labels[state];
    row.append(mark, stages[id], label);
    list.append(row);
  }
  const done = [...steps.values()].filter(state => state === 'done').length;
  const routing = steps.get('supervisor') === 'running' || steps.get('supervisor') === 'queued';
  $('#progress-count').textContent = routing ? '' : `${done} of ${steps.size} complete`;
  bar.max = steps.size;
  if (routing) bar.removeAttribute('value');
  else bar.value = done;
}

function startProgress(payload) {
  const first = payload.query ? 'supervisor' : payload.approved ? 'final_response' : 'revise_itinerary';
  steps = new Map([[first, 'queued']]);
  $('#progress-title').textContent = $('#trip-title').textContent;
  $('#progress-meta').textContent = $('#trip-meta').textContent;
  $('#progress-current').textContent = 'Starting…';
  $('#progress-error').textContent = '';
  drawProgress();
  progress.hidden = false;
  progress.scrollIntoView({block:'start'});
}

function updateProgress(event) {
  const {agent, status, selected, blocked} = event;
  if (agent === 'human_approval') {
    if (status === 'waiting') $('#progress-current').textContent = 'Ready for review';
    return;
  }
  if (!Object.hasOwn(stages, agent)) return;
  steps.set(agent, status);
  if (selected && !blocked) {
    for (const id of specialists) if (selected.includes(id)) steps.set(id, 'queued');
    steps.set('itinerary_agent', 'queued');
  }
  if (status === 'running') $('#progress-current').textContent = stages[agent];
  if (status === 'done') $('#progress-current').textContent = 'Finishing this step…';
  drawProgress();
}

async function post(url, payload) {
  startProgress(payload);
  try {
    const response = await fetch(url, {
      method: 'POST',
      headers: {'Content-Type': 'application/json', Accept: 'application/x-ndjson',
                'X-CSRFToken': document.cookie.match(/(?:^|; *)csrftoken=([^;]+)/)?.[1] || ''},
      body: JSON.stringify(payload)
    });
    if (!response.ok) {
      const problem = await response.json().catch(() => ({}));
      throw Error(problem.error || 'Could not start planning.');
    }
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = '';
    while (true) {
      const {done, value} = await reader.read();
      if (done) break;
      buffer += value;
      const lines = buffer.split('\n');
      buffer = lines.pop();
      for (const line of lines) {
        if (!line.trim()) continue;
        const event = JSON.parse(line);
        if (event.error) throw Error(event.error);
        if (event.result) {
          progress.hidden = true;
          return event;
        }
        updateProgress(event);
      }
    }
    throw Error('The connection closed before your plan was ready.');
  } catch (error) {
    for (const [id, status] of steps) if (status === 'running') steps.set(id, 'failed');
    drawProgress();
    $('#progress-current').textContent = 'Planning paused';
    $('#progress-error').textContent = error.message;
    throw error;
  }
}

/* ---------- actions ---------- */
const trip = $('#trip');
const departure = $('#departure');
const returnDate = $('#return-date');

function updateTrip() {
  const now = new Date();
  const today = new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  departure.min = today;
  returnDate.min = departure.value >= today ? departure.value : today;
  const nights = (returnDate.valueAsNumber - departure.valueAsNumber) / 86400000;
  const duration = Number.isFinite(nights) && nights >= 0 && departure.value >= today
    ? (nights === 0 ? 'Day trip' : `${nights + 1} days · ${nights} night${nights === 1 ? '' : 's'}`)
    : '';
  $('#duration').value = duration;
  const from = $('#origin'), to = $('#destination');
  for (const field of [from, to]) {
    field.setCustomValidity(field.value.trim() ? '' : 'Enter a city or airport.');
  }
  if (to.value.trim() && from.value.trim().toLowerCase() === to.value.trim().toLowerCase()) {
    to.setCustomValidity('Choose a different destination.');
  }
  return duration;
}

function buildPrompt(data, duration) {
  const get = name => (data.get(name) || '').trim();
  const interests = data.getAll('interest');
  return [
    `Plan a round trip from ${get('origin')} to ${get('destination')} for ${get('travelers')} traveler(s).`,
    `Depart on ${get('departure')} and return on ${get('returnDate')} (${duration}).`,
    get('budget') && `Total budget for the entire group and trip: INR ${get('budget')}.`,
    get('style') && `Travel style: ${get('style')}.`,
    get('pace') && `Daily pace: ${get('pace')}.`,
    interests.length && `Interests: ${interests.join(', ')}.`,
    get('notes') && `Preferences: ${get('notes')}`,
    'Include transport options, accommodation if needed, weather guidance, estimated expenses and a day-by-day itinerary.'
  ].filter(Boolean).join('\n');
}

trip.addEventListener('input', updateTrip);
updateTrip();
trip.onsubmit = async event => {
  event.preventDefault();
  const duration = updateTrip();
  if (!trip.reportValidity() || $('#plan-btn').disabled) return;
  const fields = new FormData(trip);
  const query = buildPrompt(fields, duration);
  $('#trip-title').textContent = fields.get('origin').trim() + ' → ' + fields.get('destination').trim();
  const date = key => new Date(fields.get(key) + 'T00:00:00').toLocaleDateString('en-GB', {day:'numeric',month:'short',year:'numeric'});
  const count = fields.get('travelers');
  $('#trip-meta').textContent = `${date('departure')} – ${date('returnDate')} · ${duration} · ${count} traveler${count === '1' ? '' : 's'}`;
  $('#results').hidden = true;
  $('#final').hidden = true;
  $('#feedback').value = '';
  $('#status').hidden = true;
  $('#plan-btn').disabled = true;
  try {
    const data = await post('/api/plan/', { query });
    activeTrip = data.thread_id;
    loadHistory();
    showResult(data.result);
    $('#status').textContent = data.waiting_for_approval ? 'Draft ready for your review.' : 'Response ready.';
  } catch (e) {
    $('#status').hidden = !progress.hidden;
    $('#status').textContent = e.message;
  } finally {
    $('#plan-btn').disabled = false;
  }
};

async function submitApproval(approved) {
  if ($('#approve-btn').disabled) return;
  $('#approve-btn').disabled = $('#revise-btn').disabled = $('#plan-btn').disabled = true;
  $('#review-status').textContent = approved ? 'Polishing your final plan…' : 'Reworking the itinerary around your feedback…';
  try {
    showResult((await post('/api/approve/', { thread_id: activeTrip, approved, feedback: approved ? '' : revisionNotes() })).result);
    $('#feedback').value = '';
    loadHistory();
  } catch (e) {
    $('#review-status').textContent = e.message;
  } finally {
    $('#approve-btn').disabled = $('#revise-btn').disabled = $('#plan-btn').disabled = false;
  }
}

$('#approve-btn').onclick = () => submitApproval(true);
$('#revise-btn').onclick = () => {
  if (!revisionNotes()) return alert('Add a note about what you would like changed.');
  submitApproval(false);
};

let savedTrips = [];
let activeTrip = null;
let openingTrip = false;
let historyRequest = 0;

function describeTrip(query) {
  const [route, dates] = query.split('\n');
  const match = route.match(/^Plan a round trip from (.+) to (.+) for (\d+) traveler/);
  if (!match) return {title: route.slice(0, 90), meta: ''};
  const period = dates?.match(/^Depart on (\S+) and return on (\S+) /);
  const format = day => new Date(day + 'T00:00:00').toLocaleDateString('en-GB', {day:'numeric',month:'short',year:'numeric'});
  return {
    origin: match[1], destination: match[2], travelers: Number(match[3]),
    departure: period?.[1], returnDate: period?.[2],
    title: match[1] + ' → ' + match[2],
    meta: (period ? format(period[1]) + ' – ' + format(period[2]) + ' · ' : '') +
          match[3] + (match[3] === '1' ? ' traveler' : ' travelers')
  };
}

function renderHistory() {
  const search = $('#search-trips').value.trim().toLowerCase();
  const list = $('#saved-trips');
  list.replaceChildren();
  $('#trip-count').textContent = savedTrips.length;
  for (const item of savedTrips) {
    const {title, meta} = describeTrip(item.query);
    if (!(title + ' ' + meta).toLowerCase().includes(search)) continue;
    const button = document.createElement('button');
    const name = document.createElement('strong');
    const detail = document.createElement('small');
    const stamp = new Date(item.updated_at).toLocaleDateString('en-GB', {day:'numeric',month:'short',year:'numeric'});
    name.textContent = title;
    detail.textContent = (item.status === 'complete' ? 'Saved' : 'Draft') + ' · ' + stamp;
    button.title = meta || title;
    button.append(name, detail);
    if (activeTrip === item.thread_id) button.setAttribute('aria-current', 'page');
    button.onclick = () => openTrip(item.thread_id);
    list.append(button);
  }
  $('#history-message').textContent = list.childElementCount ? '' :
    savedTrips.length ? 'No matching trips.' : 'Your trips will appear here after planning.';
}

async function getHistory(path = '') {
  const response = await fetch('/api/trips/' + path, {cache:'no-store'});
  if (!response.ok) throw Error('Could not open saved trips. Refresh to try again.');
  return response.json();
}

async function loadHistory() {
  const id = ++historyRequest;
  try {
    const data = await getHistory();
    if (id !== historyRequest) return;
    savedTrips = data.trips;
    renderHistory();
  } catch (error) {
    $('#history-message').textContent = 'Trip history unavailable. Refresh to retry.';
  }
}

function toggleHistory(open) {
  $('#history-toggle').setAttribute('aria-expanded', String(open));
}

async function openTrip(id) {
  if (openingTrip || $('#plan-btn').disabled) return;
  openingTrip = true;
  $('#plan-btn').disabled = $('#approve-btn').disabled = $('#revise-btn').disabled = true;
  $('#history-message').textContent = 'Opening trip…';
  try {
    const data = await getHistory(encodeURIComponent(id) + '/');
    const info = describeTrip(data.query);
    $('#trip-title').textContent = info.title;
    $('#trip-meta').textContent = info.meta;
    $('#feedback').value = '';
    progress.hidden = true;
    activeTrip = id;
    toggleHistory(false);
    showResult({...data.result, user_query: data.query});
    if (!data.resumable && !data.result.final_response) {
      $('#approval').hidden = true;
      $('#plan-stage').textContent = 'Saved draft';
    }
    renderHistory();
  } catch (error) {
    $('#history-message').textContent = error.message;
  } finally {
    openingTrip = false;
    $('#plan-btn').disabled = $('#approve-btn').disabled = $('#revise-btn').disabled = false;
  }
}

$('#history-toggle').onclick = () => toggleHistory($('#history-toggle').getAttribute('aria-expanded') !== 'true');
$('#search-trips').oninput = renderHistory;
$('#new-thread').onclick = $('#start-trip').onclick = () => {
  if ($('#plan-btn').disabled) return;
  activeTrip = null;
  configureExports(null);
  resetTripMap(null);
  trip.reset();
  updateTrip();
  $('#results').hidden = progress.hidden = $('#status').hidden = true;
  toggleHistory(false);
  renderHistory();
  window.scrollTo(0, 0);
  $('#origin').focus();
};
loadHistory();
