// Shared "how this is made" and corrections notice for every CouncilWatch page.
// Loaded with <script src="/assets/notice.js" defer></script>. Edit the text
// here once and every page picks it up.
(function () {
  if (document.getElementById('cw-notice')) return;
  var css = document.createElement('style');
  css.textContent =
    '#cw-notice{max-width:760px;margin:3rem auto 0;padding:1.25rem 1.5rem;border:1px solid rgba(127,127,127,.35);border-radius:12px;font:14px/1.6 Inter,system-ui,sans-serif;color:inherit;opacity:.92}' +
    '#cw-notice h2{font:600 15px/1.3 Inter,system-ui,sans-serif;margin:0 0 .5rem;letter-spacing:.02em}' +
    '#cw-notice p{margin:.4rem 0}#cw-notice a{color:inherit;text-underline-offset:3px}' +
    '@media print{#cw-notice{border:0;padding:0}}';
  document.head.appendChild(css);

  var box = document.createElement('aside');
  box.id = 'cw-notice';
  box.setAttribute('aria-label', 'How CouncilWatch is made');
  box.innerHTML =
    '<h2>How this is made</h2>' +
    '<p>CouncilWatch uses AI to transcribe and analyze public meeting video from the City of College Park. AI can make mistakes. Each finding links to the moment in the official recording. Watch it and judge for yourself.</p>' +
    '<p>Findings and headlines are analysis and opinion based on public records. They are not legal findings or accusations of wrongdoing.</p>' +
    '<p>See an error? Email <a href="mailto:mose@mosejames.com?subject=CouncilWatch%20correction%3A%20' +
    encodeURIComponent(location.pathname) + '">mose@mosejames.com</a> with the page link. Corrections are made promptly and noted on the page. <a href="/about/">More about our method</a>.</p>';

  var footer = document.querySelector('footer, .footer');
  if (footer && footer.parentNode) footer.parentNode.insertBefore(box, footer);
  else document.body.appendChild(box);

  // Findings pages also list the city's own documents for their meeting
  // (agenda, packet, minutes, ordinances) from data/meetings.json.
  if (/^\/meetings\/[^\/]+\/[^\/]+\/$/.test(location.pathname)) {
    var src = document.createElement('script');
    src.src = '/assets/sources.js';
    src.defer = true;
    document.head.appendChild(src);
  }
})();
