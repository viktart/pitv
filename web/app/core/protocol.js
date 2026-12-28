// @ts-check
// Wire types and parsers for docs/api-protocol.md.
//
// Parsers keep the fields they know and ignore the rest: unknown fields, events and message types must never break
// a client (NFR-MAINT-03). The confirm response is parsed WITHOUT its `token` on purpose: the web client never reads
// one (ADR-015, the session lives in an HttpOnly cookie).

export const API_VERSION = 1;
/** WebSocket close codes the hub uses. */
export const CLOSE_REVOKED = 4401;
export const CLOSE_IDLE = 4408;
export const CLOSE_SLOW_CLIENT = 4429;

/** @typedef {{ id: string, url: string, title: string | null, thumbnail: string | null, source: string | null }} QueueItem */
/**
 * @typedef {object} Playback
 * @property {string} status idle | loading | playing | paused | error
 * @property {QueueItem | null} item
 * @property {number | null} position seconds
 * @property {number | null} duration seconds
 * @property {boolean} paused
 * @property {number} speed
 * @property {boolean} live
 * @property {QueueItem[]} queue
 * @property {{ code: string, message: string } | null} error
 * @property {string} player mpv | page (a video in a web page, E13-S11) | app (the YouTube app's video, E13-S12); an older
 *   hub does not say: mpv
 * @property {Tracks | null} tracks
 * @property {PageInfo | null} page
 * @property {SubtitleStyle | null} subtitle_style null: no subtitles to style
 * @property {AppPlayer | null} app_player only with player `app`
 */
/** @typedef {{ id: string, label: string, lang: string | null, selected: boolean }} Track `id` is opaque: it goes back in select_track */
/** @typedef {{ subtitles: Track[] | null, audio: Track[] | null, quality: Track[] | null, season?: Track[], episode?: Track[] }} Tracks null: the player cannot switch that kind */
/** @typedef {{ size: number, lift: number, background: string, yellow: boolean, delay: number }} SubtitleStyle */
/** @typedef {{ origin: string, top_host: string, fill: boolean, adapter: string | null }} PageInfo */
/** @typedef {{ app: string, artist: string | null, controls: string[] }} AppPlayer the video of the YouTube app (E13-S12) */
/** @typedef {{ address: string, name: string, audio: boolean, paired: boolean, connected: boolean, trusted: boolean }} BluetoothDevice */
/** @typedef {{ available: boolean, scanning: boolean, pairing: string | null, devices: BluetoothDevice[] }} BluetoothState */
/** @typedef {{ start_volume: number | null, max_volume: number, delay_ms: Record<string, number>, volumes: Record<string, number> }} AudioSettings */
/** @typedef {{ level: number, muted: boolean, sink: { id: string, name: string } | null }} Volume */
/** @typedef {{ app: string, app_id: string | null }} Foreground */
/** @typedef {{ set_id: string | null, table_version: number | null, pronto: Record<string, string> | null }} TvIr */
/** @typedef {{ power: string, active_source: boolean, cec_available: boolean, brand: string | null, model: string | null, ir: TvIr | null }} Tv */
/**
 * @typedef {object} Mirroring
 * @property {{ enabled: boolean, active: boolean, client: string | null }} airplay
 * @property {{ active: boolean, device: string | null }} android
 */
/**
 * @typedef {object} HubState
 * @property {Foreground} foreground
 * @property {Playback} playback
 * @property {Volume} volume
 * @property {Tv} tv
 * @property {Mirroring} mirroring
 * @property {number} apps_version
 * @property {number} actions_version
 */
/** @typedef {{ id: string, name: string, version: string | null, api: number }} HubRef */
/** @typedef {{ t: 'hello', hub: HubRef, session: string, device_id: string, state: HubState }} Hello */
/** @typedef {{ code: string, message: string, details: Record<string, unknown> | null }} ErrorBody */
/** @typedef {{ t: 'ack', id: number, ok: boolean, result: unknown, error: ErrorBody | null }} Ack */
/** @typedef {{ t: 'pong', ts: number | null, hub_ts: number | null }} Pong */
/**
 * A hub event. `known` is false for event names this client does not know; `data` is then passed through untouched.
 * @typedef {{ t: 'evt', evt: string, known: boolean, data: any }} HubEvent
 */
