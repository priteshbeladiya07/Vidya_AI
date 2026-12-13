document.querySelector('#print-sheet')?.addEventListener('click', () => window.print());
window.addEventListener('storage', event => {
  if (event.key === 'vidya-account-change') location.replace('/');
});
window.addEventListener('pageshow', event => {
  if (event.persisted) location.reload();
});
