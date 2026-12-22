/* Export from the saved final response, independent of the open day cards. */
function calendarFile(trip, title, id) {
  const valid = day => /^\d{4}-\d{2}-\d{2}$/.test(day) &&
    Number.isFinite(Date.parse(day)) && new Date(day).toISOString().startsWith(day);
  if (!valid(trip.departure) || !valid(trip.returnDate) || trip.departure > trip.returnDate) return null;
  // Calendar all-day events use an exclusive end date.
  const end = new Date(trip.returnDate);
  end.setUTCDate(end.getUTCDate() + 1);
  const escapeText = s => s.replace(/\\/g, '\\\\').replace(/\r\n?|\n/g, '\\n').replace(/[,;]/g, '\\$&');
  const stamp = new Date().toISOString().replace(/[-:]/g, '').replace(/\.\d+Z$/, 'Z');
  const lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Atlas//Trip Planner//EN',
    'BEGIN:VEVENT', 'UID:' + id + '@atlas.local', 'DTSTAMP:' + stamp,
    'DTSTART;VALUE=DATE:' + trip.departure.replaceAll('-', ''),
    'DTEND;VALUE=DATE:' + end.toISOString().slice(0, 10).replaceAll('-', ''),
    'SUMMARY:' + escapeText(title), 'DESCRIPTION:' + escapeText(trip.meta),
    'END:VEVENT', 'END:VCALENDAR'];
  const encoder = new TextEncoder();
  return lines.map(line => {
    let folded = '', bytes = 0;
    for (const letter of line) {
      const size = encoder.encode(letter).length;
      if (bytes + size > 75) { folded += '\r\n '; bytes = 1; }
      folded += letter;
      bytes += size;
    }
    return folded;
  }).join('\r\n') + '\r\n';
}

function configureExports(data) {
  const panel = $('#completion'), message = $('#export-message'), manual = $('#manual-copy');
  panel.hidden = $('#another-trip').hidden = !data;
  manual.hidden = true;
  manual.value = message.textContent = '';
  $('#printout').replaceChildren();
  document.body.classList.remove('printing-trip');
  for (const button of panel.querySelectorAll('button')) button.onclick = null;
  for (const link of panel.querySelectorAll('a')) link.removeAttribute('href');
  if (!data) return;

  const tripInfo = describeTrip(data.user_query || '');
  const title = $('#trip-title').textContent || tripInfo.title || 'Atlas itinerary';
  const meta = $('#trip-meta').textContent || tripInfo.meta;
  const content = [title, meta, data.final_response].filter(Boolean).join('\n\n');
  const filename = 'Atlas-' + (tripInfo.departure || 'itinerary');
  const calendar = calendarFile(tripInfo, title, activeTrip || crypto.randomUUID?.() || Date.now());
  $('#calendar-trip').hidden = !calendar;
  $('#calendar-trip').download = filename + '.ics';
  if (calendar) $('#calendar-trip').href = 'data:text/calendar;charset=utf-8,' + encodeURIComponent(calendar);
  $('#calendar-trip').onclick = () => {
    message.textContent = 'Open the .ics file to add the trip as one all-day calendar event.';
  };
  $('#download-trip').download = filename + '.txt';
  $('#download-trip').href = 'data:text/plain;charset=utf-8,' + encodeURIComponent(content);
  $('#copy-trip').onclick = async () => {
    try {
      await navigator.clipboard.writeText(content);
      message.textContent = 'Itinerary copied.';
    } catch {
      manual.hidden = false;
      manual.value = content;
      manual.select();
      message.textContent = 'Copy the selected itinerary using your device’s Copy command.';
    }
  };
  $('#print-trip').onclick = () => {
    $('#printout').innerHTML = '<h1>' + esc(title) + '</h1><p>' + esc(meta) + '</p>' + md(data.final_response);
    document.body.classList.add('printing-trip');
    window.print();
  };
  $('#another-trip').onclick = () => $('#new-thread').click();
}

window.addEventListener('afterprint', () => document.body.classList.remove('printing-trip'));
