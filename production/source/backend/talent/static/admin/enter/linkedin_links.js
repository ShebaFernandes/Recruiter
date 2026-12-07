(function () {
  'use strict';

  function prepareLink(link) {
    if (!(link instanceof HTMLAnchorElement)) return;
    var url;
    try {
      url = new URL(link.href);
    } catch (_) {
      return;
    }
    if ((url.protocol === 'https:' || url.protocol === 'http:') &&
        (url.hostname === 'linkedin.com' || url.hostname.endsWith('.linkedin.com'))) {
      link.target = '_blank';
      link.relList.add('noopener', 'noreferrer');
    }
  }

  function prepareAll() {
    document.querySelectorAll('a[href]').forEach(prepareLink);
  }

  prepareAll();
  // Covers links added by admin widgets after the page has loaded.
  document.addEventListener('click', function (event) {
    if (event.target instanceof Element) prepareLink(event.target.closest('a[href]'));
  }, true);
  document.addEventListener('auxclick', function (event) {
    if (event.target instanceof Element) prepareLink(event.target.closest('a[href]'));
  }, true);
}());
