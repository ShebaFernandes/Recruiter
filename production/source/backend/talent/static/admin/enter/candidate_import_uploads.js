(() => {
  const form = document.querySelector('#resume-bulk-upload');
  if (!form) return;
  const input = document.querySelector('#bulk-resumes');
  const status = document.querySelector('#upload-status');
  const results = document.querySelector('#upload-results');
  const review = document.querySelector('#upload-review');
  const button = form.querySelector('button[type=submit]');
  let batch = null;
  let busy = false;
  const csrf = form.querySelector('[name=csrfmiddlewaretoken]').value;
  const staffUrl = (url) => {
    const resolved = new URL(url, window.location.href);
    if (resolved.origin !== window.location.origin) throw new Error('Unexpected upload destination.');
    return resolved.href;
  };
  async function post(url, body) {
    const response = await fetch(staffUrl(url), {
      method: 'POST', credentials: 'same-origin', body,
      headers: {'X-CSRFToken': csrf},
    });
    let result;
    try { result = await response.json(); } catch { throw new Error('Upload paused. Please try again.'); }
    if (!response.ok || result.error) throw new Error(result.error || 'Upload failed. Please try again.');
    return result;
  }
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (busy) return;
    const files = Array.from(input.files);
    if (!files.length || files.length > 25 || files.reduce((sum, file) => sum + file.size, 0) > 50 * 1024 * 1024) {
      status.textContent = 'Choose 1–25 resumes, with a maximum of 50 MB total.'; return;
    }
    busy = true; button.disabled = true; results.replaceChildren();
    try {
      if (!batch) batch = await post(form.action, new FormData());
      for (const [index, file] of files.entries()) {
        status.textContent = `Checking resume ${index + 1} of ${files.length}…`;
        const item = document.createElement('li');
        try {
          if (file.size > 5 * 1024 * 1024 || !/\.(pdf|docx)$/i.test(file.name)) {
            throw new Error('Choose a PDF/DOCX file no larger than 5 MB.');
          }
          const body = new FormData(); body.append('resume', file);
          await post(batch.upload_url, body);
          item.textContent = `${file.name}: ready for review`;
        } catch (error) { item.textContent = `${file.name}: ${error.message}`; }
        results.append(item);
      }
      status.textContent = 'Checks finished. Review the detected details and duplicate emails before importing.';
      review.href = staffUrl(batch.preview_url); review.hidden = false;
    } catch (error) { status.textContent = error.message; }
    finally { busy = false; button.disabled = false; }
  });
})();
