// City documents for a findings page: the agenda, packet, minutes and
// ordinances for this meeting, read from /data/meetings.json. Loaded by
// notice.js on pages under /meetings/. Nothing shows when the list has no
// documents for the meeting yet.
(function () {
  var m = location.pathname.match(/^\/meetings\/([^\/]+)\/([^\/]+)\/$/);
  if (!m || document.getElementById('cw-sources')) return;
  var page = location.pathname.slice(1), videoId = m[2];
  var LABELS = [['agenda', 'City agenda'], ['packet', 'Agenda packet'], ['minutes', 'Minutes'],
    ['workshop_agenda', 'Workshop agenda'], ['workshop_packet', 'Workshop packet'],
    ['regular_agenda', 'Regular agenda'], ['regular_packet', 'Regular packet'], ['regular_minutes', 'Minutes']];
  var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var GENERIC = /^https:\/\/www\.collegeparkga\.gov\/AgendaCenter\/?$/i;

  // Only link to the city's site and its code host, whatever the data says.
  function safe(url) {
    return typeof url === 'string' && /^https:\/\/([a-z0-9-]+\.)*(collegeparkga\.gov|municode\.com)(\/|$)/i.test(url) ? url : '';
  }
  function shortDate(iso) {
    var p = String(iso || '').split('-');
    return p.length === 3 ? MONTHS[+p[1] - 1] + ' ' + (+p[2]) : '';
  }
  function link(label, url) {
    var a = document.createElement('a');
    a.href = url; a.target = '_blank'; a.rel = 'noopener'; a.textContent = label;
    return a;
  }

  fetch('/data/meetings.json').then(function (r) { return r.ok ? r.json() : null; }).then(function (data) {
    if (!data || !data.meetings) return;
    var row = null;
    data.meetings.forEach(function (r) {
      if (r.page === page || (r.duplicates || []).indexOf(page) >= 0) row = r;
    });
    if (!row) data.meetings.forEach(function (r) { if (!row && r.video_id === videoId) row = r; });
    if (!row) return;

    var docs = [], links = row.links || {};
    LABELS.forEach(function (pair) {
      if (safe(links[pair[0]])) docs.push([pair[1], links[pair[0]]]);
    });
    (row.minutes_in || []).forEach(function (mi) {
      if (!safe(mi.url)) return;
      var name = mi.part === 'workshop' ? 'Workshop minutes' : mi.part === 'regular' ? 'Regular minutes' : 'Minutes';
      docs.push([name + ', in the ' + shortDate(mi.packet_date) + ' packet' + (mi.page ? ' (p. ' + mi.page + ')' : ''),
        mi.url + (mi.page ? '#page=' + mi.page : '')]);
    });
    // Words with no time marks, shown only when the report has no full transcript of its own.
    var tt = row.transcript_text;
    if (tt && /^data\/transcripts\/\d{4}-\d{2}-\d{2}-[a-z]+\.txt$/.test(tt.path || '') &&
        !document.querySelector('a[href*="transcript"]')) {
      docs.push(['Transcript, text only', '/m/' + tt.path.slice(17, -4) + '/transcript/']);
    }
    var ords = (row.ordinances || []).filter(function (o) { return o && o.number; });
    if (!docs.length && !ords.length) return;

    var css = document.createElement('style');
    css.textContent =
      '#cw-sources{max-width:760px;margin:1.5rem auto;padding:1rem 1.25rem;border:1px solid rgba(127,127,127,.35);border-radius:12px;font:14px/1.6 Inter,system-ui,sans-serif;color:inherit}' +
      '#cw-sources h2{font:600 12px/1.3 ui-monospace,SFMono-Regular,Menlo,monospace;margin:0 0 .5rem;letter-spacing:.08em;text-transform:uppercase;opacity:.75}' +
      '#cw-sources .cw-docs{display:flex;flex-wrap:wrap;gap:.1rem 1.1rem}' +
      '#cw-sources a{color:inherit;text-underline-offset:3px;display:inline-flex;align-items:center;min-height:44px}' +
      '#cw-sources ul{margin:.4rem 0 0;padding-left:1.1rem}#cw-sources li{margin:.15rem 0}#cw-sources li a{display:inline;min-height:0}' +
      '@media print{#cw-sources{border:0;padding:0}}';
    document.head.appendChild(css);

    var box = document.createElement('aside');
    box.id = 'cw-sources';
    box.setAttribute('aria-label', 'City documents for this meeting');
    var h = document.createElement('h2');
    h.textContent = 'City documents for this meeting';
    box.appendChild(h);
    if (docs.length) {
      var line = document.createElement('div');
      line.className = 'cw-docs';
      docs.forEach(function (d) { line.appendChild(link(d[0], d[1])); });
      box.appendChild(line);
    }
    if (ords.length) {
      var ul = document.createElement('ul');
      ords.forEach(function (o) {
        var li = document.createElement('li');
        var text = 'Ordinance ' + o.number + (o.title ? ': ' + o.title : '');
        if (safe(o.url)) li.appendChild(link(text, o.url + (o.page ? '#page=' + o.page : '')));
        else li.textContent = text + (o.page ? ' (packet p. ' + o.page + ')' : '');
        ul.appendChild(li);
      });
      box.appendChild(ul);
    }
    var bar = document.querySelector('.meeting-bar');
    var notice = document.getElementById('cw-notice');
    if (bar && bar.parentNode) bar.parentNode.insertBefore(box, bar.nextSibling);
    else if (notice && notice.parentNode) notice.parentNode.insertBefore(box, notice);
    else document.body.appendChild(box);

    // The report's own "Agenda" link goes to the city's front page. Point it at this meeting's file.
    var best = safe(links.packet) || safe(links.regular_packet) || safe(links.agenda) || safe(links.regular_agenda);
    if (best) Array.prototype.forEach.call(document.querySelectorAll('a[href]'), function (a) {
      if (GENERIC.test(a.getAttribute('href')) && !box.contains(a)) a.href = best;
    });
  }).catch(function () { /* the page works without this */ });
})();
