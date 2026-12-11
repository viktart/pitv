// @ts-check
// A small "are you sure?" dialog for things that cannot be undone (reboot, shut down, revoke, run a risky action).

import { h } from './dom.js';

/**
 * @param {object} options
 * @param {string} options.title
 * @param {string} options.message
 * @param {string} [options.confirmLabel]
 * @param {boolean} [options.danger] style the confirm button as destructive
 * @returns {Promise<boolean>} true only when the user pressed the confirm button
 */
export function confirmDialog({ title, message, confirmLabel = 'OK', danger = false }) {
  return new Promise((resolve) => {
    let answer = false;
    const ok = h('button', {
      class: `btn ${danger ? 'danger' : 'primary'}`,
      type: 'button',
      onClick: () => ((answer = true), dialog.close()),
    }, confirmLabel);
    const cancel = h('button', { class: 'btn', type: 'button', onClick: () => dialog.close() }, 'Cancel');
    const dialog = h(
      'dialog',
      { class: 'confirm', 'aria-label': title },
      h('h2', {}, title),
      h('p', {}, message),
      h('div', { class: 'row' }, cancel, ok),
    );
    dialog.addEventListener('close', () => {
      dialog.remove();
      resolve(answer); // Escape and the backdrop count as Cancel
    });
    dialog.addEventListener('click', (event) => {
      if (event.target === dialog) dialog.close();
    });
    document.body.append(dialog);
    dialog.showModal();
    cancel.focus(); // the safe choice is the default one
  });
}
