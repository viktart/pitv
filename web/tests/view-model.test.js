import {
  appName,
  appOffers,
  closableName,
  connectionBanner,
  connectionLabel,
  formatCountdown,
  formatUptime,
  hostOf,
  isAppVideo,
  onTvSummary,
  queueLabel,
  relativeTime,
  showsAppStrip,
  speedLabel,
  SPEEDS,
  subtitleStep,
  systemFacts,
  trackMenus,
} from '../app/core/view-model.js';
import { parsePlayback, parseServerMessage } from '../app/core/protocol.js';
import { assert, assertEquals } from './helpers.js';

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

Deno.test('relative times for the paired devices list', () => {
  const now = 1_000_000_000_000;
  assertEquals(relativeTime(null, now), 'never');
  assertEquals(relativeTime(now - 5_000, now), 'just now');
  assertEquals(relativeTime(now - 5 * 60_000, now), '5 min ago');
  assertEquals(relativeTime(now - 3 * 3_600_000, now), '3 h ago');
  assertEquals(relativeTime(now - 2 * 86_400_000, now), '2 d ago');
  assertEquals(relativeTime(now + 60_000, now), 'just now');
});

Deno.test('uptime reads as days, hours or minutes', () => {
  assertEquals([
    formatUptime(30),
    formatUptime(7 * 60),
    formatUptime(5 * 3600 + 12 * 60),
    formatUptime(3 * 86400 + 4 * 3600),
  ], ['0 min', '7 min', '5 h 12 min', '3 d 4 h']);
});

Deno.test('the status view lists what the hub reported and skips what it did not', () => {
  const full = JSON.parse(
    Deno.readTextFileSync(new URL('../../protocol/fixtures/system_status.json', import.meta.url)),
  );
  const rows = Object.fromEntries(systemFacts(full));
  assertEquals(rows['Hub version'], '0.3.0');
  assertEquals(rows['Uptime'], '1 d 0 h');
  assertEquals(rows['Address'], '192.168.1.40');
  assertEquals(rows['Wi-Fi'], 'home · -55 dBm');
  assertEquals(rows['CPU temperature'], '52.1 °C');
  assertEquals(rows['Load'], '0.21 0.30 0.28');
  assertEquals(rows['Memory'], '1210 of 8048 MB used');
  assertEquals(rows['Disk free'], '41.2 GB');
  assertEquals(rows['Power'], 'OK');
  assertEquals([rows['mpv'], rows['yt-dlp'], rows['Deno'], rows['Display']], [
    '0.40.0',
    '2026.11.30',
    '2.5.6',
    '1920x1080@60',
  ]);
  assertEquals(systemFacts({}), []);
  assertEquals(Object.fromEntries(systemFacts({ throttled: '0x50005', cpu_temp_c: 80 })), {
    'CPU temperature': '80.0 °C',
    Power: 'Throttled (0x50005)',
  });
});

const playbackOf = (file) =>
  parseServerMessage(Deno.readTextFileSync(new URL(`../../protocol/fixtures/${file}`, import.meta.url))).data;

Deno.test('track menus: a page video offers subtitles with Off, audio and quality', () => {
  const menus = trackMenus(playbackOf('evt_playback_page.json'));
  assertEquals(menus.map((m) => m.title), ['Subtitles', 'Audio', 'Quality']);
  assertEquals(menus[0].entries.map((e) => e.label), [
    'Off',
    'English SDH',
    'English full',
    'Polski pełne',
    'Deutsch',
    'Français',
  ]);
  assertEquals(menus[0].entries.filter((e) => e.selected).map((e) => e.id), ['1:English full']);
  assertEquals(menus[0].entries[0].id, null);
});

Deno.test('track menus: mpv has no quality; a plain video and an older hub have none', () => {
  assertEquals(trackMenus(playbackOf('evt_playback_mpv_tracks.json')).map((m) => m.kind), ['subtitles', 'audio']);
  assertEquals(trackMenus(playbackOf('evt_playback_page_minimal.json')), []);
  const older = playbackOf('evt_playback_playing.json');
  assertEquals([older.player, trackMenus(older)], ['mpv', []]);
  assertEquals(trackMenus(null), []);
});

Deno.test('track menus: Off is chosen when no subtitle is, and one audio track is no choice', () => {
  const track = (id, selected) => ({ id, label: id, lang: null, selected });
  const menus = trackMenus(
    { tracks: { subtitles: [track('0', false)], audio: [track('1', true)], quality: [] } },
  );
  assertEquals(menus.map((m) => m.kind), ['subtitles']);
  assertEquals(menus[0].entries.map((e) => e.selected), [true, false]);
});

Deno.test('a series gets season and episode menus, ahead of the others', () => {
  const menus = trackMenus(playbackOf('evt_playback_page_series.json'));
  assertEquals(menus.map((m) => m.kind), ['season', 'episode', 'subtitles', 'audio', 'quality']);
  assertEquals(playbackOf('evt_playback_page_series.json').subtitle_style, {
    size: 150,
    lift: 2,
    background: 'off',
    yellow: true,
    delay: -0.5,
  });
});

Deno.test('Close app names what is in front, and is not offered on the home screen', () => {
  assertEquals(closableName({ app: 'brave', app_id: 'brave-browser' }), 'brave');
  assertEquals(closableName({ app: 'mpv', app_id: 'mpv' }), 'the video');
  assertEquals(closableName({ app: 'launcher', app_id: 'pitv-launcher' }), null);
  assertEquals(closableName({ app: 'desktop', app_id: '' }), null);
  assertEquals(closableName(null), null);
});

Deno.test('subtitle steps stay inside what the hub accepts', () => {
  assertEquals([subtitleStep.size(100, 1), subtitleStep.size(250, 1), subtitleStep.size(50, -1)], [125, 250, 50]);
  assertEquals([subtitleStep.lift(0, -1), subtitleStep.delay(0.5, -2)], [0, -0.5]);
});

Deno.test('the YouTube app strip: its video, its controls, and its place while the app is in front (E13-S12)', () => {
  const read = (/** @type {string} */ name) =>
    parsePlayback(JSON.parse(Deno.readTextFileSync(new URL(`../../protocol/fixtures/${name}`, import.meta.url))).data);
  const full = read('evt_playback_app.json');
  assert(isAppVideo(full));
  assert(['seek', 'next', 'previous', 'subtitles', 'speed_step'].every((c) => appOffers(full, c)));
  assertEquals(read('evt_playback_app_minimal.json').app_player?.controls, []);
  const unknown = read('evt_playback_app_unknown_control.json');
  assert(appOffers(unknown, 'subtitles') && !appOffers(unknown, 'next'));

  const youtube = { app: 'youtube', app_id: 'rocks.shy.VacuumTube' };
  const launcher = { app: 'launcher', app_id: 'pitv-launcher' };
  const idle = parsePlayback({ status: 'idle' });
  assert(showsAppStrip({ foreground: youtube, playback: idle }), 'the place is kept without a video');
  assert(!showsAppStrip({ foreground: launcher, playback: idle }));
  assert(!isAppVideo(idle) && !isAppVideo(null) && !appOffers(null, 'seek'));
  assertEquals([appName('youtube'), appName('peertube')], ['YouTube', 'Peertube']);
});
