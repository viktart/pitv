import { HubError } from '../app/core/http.js';
import { createRemote, describeError, hasMedia, isPlaying } from '../app/core/remote.js';
import { assertEquals, tick } from './helpers.js';

/** A client that records what is sent and answers from a queue (default: ok). */
function setup(playback = null, answers = []) {
  const sent = [];
  const errors = [];
  const client = {
    send: (cmd, args) => (sent.push([cmd, args]), answers.length ? answers.shift()() : Promise.resolve({})),
  };
  const remote = createRemote({ client, playback: () => playback, onError: (e) => errors.push(e) });
  return { remote, sent, errors };
}

const media = (status, paused = false) => ({ status, paused });

Deno.test('every button sends the matching command', async () => {
  const { remote, sent } = setup();
  await remote.key('up');
  await remote.key('ok');
  await remote.nav('home');
  await remote.nav('desktop');
  await remote.seek(-10);
  await remote.seek(10);
  await remote.seekTo(95.5);
  await remote.speed(1.25);
  await remote.stop();
  await remote.volumeStep(-5);
  await remote.volumeStep(5);
  await remote.toggleMute();
  await remote.queueRemove('q_7');
  await remote.queueClear();
  assertEquals(sent, [
    ['key', { key: 'up' }],
    ['key', { key: 'ok' }],
    ['nav', { to: 'home' }],
    ['nav', { to: 'desktop' }],
    ['playback', { op: 'seek', value: -10 }],
    ['playback', { op: 'seek', value: 10 }],
    ['playback', { op: 'seek_to', value: 95.5 }],
    ['playback', { op: 'speed', value: 1.25 }],
    ['playback', { op: 'stop' }],
    ['volume', { op: 'step', value: -5 }],
    ['volume', { op: 'step', value: 5 }],
    ['volume', { op: 'toggle_mute' }],
    ['queue', { op: 'remove', item_id: 'q_7' }],
    ['queue', { op: 'clear' }],
  ]);
});

Deno.test('Play/Pause drives the player when media is loaded and the media key otherwise', async () => {
  for (const status of ['playing', 'paused', 'loading']) {
    const { remote, sent } = setup(media(status));
    await remote.playPause();
    assertEquals(sent, [['playback', { op: 'toggle' }]], status);
  }
  for (const pb of [null, media('idle'), media('error')]) {
    const { remote, sent } = setup(pb);
    await remote.playPause();
    assertEquals(sent, [['key', { key: 'playpause' }]]);
  }
});

Deno.test('hasMedia and isPlaying', () => {
  assertEquals([hasMedia(null), hasMedia(media('idle')), hasMedia(media('playing')), hasMedia(media('loading'))], [
    false,
    false,
    true,
    true,
  ]);
  assertEquals([
    isPlaying(media('playing')),
    isPlaying(media('playing', true)),
    isPlaying(media('paused')),
    isPlaying(null),
  ], [true, false, false, false]);
});

Deno.test('a failed command goes to onError and never throws into the button', async () => {
  const failing = [
    () => Promise.reject(new HubError({ code: 'disconnected', message: 'x' })),
    () => Promise.reject(new HubError({ code: 'timeout', message: 'y' })),
  ];
  const { remote, errors } = setup(null, failing);
  assertEquals(await remote.key('up'), null);
  assertEquals(await remote.nav('home'), null);
  await tick();
  assertEquals(errors.map((e) => e.code), ['disconnected', 'timeout']);
});

Deno.test('errors read as plain sentences', () => {
  assertEquals(describeError(new HubError({ code: 'disconnected', message: 'x' })), 'Not connected to the TV.');
  assertEquals(describeError(new HubError({ code: 'timeout', message: 'x' })), 'The TV did not answer.');
  assertEquals(describeError(new HubError({ code: 'invalid_args', message: 'Bad value' })), 'Bad value');
  assertEquals(describeError(undefined), 'That did not work.');
});

Deno.test('apps, actions, TV, audio, AirPlay and system buttons send their commands', async () => {
  const { remote, sent } = setup();
  await remote.launch('netflix');
  await remote.closeApp('netflix');
  await remote.action('update-ytdlp', true);
  await remote.action('terminal');
  await remote.tv('wake');
  await remote.tv('standby');
  await remote.tv('activate_input');
  await remote.audioOutputs();
  await remote.setAudioOutput('52');
  await remote.airplay(true);
  await remote.airplay(false);
  await remote.system('restart_hub', true);
  await remote.system('reboot', true);
  assertEquals(sent, [
    ['launch', { app: 'netflix' }],
    ['close_app', { app: 'netflix' }],
    ['action', { id: 'update-ytdlp', confirm: true }],
    ['action', { id: 'terminal', confirm: false }],
    ['tv', { op: 'wake' }],
    ['tv', { op: 'standby' }],
    ['tv', { op: 'activate_input' }],
    ['audio_output', { op: 'list' }],
    ['audio_output', { op: 'set', sink_id: '52' }],
    ['mirror', { op: 'airplay_enable' }],
    ['mirror', { op: 'airplay_disable' }],
    ['system', { op: 'restart_hub', confirm: true }],
    ['system', { op: 'reboot', confirm: true }],
  ]);
});

Deno.test('choosing a track and filling the screen send what the fixtures say', async () => {
  const sent = [];
  const client = { send: (cmd, args) => (sent.push([cmd, args]), Promise.resolve({})) };
  const remote = createRemote({ client, playback: () => null });
  await remote.selectTrack('subtitles', '2:Polski pełne');
  await remote.selectTrack('subtitles', null);
  await remote.fill(true);
  const fixture = (file) =>
    JSON.parse(Deno.readTextFileSync(new URL(`../../protocol/fixtures/${file}`, import.meta.url)));
  const off = fixture('cmd_playback_select_track_off.json');
  const fill = fixture('cmd_playback_fill.json');
  assertEquals(sent[0][1], { op: 'select_track', value: { kind: 'subtitles', id: '2:Polski pełne' } });
  assertEquals(sent[1], [off.cmd, off.args]);
  assertEquals(sent[2], [fill.cmd, fill.args]);
});