/** @typedef {Hello | Ack | Pong | HubEvent} ServerMessage */

/** @typedef {{ id: string, name: string, version: string, api: number, min_client_api: number, tls: boolean, tls_fingerprint: string | null }} HubInfo */
/** @typedef {{ pairing_id: string, expires_in: number, code_length: number }} PairStart */
/** @typedef {{ device_id: string, hub: HubRef }} PairConfirm */
/** @typedef {{ result: string, item_id: string | null, normalized_url: string | null, app: string | null }} PlayResult */
/** @typedef {{ mode: string, app: string | null, title: string | null }} PlayOption mode stays a string: a newer hub may name one this client does not know */
/** @typedef {{ normalized_url: string, kind: string, options: PlayOption[] }} PlayOptions */
/** @typedef {{ id: string, title: string, icon: string, kind: string, running: boolean }} AppEntry */
/** @typedef {{ id: string, title: string, icon: string, confirm: boolean, output: string, group: string | null }} ActionEntry */
/** @typedef {{ id: string, name: string, platform: string, paired_at: number | null, last_seen: number | null, is_self: boolean }} DeviceEntry paired_at and last_seen are epoch milliseconds */

// ------------------------------------------------------------------------------------------------ small helpers

/** @param {unknown} v @returns {v is Record<string, any>} */
export function isObject(v) {
  return typeof v === 'object' && v !== null && !Array.isArray(v);
}
/** @param {unknown} v @param {string} [d] @returns {string} */
const str = (v, d = '') => (typeof v === 'string' ? v : d);
/** @param {unknown} v @returns {string | null} */
const strOrNull = (v) => (typeof v === 'string' ? v : null);
/** @param {unknown} v @returns {number | null} */
const numOrNull = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : null);
/** @param {unknown} v @param {number} d @returns {number} */
const num = (v, d) => numOrNull(v) ?? d;
/** @param {unknown} v @param {boolean} [d] @returns {boolean} */
const bool = (v, d = false) => (typeof v === 'boolean' ? v : d);
/** @param {unknown} v @returns {Record<string, any>} */
const obj = (v) => (isObject(v) ? v : {});
/** @param {unknown} v @returns {any[]} */
const arr = (v) => (Array.isArray(v) ? v : []);

// ------------------------------------------------------------------------------------------------ state parts

/** @param {unknown} v @returns {QueueItem} */
export function parseQueueItem(v) {
  const o = obj(v);
  return {
    id: str(o.id),
    url: str(o.url),
    title: strOrNull(o.title),
    thumbnail: strOrNull(o.thumbnail),
    source: strOrNull(o.source),
  };
}

/** @param {unknown} v @returns {Track[] | null} */
function parseTrackList(v) {
  if (!Array.isArray(v)) return null;
  return v.filter(isObject).map((t) => ({
    id: str(t.id),
    label: str(t.label),
    lang: strOrNull(t.lang),
    selected: bool(t.selected),
  }));
}

/** @param {unknown} v @returns {Tracks | null} */
function parseTracks(v) {
  if (!isObject(v)) return null;
  /** @type {Tracks} */
  const tracks = {
    subtitles: parseTrackList(v.subtitles),
    audio: parseTrackList(v.audio),
    quality: parseTrackList(v.quality),
  };
  // only a series in a web page has these
  const season = parseTrackList(v.season), episode = parseTrackList(v.episode);
  if (season) tracks.season = season;
  if (episode) tracks.episode = episode;
  return tracks;
}

/** @param {unknown} v @returns {SubtitleStyle | null} */
function parseSubtitleStyle(v) {
  if (!isObject(v)) return null;
  return {
    size: num(v.size, 100),
    lift: num(v.lift, 0),
    background: str(v.background, 'default'),
    yellow: bool(v.yellow),
    delay: num(v.delay, 0),
  };
}

/** @param {unknown} v @returns {PageInfo | null} */
function parsePage(v) {
  if (!isObject(v)) return null;
  return { origin: str(v.origin), top_host: str(v.top_host), fill: bool(v.fill), adapter: strOrNull(v.adapter) };
}

