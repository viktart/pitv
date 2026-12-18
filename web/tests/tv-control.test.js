import { TV_UNAVAILABLE, tvControlMethod } from '../app/core/tv-control.js';
import { assertEquals } from './helpers.js';

// The same table runs in Swift (PiTVKit) and Kotlin (:core): protocol/tv-control-cases.json
const cases = JSON.parse(Deno.readTextFileSync('../protocol/tv-control-cases.json'));

Deno.test('the TV control method follows the shared table', () => {
  for (const c of cases.methods) {
    assertEquals(tvControlMethod({ cecAvailable: c.cec, hasEmitter: c.emitter, hasIrSet: c.ir }), c.method, c.name);
  }
  assertEquals(TV_UNAVAILABLE, cases.reasons.none);
});
