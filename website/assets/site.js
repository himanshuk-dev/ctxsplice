'use strict';
for (const button of document.querySelectorAll('[data-copy]')) {
  button.addEventListener('click', async () => {
    const target = document.getElementById(button.dataset.copy);
    if (!target) return;
    try {
      await navigator.clipboard.writeText(target.textContent);
      button.textContent = 'Copied';
      document.getElementById('copy-status').textContent = 'Installation commands copied.';
      setTimeout(() => { button.textContent = 'Copy'; }, 2000);
    } catch {
      document.getElementById('copy-status').textContent = 'Copy unavailable. Select the commands and copy them manually.';
    }
  });
}
const toc = document.querySelector('.doc-toc');
if (toc && 'IntersectionObserver' in window) {
  const links = [...toc.querySelectorAll('a')];
  const observer = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      for (const link of links) {
        if (link.hash === '#' + entry.target.id) link.setAttribute('aria-current', 'location');
        else link.removeAttribute('aria-current');
      }
    }
  }, {rootMargin: '-10% 0px -70% 0px'});
  for (const heading of document.querySelectorAll('.doc-content h2[id], .doc-content h3[id]')) observer.observe(heading);
}
