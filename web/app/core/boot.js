// @ts-check
// What the page shows first: decided from /info and one authenticated probe, with no DOM involved.

import { compatibility } from './info.js';

/**
 * @typedef {{ screen: 'main' | 'pairing', info: import('./protocol.js').HubInfo }
 *   | { screen: 'blocked', reason: 'unreachable' | 'update_client' | 'update_hub' | 'forbidden', info: import('./protocol.js').HubInfo | null }} BootDecision
 */

/**
 * @param {{ info: () => Promise<import('./protocol.js').HubInfo>, probe: () => Promise<number> }} http
 * @returns {Promise<BootDecision>}
 */
export async function bootDecision(http) {
  /** @type {import('./protocol.js').HubInfo} */
  let info;
  try {
    info = await http.info();
  } catch {
    return { screen: 'blocked', reason: 'unreachable', info: null };
  }
  const verdict = compatibility(info);
  if (verdict !== 'ok') return { screen: 'blocked', reason: verdict, info };
  const status = await http.probe();
  if (status === 200) return { screen: 'main', info };
  if (status === 401) return { screen: 'pairing', info };
  if (status === 403) return { screen: 'blocked', reason: 'forbidden', info };
  return { screen: 'blocked', reason: 'unreachable', info };
}
