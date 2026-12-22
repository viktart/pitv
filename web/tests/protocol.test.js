// The parsers must decode every shared fixture (protocol/fixtures, read straight from the repo) and the builders
// must produce what the fixtures contain. Unknown fields and events are ignored.
import {
  encodeButton,
  encodeCmd,
  encodeMove,
  encodePing,
  encodeScroll,
  pairConfirmBody,
  pairStartBody,
  parseActions,
  parseApps,
  parseBluetooth,
  parseDevices,
  parseErrorEnvelope,
  parseInfo,
  parsePairConfirm,
  parsePairStart,
  parsePlayOptions,
  parsePlayResult,
  parseServerMessage,
  parseSystemStatus,
  playBody,
} from '../app/core/protocol.js';
import { assert, assertEquals, stripNull } from './helpers.js';

const DIR = new URL('../../protocol/fixtures/', import.meta.url);
const read = (name) => Deno.readTextFileSync(new URL(name, DIR));
const INDEX = JSON.parse(read('index.json')).fixtures;

/** Native-only request fixtures: the web client never builds these. */
const NATIVE_REQUESTS = ['pair_start_request.json', 'pair_confirm_request.json'];

Deno.test('every fixture decodes through the web client parsers or is a native-only request', () => {
  const handled = [];
  for (const [file, { kind }] of Object.entries(INDEX)) {
    const text = read(file);
    const raw = JSON.parse(text);
    switch (kind) {
      case 'http.info': {
        const v = parseInfo(raw);
        assertEquals([v.id, v.name, v.version, v.api, v.min_client_api], [
          raw.id,
          raw.name,
          raw.version,
          raw.api,
          raw.min_client_api,
        ], file);
        break;
      }
      case 'http.pair_start.response': {
        const v = parsePairStart(raw);
        assertEquals([v.pairing_id, v.expires_in], [raw.pairing_id, raw.expires_in], file);
        break;
      }
      case 'http.pair_confirm.response': {
        const v = parsePairConfirm(raw);
        assertEquals(Object.keys(v).sort(), ['device_id', 'hub'], `${file}: no token field, ever`);
        assertEquals([v.device_id, v.hub.id, v.hub.name, v.hub.api], [
          raw.device_id,
          raw.hub.id,
          raw.hub.name,
          raw.hub.api,
        ], file);
        break;
      }
      case 'http.play.response': {
        const v = parsePlayResult(raw);
        assertEquals([v.result, v.item_id, v.app], [raw.result, raw.item_id ?? null, raw.app ?? null], file);
        break;
      }
      case 'http.play_options': {
        const v = parsePlayOptions(raw);
        assertEquals([v.normalized_url, v.kind], [raw.normalized_url, raw.kind], file);
        assertEquals(
          v.options.map((o) => [o.mode, o.app, o.title]),
          raw.options.map((o) => [o.mode, o.app ?? null, o.title ?? null]),
          file,
        );
        break;
      }
      case 'http.apps.response': {
        assertEquals(parseApps(raw).map((a) => a.id), raw.apps.map((a) => a.id), file);
        break;
      }
      case 'http.actions.response': {
        assertEquals(parseActions(raw).map((a) => a.id), raw.actions.map((a) => a.id), file);
        break;
      }
      case 'http.devices.response': {
        const v = parseDevices(raw);
        assertEquals(v.map((d) => d.id), raw.devices.map((d) => d.id), file);
        assertEquals(
          v.map((d) => [d.paired_at, d.last_seen]),
          raw.devices.map((d) => [d.paired_at ?? null, d.last_seen ?? null]),
          `${file}: times are epoch milliseconds`,
        );
        assertEquals(v.map((d) => d.is_self), raw.devices.map((d) => d.is_self === true), file);
        break;
      }
      case 'http.bluetooth':
        assertEquals(parseBluetooth(raw), raw, file);
        break;
      case 'http.system_status':
        assertEquals(parseSystemStatus(raw), raw, file);
        break;
      case 'http.error': {
        const v = parseErrorEnvelope(raw);
        assertEquals(
          [v.code, v.message, v.details],
          [raw.error.code, raw.error.message, raw.error.details ?? null],
          file,
        );
        break;
      }
      case 'http.pair_start.request':
        if (NATIVE_REQUESTS.includes(file)) break;
        assertEquals(pairStartBody({ deviceName: raw.device_name, clientApi: raw.client_api }), raw, file);
        break;
      case 'http.pair_confirm.request':
        if (NATIVE_REQUESTS.includes(file)) break;
        assertEquals(pairConfirmBody({ pairingId: raw.pairing_id, code: raw.code }), raw, file);
        break;
      case 'http.play.request':
        assertEquals(
          stripNull(
            playBody({
              url: raw.url,
              mode: raw.mode,
              sponsorblock: raw.sponsorblock,
              start: raw.start,
              source: raw.source,
              app: raw.app,
            }),
          ),
          stripNull(raw),
          file,
        );
        break;
      case 'ws.hello': {
        const m = parseServerMessage(text);
        assertEquals(m?.t, 'hello', file);
        assertEquals([m.hub.id, m.hub.name, m.session, m.device_id], [
          raw.hub.id,
          raw.hub.name,
          raw.session,
          raw.device_id,
        ], file);
        assertEquals(m.state.playback.status, raw.state.playback.status, file);
        assertEquals(m.state.volume.level, raw.state.volume.level, file);
        assertEquals(m.state.foreground.app, raw.state.foreground.app, file);
        assertEquals(m.state.apps_version, raw.state.apps_version, file);
        break;
      }
      case 'ws.evt': {
        const m = parseServerMessage(text);
        assertEquals([m?.t, m?.evt, m?.known], ['evt', raw.evt, true], `${file}: a fixture event must be a known one`);
        for (
          const key of [
            'status',
            'level',
            'app',
            'message',
            'device_id',
            'run_id',
            'apps_version',
            'actions_version',
            'power',
          ]
        ) {
          if (key in raw.data) assertEquals(m.data[key], raw.data[key], `${file} ${key}`);
        }
        // the menus of E13-S11 come through whole (a lenient fixture carries fields the parsers drop)
        if (raw.evt === 'playback' && !file.includes('unknown_fields')) {
          for (const key of ['player', 'tracks', 'page']) {
            if (raw.data[key] !== undefined) assertEquals(m.data[key], raw.data[key], `${file} ${key}`);
          }
        }
        break;
      }
      case 'ws.ack': {
        const m = parseServerMessage(text);
        assertEquals([m?.t, m?.id, m?.ok], ['ack', raw.id, raw.ok], file);
        assertEquals(m.error?.code, raw.error?.code, file);
        break;
      }
      case 'ws.pong': {
        const m = parseServerMessage(text);
        assertEquals([m?.t, m?.ts, m?.hub_ts], ['pong', raw.ts, raw.hub_ts], file);
        break;
      }
      case 'ws.client.ping':
        assertEquals(JSON.parse(encodePing(raw.ts)), raw, file);
        break;
      case 'ws.client.cmd':
        assertEquals(JSON.parse(encodeCmd(raw.id, raw.cmd, raw.args)), raw, file);
        break;
      case 'ws.client.pointer': {
        const frame = raw.t === 'm'
          ? encodeMove(raw.dx, raw.dy)
          : raw.t === 's'
          ? encodeScroll(raw.dx, raw.dy)
          : encodeButton(raw.b, raw.a);
        assertEquals(JSON.parse(frame), raw, file);
        break;
      }
      default:
        throw new Error(`${file}: unknown fixture kind ${kind}: teach the web client parsers about it`);
    }
    handled.push(file);
  }
  assertEquals(handled.length, Object.keys(INDEX).length);
  assert(handled.length >= 50, `only ${handled.length} fixtures`);
});

