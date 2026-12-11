import { bootDecision } from '../app/core/boot.js';
import { assertEquals } from './helpers.js';

const INFO = { id: 'h', name: 'Pi TV', version: '0.1.0', api: 1, min_client_api: 1, tls: false, tls_fingerprint: null };

/** A fake HubHttp with just what the boot decision uses; records what was asked. */
function fake({ info = INFO, status = 200 } = {}) {
  const asked = [];
  return {
    asked,
    info: () => (asked.push('info'), info instanceof Error ? Promise.reject(info) : Promise.resolve(info)),
    probe: () => (asked.push('probe'), Promise.resolve(status)),
  };
}

Deno.test('a paired browser goes straight to the remote', async () => {
  const d = await bootDecision(fake({ status: 200 }));
  assertEquals([d.screen, d.info.name], ['main', 'Pi TV']);
});

Deno.test('an unpaired browser goes to pairing', async () => {
  assertEquals((await bootDecision(fake({ status: 401 }))).screen, 'pairing');
});

Deno.test('a refused page is blocked as forbidden', async () => {
  const d = await bootDecision(fake({ status: 403 }));
  assertEquals([d.screen, d.reason], ['blocked', 'forbidden']);
});

Deno.test('a hub that cannot be reached is blocked as unreachable, with or without /info', async () => {
  for (const status of [0, 500, 502]) {
    const d = await bootDecision(fake({ status }));
    assertEquals([d.screen, d.reason], ['blocked', 'unreachable'], String(status));
  }
  const down = await bootDecision(fake({ info: new Error('offline') }));
  assertEquals([down.screen, down.reason, down.info], ['blocked', 'unreachable', null]);
});

Deno.test('an incompatible hub is blocked before anything authenticated is asked', async () => {
  const tooNew = fake({ info: { ...INFO, api: 3, min_client_api: 2 } });
  const d1 = await bootDecision(tooNew);
  assertEquals([d1.screen, d1.reason], ['blocked', 'update_client']);
  assertEquals(tooNew.asked, ['info']);
  const tooOld = fake({ info: { ...INFO, api: 0, min_client_api: 0 } });
  const d2 = await bootDecision(tooOld);
  assertEquals([d2.screen, d2.reason], ['blocked', 'update_hub']);
  assertEquals(tooOld.asked, ['info']);
});
