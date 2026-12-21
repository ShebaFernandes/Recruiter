/* Explicitly initiated, one row per CSRF-protected POST; receipt makes retries idempotent. */
(() => {
  const form = document.querySelector('#import-run');
  if (!form) return;
  const status = document.querySelector('#import-status');
  const pause = document.querySelector('#import-pause');
  const start = form.querySelector('[type=submit]');
  let stopped = false;
  let running = false;
  pause?.addEventListener('click', () => {
    stopped = true;
    pause.disabled = true;
    status.textContent = 'Pausing after the current candidate…';
  });
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (running || !start) return;
    running = true;
    stopped = false;
    start.disabled = true;
    pause.hidden = false;
    status.textContent = 'Checking the next candidate and resume…';
    try {
      while (!stopped) {
        const response = await fetch(form.action, {
          method: 'POST', credentials: 'same-origin', body: new FormData(form),
          headers: {'X-CSRFToken': form.querySelector('[name=csrfmiddlewaretoken]').value},
        });
        if (!response.ok) throw new Error('The import paused. Refresh to review results and continue safely.');
        const result = await response.json();
        if (result.error) throw new Error(result.error);
        if (result.done) { window.location.reload(); return; }
        status.textContent = `Row ${result.row}: ${result.detail}`;
      }
      window.location.reload();
    } catch (error) {
      status.textContent = error.message || 'Import paused. Refresh to review results.';
      start.textContent = 'Continue import';
      start.disabled = false;
      pause.hidden = true;
      pause.disabled = false;
      running = false;
    }
  });
})();
