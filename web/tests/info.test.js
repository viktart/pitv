import { CLIENT_API, compatibility, describeHub } from '../app/core/info.js';

function assertEquals(actual, expected) {
  if (actual !== expected) throw new Error(`expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`);
}

const info = { id: 'x', name: 'Pi TV', version: '0.1.0', api: 1, min_client_api: 1 };

Deno.test('compatible when the client API is inside the hub range', () => {
  assertEquals(compatibility(info), 'ok');
  assertEquals(compatibility({ ...info, api: 3, min_client_api: 1 }, 2), 'ok');
});

Deno.test('asks for a newer client when the hub requires one', () => {
  assertEquals(compatibility({ ...info, api: 3, min_client_api: 2 }, CLIENT_API), 'update_client');
});

Deno.test('asks for a newer hub when the client is ahead', () => {
  assertEquals(compatibility(info, 2), 'update_hub');
});

Deno.test('describes the hub in one line', () => {
  assertEquals(describeHub(info), 'Pi TV · hub 0.1.0 · API 1');
});
