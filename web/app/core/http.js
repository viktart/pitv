// @ts-check
// HTTP helpers for the hub API. Same-origin only: the browser attaches the HttpOnly session cookie by itself, so
// nothing here reads, stores or sends a token (no Authorization header, no ?token=).

import {
  pairConfirmBody,
  pairStartBody,
  parseActions,
  parseApps,
  parseDevices,
  parseErrorEnvelope,
  parseInfo,
  parsePairConfirm,
  parsePairStart,
  parsePlayOptions,
  parsePlayResult,
  parseSystemStatus,
  playBody,
} from './protocol.js';

/**
 * An error from the hub (`{"error": {code, message, details}}`) or from the connection itself
 * (`disconnected`, `timeout`, `network`).
 */
export class HubError extends Error {
  /**
   * @param {{ code: string, message: string, details?: Record<string, unknown> | null }} body
   * @param {number} [status] HTTP status, when there was one
   * @param {ErrorOptions} [options]
   */
  constructor(body, status = 0, options = undefined) {
    super(body.message, options);
    this.name = 'HubError';
    this.code = body.code;
    this.details = body.details ?? null;
    this.status = status;
  }
}

/** @typedef {(input: string, init?: RequestInit) => Promise<Response>} FetchLike */

export class HubHttp {
  #base;
  #fetch;

  /**
   * @param {{ base?: string, fetch?: FetchLike }} [options]
   *   `base` is empty in the browser (same origin); tests pass a fake `fetch`.
   */
  constructor({ base = '', fetch = (input, init) => globalThis.fetch(input, init) } = {}) {
    this.#base = base;
    this.#fetch = fetch;
  }

  /**
   * @param {string} method
   * @param {string} path
   * @param {unknown} [body]
   * @returns {Promise<any>} parsed JSON, or null for an empty response
   */
  async #call(method, path, body) {
    /** @type {RequestInit} */
    const init = { method, credentials: 'same-origin', cache: 'no-store' };
    if (body !== undefined) {
      init.headers = { 'content-type': 'application/json' };
      init.body = JSON.stringify(body);
    }
    let response;
    try {
      response = await this.#fetch(this.#base + path, init);
    } catch (error) {
      throw new HubError({ code: 'network', message: 'Cannot reach the hub' }, 0, { cause: error });
    }
    const text = await response.text();
    /** @type {unknown} */
    let json = null;
    if (text) {
      try {
        json = JSON.parse(text);
      } catch {
        json = null;
      }
    }
    if (!response.ok) throw new HubError(parseErrorEnvelope(json), response.status);
    return json;
  }

  /** @returns {Promise<import('./protocol.js').HubInfo>} */
  async info() {
    return parseInfo(await this.#call('GET', '/api/v1/info'));
  }

  /** @param {{ deviceName: string }} p */
  async pairStart({ deviceName }) {
    return parsePairStart(await this.#call('POST', '/api/v1/pair/start', pairStartBody({ deviceName })));
  }

  /**
   * Confirms the code. The hub answers with a `Set-Cookie` the browser keeps; the body has no token.
   * @param {{ pairingId: string, code: string }} p
   */
  async pairConfirm({ pairingId, code }) {
    return parsePairConfirm(await this.#call('POST', '/api/v1/pair/confirm', pairConfirmBody({ pairingId, code })));
  }

  /** Cheap authenticated probe used to tell "not paired" from "hub down". Resolves with the HTTP status. */
  async probe() {
    try {
      await this.#call('GET', '/api/v1/state');
      return 200;
    } catch (error) {
      if (error instanceof HubError) return error.status;
      throw error;
    }
  }

  /** @param {Parameters<typeof playBody>[0]} p */
  async play(p) {
    return parsePlayResult(await this.#call('POST', '/api/v1/play', playBody(p)));
  }

  /**
   * The choices to offer for a link, in the order to show them (E13-S10). Callers fall back to the classic three on any failure.
   * @param {string} text
   */
  async playOptions(text) {
    return parsePlayOptions(await this.#call('GET', `/api/v1/play/options?url=${encodeURIComponent(text)}`));
  }

  async apps() {
    return parseApps(await this.#call('GET', '/api/v1/apps'));
  }
  /** @param {string} id */
  async launchApp(id) {
    return await this.#call('POST', `/api/v1/apps/${encodeURIComponent(id)}/launch`);
  }
  /** @param {string} id */
  async closeApp(id) {
    return await this.#call('POST', `/api/v1/apps/${encodeURIComponent(id)}/close`);
  }

  async actions() {
    return parseActions(await this.#call('GET', '/api/v1/actions'));
  }
  /** @param {string} id @param {boolean} [confirm] */
  async runAction(id, confirm = false) {
    return await this.#call('POST', `/api/v1/actions/${encodeURIComponent(id)}/run`, { confirm });
  }

  async devices() {
    return parseDevices(await this.#call('GET', '/api/v1/devices'));
  }
  /** @param {string} id */
  async revokeDevice(id) {
    await this.#call('DELETE', `/api/v1/devices/${encodeURIComponent(id)}`);
  }

  async systemStatus() {
    return parseSystemStatus(await this.#call('GET', '/api/v1/system/status'));
  }
  /** @param {'reboot' | 'shutdown' | 'restart_hub'} op @param {boolean} confirm */
  async systemOp(op, confirm) {
    return await this.#call('POST', `/api/v1/system/${op}`, { confirm });
  }

  /** Forget this browser; with `revoke` the hub also revokes the device. @param {boolean} [revoke] */
  async logout(revoke = false) {
    await this.#call('POST', '/api/v1/session/logout', { revoke });
  }
}