/** @param {unknown} v @returns {AppPlayer | null} */
function parseAppPlayer(v) {
  if (!isObject(v)) return null;
  return {
    app: str(v.app),
    artist: strOrNull(v.artist),
    controls: arr(v.controls).filter((c) => typeof c === 'string'),
  };
}

/** @param {unknown} v @returns {Playback} */
export function parsePlayback(v) {
  const o = obj(v);
  const e = o.error;
  return {
    status: str(o.status, 'idle'),
    item: isObject(o.item) ? parseQueueItem(o.item) : null,
    position: numOrNull(o.position),
    duration: numOrNull(o.duration),
    paused: bool(o.paused),
    speed: num(o.speed, 1),
    live: bool(o.live),
    queue: arr(o.queue).map(parseQueueItem),
    error: isObject(e) ? { code: str(e.code), message: str(e.message) } : null,
    player: str(o.player, 'mpv'),
    tracks: parseTracks(o.tracks),
    page: parsePage(o.page),
    subtitle_style: parseSubtitleStyle(o.subtitle_style),
    app_player: parseAppPlayer(o.app_player),
  };
}

/** @param {unknown} v @returns {Volume} */
export function parseVolume(v) {
  const o = obj(v);
  const s = o.sink;
  return {
    level: num(o.level, 0),
    muted: bool(o.muted),
    sink: isObject(s) ? { id: str(s.id), name: str(s.name) } : null,
  };
}

/** @param {unknown} v @returns {Foreground} */
export function parseForeground(v) {
  const o = obj(v);
  return { app: str(o.app, 'unknown'), app_id: strOrNull(o.app_id) };
}

/** @param {unknown} v @returns {Tv} */
export function parseTv(v) {
  const o = obj(v);
  const ir = isObject(o.ir) ? o.ir : null;
  return {
    power: str(o.power, 'unknown'),
    active_source: bool(o.active_source),
    cec_available: bool(o.cec_available),
    brand: strOrNull(o.brand),
    model: strOrNull(o.model),
    ir: ir
      ? {
        set_id: strOrNull(ir.set_id),
        table_version: typeof ir.table_version === 'number' ? ir.table_version : null,
        pronto: isObject(ir.pronto) ? /** @type {Record<string, string>} */ (ir.pronto) : null,
      }
      : null,
  };
}

/** @param {unknown} v @returns {BluetoothState} */
export function parseBluetooth(v) {
  const o = obj(v);
  return {
    available: bool(o.available),
    scanning: bool(o.scanning),
    pairing: strOrNull(o.pairing),
    devices: (Array.isArray(o.devices) ? o.devices : []).filter(isObject).map((d) => ({
      address: str(d.address),
      name: str(d.name),
      audio: d.audio !== false,
      paired: bool(d.paired),
      connected: bool(d.connected),
      trusted: bool(d.trusted),
    })),
  };
}

/** @param {unknown} map @returns {Record<string, number>} */
function numberMap(map) {
  /** @type {Record<string, number>} */
  const out = {};
  if (isObject(map)) { for (const [k, val] of Object.entries(map)) if (typeof val === 'number') out[k] = val; }
  return out;
}

/** @param {unknown} v @returns {AudioSettings} */
export function parseAudioSettings(v) {
  const o = obj(v);
  return {
    start_volume: numOrNull(o.start_volume),
    max_volume: num(o.max_volume, 100),
    delay_ms: numberMap(o.delay_ms),
    volumes: numberMap(o.volumes),
  };
}

/** @param {unknown} v @returns {Mirroring} */
export function parseMirroring(v) {
  const o = obj(v);
  const a = obj(o.airplay);
  const d = obj(o.android);
  return {
    airplay: { enabled: bool(a.enabled), active: bool(a.active), client: strOrNull(a.client) },
    android: { active: bool(d.active), device: strOrNull(d.device) },
  };
}