Deno.test('every fixture file is in the index', () => {
  const onDisk = [...Deno.readDirSync(DIR)].map((e) => e.name).filter((n) => n.endsWith('.json') && n !== 'index.json');
  assertEquals(onDisk.sort(), Object.keys(INDEX).sort());
});

Deno.test('the cookie confirm response has no token and a native one is parsed without it', () => {
  const cookie = parsePairConfirm(JSON.parse(read('pair_confirm_cookie_response.json')));
  const native = parsePairConfirm(JSON.parse(read('pair_confirm_response.json')));
  assertEquals('token' in cookie, false);
  assertEquals('token' in native, false);
  assertEquals(pairConfirmBody({ pairingId: 'p', code: '1' }).session, 'cookie');
  assertEquals(pairStartBody({ deviceName: 'x' }).platform, 'web');
});

Deno.test('unknown fields are ignored and unknown events are passed through', () => {
  const hello = parseServerMessage(read('hello_unknown_fields.json'));
  assertEquals(hello?.t, 'hello');
  const future = parseServerMessage('{"t":"evt","evt":"hologram","data":{"x":1}}');
  assertEquals([future?.evt, future?.known, future?.data], ['hologram', false, { x: 1 }]);
  const known = parseServerMessage('{"t":"evt","evt":"volume","data":{"level":7,"muted":true,"extra":1}}');
  assertEquals(known?.data, { level: 7, muted: true, sink: null });
});

Deno.test('frames that are not messages are skipped, not thrown', () => {
  for (const junk of ['', 'not json', '[]', '42', 'null', '{"t":"from_the_future"}', '{"no_t":1}']) {
    assertEquals(parseServerMessage(junk), null, junk);
  }
});

Deno.test('missing parts of a snapshot get safe defaults', () => {
  const hello = parseServerMessage('{"t":"hello","hub":{},"state":{}}');
  assertEquals(hello?.state.playback.status, 'idle');
  assertEquals(hello?.state.playback.queue, []);
  assertEquals(hello?.state.volume, { level: 0, muted: false, sink: null });
  assertEquals(hello?.state.foreground, { app: 'unknown', app_id: null });
});
