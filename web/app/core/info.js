// @ts-check
// Hub identity from GET /api/v1/info (docs/api-protocol.md §2). The full client arrives in E15-S04.

/** Highest protocol version this client understands. */
export const CLIENT_API = 1;

/**
 * @typedef {object} HubInfo
 * @property {string} id
 * @property {string} name
 * @property {string} version
 * @property {number} api
 * @property {number} min_client_api
 * @property {boolean} [tls]
 */

/**
 * Compare the hub's supported API range with this client's.
 * @param {HubInfo} info
 * @param {number} [clientApi]
 * @returns {'ok' | 'update_client' | 'update_hub'}
 */
export function compatibility(info, clientApi = CLIENT_API) {
  if (clientApi < info.min_client_api) return 'update_client';
  if (clientApi > info.api) return 'update_hub';
  return 'ok';
}

/**
 * One line for the page header.
 * @param {HubInfo} info
 * @returns {string}
 */
export function describeHub(info) {
  return `${info.name} · hub ${info.version} · API ${info.api}`;
}
