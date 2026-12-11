// The Cloudflare site tag is a public identifier, not an account credential.
(() => {
  'use strict';
  const prefix = '/career-timeline/';
  const relative = location.pathname.startsWith(prefix) ? location.pathname.slice(prefix.length) : null;
  if (location.protocol !== 'https:' || location.hostname !== 'kyttmacmanus.github.io' || !['', 'index.html'].includes(relative)) return;
  if (navigator.webdriver || navigator.doNotTrack === '1' || window.doNotTrack === '1' || navigator.globalPrivacyControl === true || new URLSearchParams(location.search).get('analytics') === 'off') return;
  if (document.getElementById('career-cloudflare-beacon')) return;
  const beacon = document.createElement('script');
  beacon.id = 'career-cloudflare-beacon';
  beacon.type = 'module';
  beacon.src = 'https://static.cloudflareinsights.com/beacon.min.js';
  beacon.referrerPolicy = 'origin';
  beacon.setAttribute('data-cf-beacon', JSON.stringify({token: '007b6c670f084ff98899a883aaeab84b', spa: false}));
  document.head.append(beacon);
})();
