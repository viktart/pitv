import { describeRun, groupActions, RunTracker, shouldAnnounce } from '../app/core/actions.js';
import { assertEquals } from './helpers.js';

const action = (id, group = null, output = 'toast', title = id) => ({
  id,
  title,
  icon: 'sync',
  confirm: false,
  output,
  group,
});

Deno.test('ungrouped actions come first, then each group in the order the hub listed them', () => {
  const groups = groupActions([
    action('a', 'Browser'),
    action('b'),
    action('c', 'System'),
    action('d', 'Browser'),
    action('e'),
  ]);
  assertEquals(groups.map((g) => [g.name, g.items.map((i) => i.id)]), [
    [null, ['b', 'e']],
    ['Browser', ['a', 'd']],
    ['System', ['c']],
  ]);
  assertEquals(groupActions([]), []);
});

Deno.test('a finished run reads as done, failed or stopped', () => {
  const a = action('update-ytdlp', null, 'toast', 'Update yt-dlp');
  assertEquals(describeRun(a, { id: 'update-ytdlp', exit_code: 0, duration_ms: 10, output_tail: 'ok\n' }), {
    kind: 'toast',
    title: 'Update yt-dlp',
    text: 'Update yt-dlp: done',
    ok: true,
    exitCode: 0,
    tail: 'ok\n',
  });
  assertEquals(
    describeRun(a, { id: 'update-ytdlp', exit_code: 3, duration_ms: 10, output_tail: null }).text,
    'Update yt-dlp: failed (exit 3)',
  );
  assertEquals(
    describeRun(a, { id: 'update-ytdlp', exit_code: null, duration_ms: 10, output_tail: null }).text,
    'Update yt-dlp: stopped',
  );
});

Deno.test('output mode "sheet" opens a sheet with the tail, everything else is a toast', () => {
  const sheet = describeRun(action('x', null, 'sheet', 'List disks'), {
    id: 'x',
    exit_code: 0,
    duration_ms: 1,
    output_tail: 'sda 1T',
  });
  assertEquals([sheet.kind, sheet.tail], ['sheet', 'sda 1T']);
  for (const mode of ['toast', 'none']) {
    assertEquals(
      describeRun(action('y', null, mode), { id: 'y', exit_code: 1, duration_ms: 1, output_tail: '' }).kind,
      'toast',
    );
  }
});

Deno.test('an action that vanished from the list is still described by its id', () => {
  const r = describeRun(undefined, { id: 'gone', exit_code: 2, duration_ms: 1, output_tail: '' });
  assertEquals([r.title, r.text, r.kind], ['gone', 'gone: failed (exit 2)', 'toast']);
});

Deno.test('quiet actions speak up only when they fail', () => {
  assertEquals(shouldAnnounce(action('a', null, 'toast'), 0), true);
  assertEquals(shouldAnnounce(action('a', null, 'sheet'), 0), true);
  assertEquals(shouldAnnounce(action('a', null, 'none'), 0), false);
  assertEquals(shouldAnnounce(action('a', null, 'none'), 1), true);
  assertEquals(shouldAnnounce(action('a', null, 'none'), null), true);
  assertEquals(shouldAnnounce(undefined, 0), false);
  assertEquals(shouldAnnounce(undefined, 5), true);
});

Deno.test('the run tracker knows what is running until it finishes', () => {
  const t = new RunTracker();
  t.start('r_1', 'a');
  t.start('r_2', 'b');
  assertEquals([t.isRunning('a'), t.isRunning('b'), t.isRunning('c'), t.size], [true, true, false, 2]);
  assertEquals(t.finish('r_1'), 'a');
  assertEquals([t.isRunning('a'), t.size], [false, 1]);
  assertEquals(t.finish('r_unknown'), undefined);
  t.clear();
  assertEquals([t.isRunning('b'), t.size], [false, 0]);
});
