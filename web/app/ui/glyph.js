// @ts-check
// The launcher's glyph for an app or action: a small PNG the hub draws (white on transparent), so no icon font ships.

import { h } from './dom.js';

/** @param {string} name a Material-style icon name from apps.yaml or actions.yaml; unknown names get a generic glyph */
export function glyph(name) {
  const safe = /^[a-z0-9_]{1,40}$/.test(name) ? name : 'apps';
  const img = h('img', {
    class: 'glyph',
    alt: '',
    width: 32,
    height: 32,
    src: `/app/glyphs/${safe}.png?size=64`,
    loading: 'lazy',
  });
  img.addEventListener('error', () => {
    img.hidden = true;
  });
  return img;
}
