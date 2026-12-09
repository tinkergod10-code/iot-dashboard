# Real-time web-based data visualisation

## Options for live updates without page refresh
1. AJAX polling: JavaScript calls `fetch('/api/sensors')` every N ms and updates the DOM.
   Simple, works through every proxy, easy to debug, one extra request per interval.
2. Server-Sent Events (SSE): one long HTTP response (`text/event-stream`), server pushes
   `data: {...}\n\n`. Browser API: `new EventSource('/stream')`. One-way, auto-reconnects.
3. WebSockets: two-way, needs Flask-SocketIO or similar; more moving parts.
For a 1-second sensor dashboard, polling or SSE is enough.

## Polling pattern
    async function poll() {
      try { const r = await fetch('/api/sensors', {cache: 'no-store'}); render(await r.json()); }
      catch (e) { showOffline(); }
      finally { setTimeout(poll, 1000); }
    }
Using setTimeout after each response (not setInterval) prevents overlapping requests when
the server is slow.

## Safe DOM updates
Set `element.textContent`, not innerHTML, for values coming from devices, to avoid HTML
injection.

## Showing state
- Connection indicator (green/red dot) from an `/api/status` field.
- "No data yet" placeholder when a sensor has never reported.
- Age of the last reading and a "stale" flag when it is older than a threshold.
- Error counter for malformed messages.

## Charts
Chart.js (`new Chart(ctx, {type: 'line', ...})`) can plot history; push new points to
`chart.data.datasets[0].data` and call `chart.update()`; cap the array length.
