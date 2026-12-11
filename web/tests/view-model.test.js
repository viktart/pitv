import { connectionBanner, connectionLabel, formatCountdown, onTvSummary } from '../app/core/view-model.js';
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
