// @ts-check
import { compatibility, describeHub } from './core/info.js';

const status = /** @type {HTMLElement} */ (document.getElementById('status'));
const detail = /** @type {HTMLElement} */ (document.getElementById('detail'));

/** @param {'ok' | 'update_client' | 'update_hub'} verdict */
function verdictText(verdict) {
  if (verdict === 'update_client') return 'This page is too old for the hub. Reload it.';
  if (verdict === 'update_hub') return 'The hub is too old for this page. Update the hub.';
  return 'The remote arrives in the next stories.';
}

try {
  const response = await fetch('/api/v1/info', { cache: 'no-store' });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  const info = await response.json();
  status.textContent = describeHub(info);
  detail.textContent = verdictText(compatibility(info));
} catch (error) {
  status.textContent = 'Cannot reach the hub.';
  status.classList.add('bad');
  detail.textContent = String(error);
}
