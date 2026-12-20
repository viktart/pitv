// Contract test against a live fake hub (tools/test-web-contract.sh sets PITV_CONTRACT_HOST and PITV_PAIRING_CMD).
// Pairs like a browser (cookie session), connects HubClient through a transport that sends the cookie and the Origin
// the way a browser does, sends `play` and expects `evt playback`.
import { HubClient } from '../app/core/client.js';
import { HubHttp } from '../app/core/http.js';
import { shareChoices } from '../app/core/links.js';
import { assert, assertEquals } from './helpers.js';

const host = Deno.env.get('PITV_CONTRACT_HOST');

Deno.test({
  name: 'contract: cookie pairing, connect, play, playback event, logout',
  ignore: !host,
  async fn() {
    const origin = `http://${host}`;
    const plain = new HubHttp({ base: origin });
    const info = await plain.info();
    assertEquals(info.api, 1);

    const start = await plain.pairStart({ deviceName: 'Contract test (web)' });
    const out = new Deno.Command('sh', {
      args: ['-c', Deno.env.get('PITV_PAIRING_CMD') ?? ''],
      stdout: 'piped',
      stderr: 'piped',
    });
    const text = new TextDecoder().decode((await out.output()).stdout);
    const code = /code (\d{6})/.exec(text)?.[1];
    assert(code, `no pairing code in: ${text}`);

    // What a browser does for us: keep the HttpOnly cookie and send it, with the page's Origin, on every request.
    let cookie = '';
    const browserFetch = async (url, init = {}) => {
      const headers = { ...(init.headers ?? {}), origin };
      if (cookie) headers.cookie = cookie;
      const response = await fetch(url, { ...init, headers });
      const set = response.headers.get('set-cookie');
      if (set && /^pitv_session=/.test(set)) {
        assert(
          /HttpOnly/i.test(set) && /SameSite=strict/i.test(set) && /Path=\/api\/v1/i.test(set),
          `cookie flags: ${set}`,
        );
        cookie = set.split(';')[0];
      }
      return response;
    };
    const http = new HubHttp({ base: origin, fetch: browserFetch });

    const done = await http.pairConfirm({ pairingId: start.pairing_id, code });
    assert(done.device_id.startsWith('d_'));
    assert(cookie.startsWith('pitv_session='), 'the hub set the session cookie');
    assertEquals(await http.probe(), 200);

    const client = new HubClient({
      url: `ws://${host}/api/v1/ws`,
      createSocket: (url) => new WebSocket(url, { headers: { cookie, origin } }),
      probe: async () => ((await http.probe()) === 401 ? 'unauthorized' : 'down'),
      expectedHubVersion: info.version,
    });
    try {
      const events = [];
      client.on('event', (e) => events.push(e));
      const connected = new Promise((resolve) => client.on('state', (s) => s === 'connected' && resolve(s)));
      client.start();
      await Promise.race([
        connected,
        new Promise((_, reject) => setTimeout(() => reject(new Error('no hello in 5 s')), 5000)),
      ]);
      assertEquals(client.hello?.device_id, done.device_id);

      const youtube = await http.playOptions('https://youtu.be/dQw4w9WgXcQ');
      assertEquals(shareChoices(youtube).map((c) => c.label), [
        'Open in YouTube',
        'Play now',
        'Add to queue',
        'Open in browser',
      ]);
      assertEquals(shareChoices(await http.playOptions('https://example.com/video.mp4')).map((c) => c.mode), [
        'now',
        'queue',
        'browser',
      ]);

      const result = await http.play({ url: 'https://youtu.be/dQw4w9WgXcQ', mode: 'now', source: 'contract-web' });
      assertEquals(result.result, 'starting');
      const deadline = Date.now() + 5000;
      while (!events.some((e) => e.evt === 'playback' && e.data.item) && Date.now() < deadline) {
        await new Promise((r) => setTimeout(r, 50));
      }
      assert(events.some((e) => e.evt === 'playback' && e.data.item), 'got an evt playback with an item');

      // E13-S10: mode app opens the link in the YouTube app; the fake hub opens its window, so the foreground follows
      const opened = await http.play({ url: 'https://youtu.be/dQw4w9WgXcQ', mode: 'app', source: 'contract-web' });
      assertEquals([opened.result, opened.app], ['opened_in_app', 'youtube']);
      const fgDeadline = Date.now() + 5000;
      while (!events.some((e) => e.evt === 'foreground' && e.data.app === 'youtube') && Date.now() < fgDeadline) {
        await new Promise((r) => setTimeout(r, 50));
      }
      assert(events.some((e) => e.evt === 'foreground' && e.data.app === 'youtube'), 'the foreground became youtube');

      assertEquals(await client.send('system', { op: 'status' }) !== null, true);
    } finally {
      client.stop();
    }

    await http.logout(true); // forget this browser and revoke the device
    assertEquals(await http.probe(), 401);
  },
});
