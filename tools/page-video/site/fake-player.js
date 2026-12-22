// A player with its own Voice and Quality menus, which exist only while open (the `pitv-test` adapter, E13-S11).
// The choice is kept on <video> data attributes so that a test can read it.
const video = document.querySelector('video');
const menu = document.getElementById('menu');
const menus = { audio: ['Studio One', 'Original'], quality: ['360p', '720p', '1080p'] };
const chosen = { audio: 'Studio One', quality: '720p' };
let open = null;

function draw() {
  menu.textContent = '';
  if (!open) return;
  const list = document.createElement('ul');
  list.dataset.menu = open;
  for (const label of menus[open]) {
    const item = document.createElement('li');
    item.textContent = label;
    item.setAttribute('aria-checked', String(chosen[open] === label));
    const kind = open;
    item.addEventListener('click', () => {
      chosen[kind] = label;
      video.dataset[kind] = label;
      open = null;
      draw();
    });
    list.append(item);
  }
  menu.append(list);
}

for (const button of document.querySelectorAll('[data-open]')) {
  button.addEventListener('click', () => {
    open = open === button.dataset.open ? null : button.dataset.open;
    draw();
  });
}

// ?autoplay (the real-device tests, which cannot click the TV): muted, so that the browser allows it, and looping.
if (location.search === '?autoplay') {
  video.muted = true;
  video.loop = true;
  video.play();
}
