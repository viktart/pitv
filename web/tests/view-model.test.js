import {
  connectionBanner,
  connectionLabel,
  formatCountdown,
  hostOf,
  onTvSummary,
  queueLabel,
  speedLabel,
  SPEEDS,
} from '../app/core/view-model.js';
import { assertEquals } from './helpers.js';

Deno.test('the status pill says Connected, Connecting…, Reconnecting… or Offline', () => {
  assertEquals(connectionLabel('connected'), { label: 'Connected', tone: 'ok' });
  assertEquals(connectionLabel('connecting'), { label: 'Connecting…', tone: 'wait' });
  assertEquals(connectionLabel('reconnecting'), { label: 'Reconnecting…', tone: 'wait' });
  for (const s of ['offline', 'revoked', 'unauthorized', 'forbidden', 'something-new']) {
    assertEquals(connectionLabel(s), { label: 'Offline', tone: 'off' }, s);
  }
});

Deno.test('the banner is empty while connected', () => {
  assertEquals(connectionBanner('connected'), '');
  assertEquals(connectionBanner('reconnecting'), 'Lost the TV. Reconnecting…');
  assertEquals(connectionBanner('offline'), 'Not connected to the TV.');
});

Deno.test('countdowns are m:ss and never negative', () => {
  assertEquals(formatCountdown(0), '0:00');
  assertEquals(formatCountdown(59), '0:59');
  assertEquals(formatCountdown(60), '1:00');
  assertEquals(formatCountdown(112), '1:52');
  assertEquals(formatCountdown(0.2), '0:01');
  assertEquals(formatCountdown(-5), '0:00');
});

Deno.test('the TV summary follows playback first, then the foreground app', () => {
  const idle = { status: 'idle', item: null };
  const fg = (app) => ({ app, app_id: null });
  assertEquals(onTvSummary({ foreground: null, playback: null }), 'Waiting for the TV…');
  assertEquals(onTvSummary({ foreground: fg('launcher'), playback: idle }), 'Home screen');
  assertEquals(onTvSummary({ foreground: fg('desktop'), playback: idle }), 'Desktop');
  assertEquals(onTvSummary({ foreground: fg('netflix'), playback: idle }), 'netflix');
  assertEquals(
    onTvSummary({ foreground: fg('mpv'), playback: { status: 'playing', item: { title: 'Song', url: 'u' } } }),
    'Playing: Song',
  );
  assertEquals(
    onTvSummary({ foreground: fg('mpv'), playback: { status: 'paused', item: { title: null, url: 'https://x/y' } } }),
    'Paused: https://x/y',
  );
  assertEquals(onTvSummary({ foreground: fg('mpv'), playback: { status: 'loading', item: null } }), 'Loading: a video');
});

Deno.test('speed chips read 1×, 1.25×, 1.5×, 2×', () => {
  assertEquals(SPEEDS.map(speedLabel), ['1×', '1.25×', '1.5×', '2×']);
  assertEquals(speedLabel(0.25), '0.25×');
});

Deno.test('hosts and queue counts', () => {
  assertEquals(hostOf('https://www.youtube.com/watch?v=abc'), 'youtube.com');
  assertEquals(hostOf('https://vimeo.com/1'), 'vimeo.com');
  assertEquals(hostOf('not a url'), '');
  assertEquals([queueLabel(0), queueLabel(1), queueLabel(3)], ['Queue is empty', '1 in queue', '3 in queue']);
});
