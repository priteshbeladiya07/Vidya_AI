const form = document.querySelector('form[data-mode]');
document.querySelector('#show-password')?.addEventListener('change', event => {
  for (const input of form.querySelectorAll('[name=password],[name=confirmation]')) {
    input.type = event.target.checked ? 'text' : 'password';
  }
});

form?.addEventListener('submit', async event => {
  event.preventDefault();
  const submit = form.querySelector('button');
  const alert = form.querySelector('[role=alert]');
  if (submit.disabled) return;
  alert.hidden = true;
  submit.disabled = true;
  try {
    const response = await fetch('/api/auth/' + form.dataset.mode, {
      method:'POST',
      headers:{'Content-Type':'application/json', 'X-Vidya-Scope':form.dataset.scope},
      body:JSON.stringify(Object.fromEntries(new FormData(form))),
    });
    const result = await response.json();
    if (!response.ok || !result.signedIn) {
      alert.textContent = result.error || 'Try again in a moment.';
      alert.hidden = false;
      return;
    }
    form.reset();
    try { localStorage.setItem('vidya-account-change', crypto.randomUUID()); } catch {}
    location.replace('/#overview');
  } catch {
    alert.textContent = 'Could not reach Vidya. Check your connection and try again.';
    alert.hidden = false;
  } finally {
    submit.disabled = false;
  }
});

window.addEventListener('pageshow', event => {
  if (event.persisted) location.reload();
});
