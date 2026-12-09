(function () {
  'use strict';
  document.addEventListener('DOMContentLoaded', function () {
    var filter = document.getElementById('changelist-filter');
    if (!filter || filter.dataset.candidateDrawer) return;

    // Inject overlay element
    var overlay = document.createElement('div');
    overlay.id = 'enter-filter-overlay';
    document.body.appendChild(overlay);

    // Build toggle button
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.id = 'enter-filter-btn';
    btn.innerHTML =
      '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true">' +
      '<line x1="3" y1="6" x2="17" y2="6"/>' +
      '<line x1="6" y1="10" x2="14" y2="10"/>' +
      '<line x1="9" y1="14" x2="11" y2="14"/>' +
      '</svg>';
    btn.setAttribute('aria-label', 'Toggle filters');

    // Insert button before the results table or after the search bar
    var toolbar = document.getElementById('toolbar') ||
                  document.querySelector('#changelist-search') ||
                  document.querySelector('.actions');
    if (toolbar) {
      toolbar.insertAdjacentElement('afterend', btn);
    } else {
      var content = document.getElementById('content');
      if (content) content.insertBefore(btn, content.firstChild);
    }

    function close() { document.body.classList.remove('enter-filter-open'); }

    btn.addEventListener('click', function () {
      document.body.classList.toggle('enter-filter-open');
    });
    overlay.addEventListener('click', close);
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') close();
    });
  });
})();
