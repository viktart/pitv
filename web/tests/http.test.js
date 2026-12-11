import { HubError, HubHttp } from '../app/core/http.js';
import { assert, assertEquals, assertRejectsWith } from './helpers.js';

/** A fetch that records requests and answers from a queue of [status, body] pairs. */
function fakeFetch(...answers) {
  const calls = [];
  const fetch = (url, init = {}) => {
    calls.push({ url, init });
    const [status, body] = answers.length ? answers.shift() : [200, {}];
    const text = body === undefined ? '' : typeof body === 'string' ? body : JSON.stringify(body);
    return Promise.resolve(new Response(status === 204 ? null : text, { status }));
  };
  return { fetch, calls };
}

Deno.test('info is a plain same-origin GET', async () => {
  const { fetch, calls } = fakeFetch([200, {
    id: 'h',
    name: 'Pi TV',
    version: '0.1.0',
    api: 1,
    min_client_api: 1,
    tls: false,
  }]);
  const info = await new HubHttp({ fetch }).info();
  assertEquals(info.name, 'Pi TV');
  assertEquals(calls[0].url, '/api/v1/info');
  assertEquals(calls[0].init, { method: 'GET', credentials: 'same-origin', cache: 'no-store' });
});

Deno.test('pairing asks for a cookie session and never exposes a token', async () => {
  const { fetch, calls } = fakeFetch(
    [200, { pairing_id: 'p_1', expires_in: 120, code_length: 6 }],
    [200, { device_id: 'd_1', token: 'SHOULD-NEVER-BE-READ', hub: { id: 'h', name: 'Pi TV', api: 1 } }],
  );
  const http = new HubHttp({ fetch });
  const start = await http.pairStart({ deviceName: 'iPhone · Safari' });
  assertEquals(JSON.parse(calls[0].init.body), { device_name: 'iPhone · Safari', platform: 'web', client_api: 1 });
  assertEquals(start.pairing_id, 'p_1');
  const done = await http.pairConfirm({ pairingId: 'p_1', code: '482913' });
  assertEquals(JSON.parse(calls[1].init.body), { pairing_id: 'p_1', code: '482913', session: 'cookie' });
  assertEquals(calls[1].init.headers, { 'content-type': 'application/json' });
  assertEquals(Object.keys(done).sort(), ['device_id', 'hub']);
  assert(!JSON.stringify(done).includes('NEVER'));
});

Deno.test('no request carries an Authorization header or a token in its URL', async () => {
  const { fetch, calls } = fakeFetch();
  const http = new HubHttp({ fetch });
  await http.info();
  await http.pairStart({ deviceName: 'x' });
  await http.pairConfirm({ pairingId: 'p', code: '1' });
  await http.probe();
  await http.play({ url: 'https://youtu.be/x' });
  await http.apps();
  await http.launchApp('netflix');
  await http.closeApp('netflix');
  await http.actions();
  await http.runAction('update-ytdlp', true);
  await http.devices();
  await http.revokeDevice('d_9');
  await http.systemStatus();
  await http.systemOp('restart_hub', true);
  await http.logout(true);
  assertEquals(calls.length, 15);
  for (const { url, init } of calls) {
    assert(!/token/i.test(url), url);
    assertEquals(init.credentials, 'same-origin', url);
    const names = Object.keys(init.headers ?? {}).map((n) => n.toLowerCase());
    assert(!names.includes('authorization') && !names.includes('cookie'), url);
  }
});

Deno.test('paths and bodies follow the API', async () => {
  const { fetch, calls } = fakeFetch();
  const http = new HubHttp({ fetch, base: 'http://pitv.local:8765' });
  await http.launchApp('my app/1');
  await http.runAction('act', false);
  await http.revokeDevice('d_1');
  await http.systemOp('reboot', true);
  await http.logout(true);
  await http.play({ url: 'https://youtu.be/x', mode: 'queue' });
  const [launch, run, revoke, op, logout, play] = calls;
  assertEquals([launch.url, launch.init.method], ['http://pitv.local:8765/api/v1/apps/my%20app%2F1/launch', 'POST']);
  assertEquals([run.url, JSON.parse(run.init.body)], ['http://pitv.local:8765/api/v1/actions/act/run', {
    confirm: false,
  }]);
  assertEquals([revoke.url, revoke.init.method], ['http://pitv.local:8765/api/v1/devices/d_1', 'DELETE']);
  assertEquals([op.url, JSON.parse(op.init.body)], ['http://pitv.local:8765/api/v1/system/reboot', { confirm: true }]);
  assertEquals([logout.url, JSON.parse(logout.init.body)], ['http://pitv.local:8765/api/v1/session/logout', {
    revoke: true,
  }]);
  assertEquals(JSON.parse(play.init.body).source, 'web');
  assertEquals(JSON.parse(play.init.body).mode, 'queue');
});

Deno.test('hub errors become HubError with the code, details and status', async () => {
  const { fetch } = fakeFetch(
    [400, { error: { code: 'invalid_code', message: 'Wrong code', details: { attempts_left: 3 } } }],
    [403, {
      error: { code: 'forbidden_source', message: 'Cross-origin request refused', details: { reason: 'origin' } },
    }],
  );
  const http = new HubHttp({ fetch });
  const bad = await assertRejectsWith(http.pairConfirm({ pairingId: 'p', code: '0' }), 'invalid_code');
  assertEquals([bad.status, bad.details, bad.message], [400, { attempts_left: 3 }, 'Wrong code']);
  assert(bad instanceof HubError);
  const origin = await assertRejectsWith(http.apps(), 'forbidden_source');
  assertEquals(origin.details, { reason: 'origin' });
});

Deno.test('a response that is not the error envelope still fails cleanly', async () => {
  const { fetch } = fakeFetch([502, '<html>Bad gateway</html>'], [500, '']);
  const http = new HubHttp({ fetch });
  assertEquals((await assertRejectsWith(http.apps(), 'internal')).status, 502);
  assertEquals((await assertRejectsWith(http.apps(), 'internal')).status, 500);
});

Deno.test('a network failure is a HubError with code network and the original cause', async () => {
  const boom = new TypeError('Failed to fetch');
  const http = new HubHttp({ fetch: () => Promise.reject(boom) });
  const error = await assertRejectsWith(http.info(), 'network');
  assertEquals([error.status, error.cause === boom], [0, true]);
});

Deno.test('probe resolves with the HTTP status and never throws on network errors', async () => {
  const { fetch } = fakeFetch([200, {}], [401, { error: { code: 'unauthorized', message: 'no' } }], [403, {
    error: { code: 'forbidden_source', message: 'no' },
  }]);
  const http = new HubHttp({ fetch });
  assertEquals([await http.probe(), await http.probe(), await http.probe()], [200, 401, 403]);
  assertEquals(await new HubHttp({ fetch: () => Promise.reject(new TypeError('x')) }).probe(), 0);
});

Deno.test('empty 204 responses resolve', async () => {
  const { fetch } = fakeFetch([204]);
  await new HubHttp({ fetch }).logout(false);
});