/** @param {unknown} v @returns {HubState} */
export function parseState(v) {
  const o = obj(v);
  return {
    foreground: parseForeground(o.foreground),
    playback: parsePlayback(o.playback),
    volume: parseVolume(o.volume),
    tv: parseTv(o.tv),
    mirroring: parseMirroring(o.mirroring),
    apps_version: num(o.apps_version, 0),
    actions_version: num(o.actions_version, 0),
  };
}

/** @param {unknown} v @returns {HubRef} */
export function parseHubRef(v) {
  const o = obj(v);
  return { id: str(o.id), name: str(o.name), version: strOrNull(o.version), api: num(o.api, 0) };
}

/** @param {unknown} v @returns {ErrorBody | null} */
function errorBodyOrNull(v) {
  if (!isObject(v)) return null;
  return { code: str(v.code, 'internal'), message: str(v.message), details: isObject(v.details) ? v.details : null };
}

/** The `{"error": {…}}` envelope of an HTTP error. @param {unknown} v @returns {ErrorBody} */
export function parseErrorEnvelope(v) {
  return errorBodyOrNull(obj(v).error) ??
    { code: 'internal', message: 'Unexpected response from the hub', details: null };
}

// ------------------------------------------------------------------------------------------------ events

/** @type {Record<string, (data: unknown) => any>} */
const EVENT_PARSERS = {
  playback: parsePlayback,
  volume: parseVolume,
  foreground: parseForeground,
  tv: parseTv,
  mirroring: parseMirroring,
  bluetooth: parseBluetooth,
  audio_settings: parseAudioSettings,
  apps_changed: (d) => ({ apps_version: num(obj(d).apps_version, 0) }),
  actions_changed: (d) => ({ actions_version: num(obj(d).actions_version, 0) }),
  action_finished: (d) => {
    const o = obj(d);
    return {
      run_id: str(o.run_id),
      id: str(o.id),
      exit_code: numOrNull(o.exit_code),
      duration_ms: numOrNull(o.duration_ms),
      output_tail: strOrNull(o.output_tail),
    };
  },
  toast: (d) => ({ level: str(obj(d).level, 'info'), message: str(obj(d).message) }),
  device_revoked: (d) => ({ device_id: str(obj(d).device_id) }),
};

/**
 * Decode one text frame from the hub. Returns null for anything that is not a known message type
 * (invalid JSON, a new message type from a newer hub, …): clients skip those.
 * @param {string} text
 * @returns {ServerMessage | null}
 */
export function parseServerMessage(text) {
  let o;
  try {
    o = JSON.parse(text);
  } catch {
    return null;
  }
  if (!isObject(o)) return null;
  switch (o.t) {
    case 'hello':
      return {
        t: 'hello',
        hub: parseHubRef(o.hub),
        session: str(o.session),
        device_id: str(o.device_id),
        state: parseState(o.state),
      };
    case 'ack':
      return {
        t: 'ack',
        id: num(o.id, -1),
        ok: o.ok === true,
        result: o.result ?? null,
        error: errorBodyOrNull(o.error),
      };
    case 'pong':
      return { t: 'pong', ts: numOrNull(o.ts), hub_ts: numOrNull(o.hub_ts) };
    case 'evt': {
      const name = str(o.evt);
      const parser = Object.hasOwn(EVENT_PARSERS, name) ? EVENT_PARSERS[name] : null;
      return { t: 'evt', evt: name, known: parser !== null, data: parser ? parser(o.data) : (o.data ?? null) };
    }
    default:
      return null;
  }
}

// ------------------------------------------------------------------------------------------------ HTTP responses

/** @param {unknown} v @returns {HubInfo} */
export function parseInfo(v) {
  const o = obj(v);
  return {
    id: str(o.id),
    name: str(o.name),
    version: str(o.version),
    api: num(o.api, 0),
    min_client_api: num(o.min_client_api, 1),
    tls: bool(o.tls),
    tls_fingerprint: strOrNull(o.tls_fingerprint),
  };
}

/** @param {unknown} v @returns {PairStart} */
export function parsePairStart(v) {
  const o = obj(v);
  return { pairing_id: str(o.pairing_id), expires_in: num(o.expires_in, 0), code_length: num(o.code_length, 6) };
}

/** Deliberately drops any `token`: the session is in the cookie. @param {unknown} v @returns {PairConfirm} */
export function parsePairConfirm(v) {
  const o = obj(v);
  return { device_id: str(o.device_id), hub: parseHubRef(o.hub) };
}

/** @param {unknown} v @returns {PlayResult} */
export function parsePlayResult(v) {
  const o = obj(v);
  return {
    result: str(o.result),
    item_id: strOrNull(o.item_id),
    normalized_url: strOrNull(o.normalized_url),
    app: strOrNull(o.app),
  };
}

/** @param {unknown} v @returns {PlayOptions} */
export function parsePlayOptions(v) {
  const o = obj(v);
  return {
    normalized_url: str(o.normalized_url),
    kind: str(o.kind),
    options: arr(o.options).map((x) => ({
      mode: str(obj(x).mode),
      app: strOrNull(obj(x).app),
      title: strOrNull(obj(x).title),
    })),
  };
}

/** @param {unknown} v @returns {AppEntry[]} */
export function parseApps(v) {
  return arr(obj(v).apps).map((a) => ({
    id: str(obj(a).id),
    title: str(obj(a).title),
    icon: str(obj(a).icon),
    kind: str(obj(a).kind),
    running: bool(obj(a).running),
  }));
}

/** @param {unknown} v @returns {ActionEntry[]} */
export function parseActions(v) {
  return arr(obj(v).actions).map((a) => ({
    id: str(obj(a).id),
    title: str(obj(a).title),
    icon: str(obj(a).icon),
    confirm: bool(obj(a).confirm),
    output: str(obj(a).output, 'none'),
    group: strOrNull(obj(a).group),
  }));
}

/** @param {unknown} v @returns {DeviceEntry[]} */
export function parseDevices(v) {
  return arr(obj(v).devices).map((d) => ({
    id: str(obj(d).id),
    name: str(obj(d).name),
    platform: str(obj(d).platform, 'other'),
    paired_at: numOrNull(obj(d).paired_at),
    last_seen: numOrNull(obj(d).last_seen),
    is_self: bool(obj(d).is_self),
  }));
}

/** System status is a loose bag of numbers and strings (api-protocol.md §3.4); keep it as the hub sent it. */
/** @param {unknown} v @returns {Record<string, any>} */
export function parseSystemStatus(v) {
  return obj(v);
}

// ------------------------------------------------------------------------------------------------ outgoing messages

/** @param {number} id @param {string} cmd @param {Record<string, unknown>} [args] */
export function encodeCmd(id, cmd, args = {}) {
  return JSON.stringify({ t: 'cmd', id, cmd, args });
}
/** @param {number} ts */
export const encodePing = (ts) => JSON.stringify({ t: 'ping', ts });
/** @param {number} dx @param {number} dy */
export const encodeMove = (dx, dy) => JSON.stringify({ t: 'm', dx, dy });
/** @param {number} dx @param {number} dy */
export const encodeScroll = (dx, dy) => JSON.stringify({ t: 's', dx, dy });
/** @param {'left' | 'right' | 'middle'} b @param {'down' | 'up' | 'click' | 'double'} a */
export const encodeButton = (b, a) => JSON.stringify({ t: 'b', b, a });

/** Request bodies. Plain objects: the HTTP helper serializes them. */

/** @param {{ deviceName: string, clientApi?: number }} p */
export function pairStartBody({ deviceName, clientApi = API_VERSION }) {
  return { device_name: deviceName, platform: 'web', client_api: clientApi };
}

/** Asks for a cookie session: the token never appears in the response body. @param {{ pairingId: string, code: string }} p */
export function pairConfirmBody({ pairingId, code }) {
  return { pairing_id: pairingId, code, session: 'cookie' };
}

/**
 * @param {{ url: string, mode?: string | null, sponsorblock?: boolean | null, start?: number | null, source?: string, app?: string | null }} p
 */
export function playBody({ url, mode = null, sponsorblock = null, start = null, source = 'web', app = null }) {
  return app === null ? { url, mode, sponsorblock, start, source } : { url, mode, sponsorblock, start, source, app };
}
