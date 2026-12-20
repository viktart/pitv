import {
  bookmarklet,
  describeSendError,
  describeSent,
  extractUrl,
  linkFromParams,
  parseRoute,
  playRequest,
  SEND_CHOICES,
  shareChoices,
} from '../app/core/links.js';
import { parsePlayOptions } from '../app/core/protocol.js';
import { assertEquals } from './helpers.js';

Deno.test('finds the first link in shared text and trims sentence punctuation', () => {
  assertEquals(extractUrl('Watch this https://youtu.be/abc?si=x.'), 'https://youtu.be/abc?si=x');
  assertEquals(
    extractUrl('Title\nhttps://example.org/a/b?c=d&e=f#frag, thanks'),
    'https://example.org/a/b?c=d&e=f#frag',
  );
  assertEquals(extractUrl('"https://x.org/a"'), 'https://x.org/a');
  assertEquals(extractUrl('<https://x.org/a>'), 'https://x.org/a');
  assertEquals(extractUrl('https://x.org/a?!'), 'https://x.org/a');
  assertEquals(extractUrl('one https://a.example/1 two https://b.example/2'), 'https://a.example/1');
  assertEquals(extractUrl('HTTP://EXAMPLE.COM/x'), 'HTTP://EXAMPLE.COM/x');
});

Deno.test('a closing bracket belongs to the link only when it is balanced', () => {
  assertEquals(extractUrl('(see https://en.wikipedia.org/wiki/Foo_(bar))'), 'https://en.wikipedia.org/wiki/Foo_(bar)');
  assertEquals(extractUrl('(https://x.org/a)'), 'https://x.org/a');
  assertEquals(extractUrl('https://x.org/a),'), 'https://x.org/a');
});

Deno.test('no link, no host, or another scheme is not a link', () => {
  for (
    const text of [
      '',
      'no link here',
      'ftp://x.org/a',
      'youtu.be/abc',
      'http://',
      'https://.',
      null,
      undefined,
      'javascript:alert(1)',
    ]
  ) {
    assertEquals(extractUrl(text), null, String(text));
  }
  assertEquals(extractUrl('https://x.org/' + 'a'.repeat(9000)), null, 'longer than the hub accepts');
});

Deno.test('the /send query is searched in url, then text, then title', () => {
  const p = (s) => new URLSearchParams(s);
  assertEquals(linkFromParams(p('url=https://a.example/1&text=https://b.example/2')), 'https://a.example/1');
  assertEquals(linkFromParams(p('url=not+a+link&text=Look+at+https://b.example/2')), 'https://b.example/2');
  assertEquals(linkFromParams(p('title=Cool+video+https://c.example/3')), 'https://c.example/3');
  assertEquals(linkFromParams(p('url=javascript:alert(1)&text=hello')), null);
  assertEquals(linkFromParams(p('')), null);
});

Deno.test('the play request carries the mode, the SponsorBlock choice and source web', () => {
  assertEquals(playRequest('https://x.org/a', 'queue', { sponsorblock: 'default' }), {
    url: 'https://x.org/a',
    mode: 'queue',
    sponsorblock: null,
    source: 'web',
  });
  assertEquals(playRequest('https://x.org/a', 'now', { sponsorblock: 'on' }).sponsorblock, true);
  assertEquals(playRequest('https://x.org/a', 'auto', { sponsorblock: 'off' }).sponsorblock, false);
});

Deno.test('results and errors read as plain sentences', () => {
  assertEquals(describeSent({ result: 'starting' }), 'Playing on the TV.');
  assertEquals(describeSent({ result: 'queued' }), 'Added to the queue.');
  assertEquals(describeSent({ result: 'opened_in_browser' }), 'Opened in the browser on the TV.');
  assertEquals(describeSent({ result: 'something_new' }), 'Sent to the TV.');
  assertEquals(describeSendError({ code: 'unsupported_url' }), 'The TV cannot play that link. Try “Open in browser”.');
  assertEquals(describeSendError({ code: 'network' }), 'Cannot reach the TV.');
  assertEquals(describeSendError({ code: 'unauthorized' }), 'This browser is not paired any more.');
  assertEquals(describeSendError({ code: 'invalid_args', message: 'Bad value' }), 'Bad value');
  assertEquals(describeSendError(undefined), 'That did not work.');
});

Deno.test('the three explicit choices', () => {
  assertEquals(SEND_CHOICES.map((c) => [c.mode, c.label]), [['now', 'Play now'], ['queue', 'Add to queue'], [
    'browser',
    'Open in browser',
  ]]);
});

Deno.test('the bookmarklet sends the current page to this hub and nothing else', () => {
  const code = bookmarklet('http://pitv.local:8765');
  assertEquals(
    code,
    "javascript:(()=>{location.href='http://pitv.local:8765/send?url='+encodeURIComponent(location.href)})()",
  );
  assertEquals(bookmarklet('https://192.168.1.128:8765').includes('https://192.168.1.128:8765/send?url='), true);
  assertEquals(bookmarklet('http://[fe80::1]:8765').includes('/send?url='), true);
  for (
    const bad of [
      '',
      'javascript:alert(1)',
      "http://x'+alert(1)+'",
      'http://a/b',
      'http://a b',
      'ftp://x.org',
      'http://x.org:99999999',
      "http://evil.example';alert(1);'",
    ]
  ) {
    assertEquals(bookmarklet(bad), '', bad);
  }
});

Deno.test('the address picks the screen', () => {
  assertEquals(parseRoute({ pathname: '/', search: '' }), { name: 'remote' });
  assertEquals(parseRoute({ pathname: '/index.html', search: '' }), { name: 'remote' });
  assertEquals(parseRoute({ pathname: '/sender', search: '?url=https://x.org/a' }), { name: 'remote' });
  assertEquals(parseRoute({ pathname: '/send', search: '?url=https%3A%2F%2Fyoutu.be%2Fabc' }), {
    name: 'send',
    link: 'https://youtu.be/abc',
  });
  assertEquals(parseRoute({ pathname: '/send/', search: '?text=Look%20https%3A%2F%2Fx.org%2Fa.' }), {
    name: 'send',
    link: 'https://x.org/a',
  });
  assertEquals(parseRoute({ pathname: '/send', search: '' }), { name: 'send', link: null });
  assertEquals(parseRoute({ pathname: '/send', search: '?url=javascript%3Aalert(1)' }), { name: 'send', link: null });
});

Deno.test('a Shortcut can put the link after the # as it is, with its own ? and &', () => {
  const link = 'https://www.youtube.com/watch?v=abc&list=PL1&t=30s';
  assertEquals(parseRoute({ pathname: '/send', search: '', hash: '#' + link }), { name: 'send', link });
  assertEquals(parseRoute({ pathname: '/send', search: '', hash: '#' + encodeURIComponent(link) }), {
    name: 'send',
    link,
  });
  assertEquals(parseRoute({ pathname: '/send', search: '', hash: '#Look%20at%20' + link }), { name: 'send', link });
  assertEquals(
    parseRoute({ pathname: '/send', search: '?url=' + encodeURIComponent('https://a.example/1'), hash: '#' + link }),
    { name: 'send', link: 'https://a.example/1' },
    'the query wins',
  );
  assertEquals(
    parseRoute({ pathname: '/send', search: '', hash: '#100%' }),
    { name: 'send', link: null },
    'bad escapes are not an error',
  );
  assertEquals(parseRoute({ pathname: '/', search: '', hash: '#' + link }), { name: 'remote' });
});

const fixture = (name) =>
  JSON.parse(Deno.readTextFileSync(new URL(`../../protocol/fixtures/${name}`, import.meta.url)));

Deno.test('the hub keeps its order, and the YouTube app comes first for a YouTube link', () => {
  const choices = shareChoices(parsePlayOptions(fixture('play_options_youtube.json')));
  assertEquals(choices.map((c) => c.label), ['Open in YouTube', 'Play now', 'Add to queue', 'Open in browser']);
  assertEquals([choices[0].mode, choices[0].app], ['app', 'youtube']);
  assertEquals(choices.slice(1).map((c) => c.mode), ['now', 'queue', 'browser']);
});

Deno.test('any other link, no answer, or nothing usable gives the classic three in the old order', () => {
  const classic = ['Play now', 'Add to queue', 'Open in browser'];
  assertEquals(shareChoices(parsePlayOptions(fixture('play_options_other.json'))).map((c) => c.label), classic);
  assertEquals(shareChoices(null).map((c) => c.label), classic);
  assertEquals(shareChoices(undefined).map((c) => c.label), classic);
  const odd = {
    normalized_url: 'https://x',
    kind: 'browser',
    options: [{ mode: 'auto', app: null, title: null }, { mode: 'app', app: null, title: null }],
  };
  assertEquals(shareChoices(odd).map((c) => c.label), classic);
});

Deno.test('a mode this client does not know is skipped', () => {
  const choices = shareChoices(parsePlayOptions(fixture('play_options_unknown_mode.json')));
  assertEquals(choices.map((c) => c.label), ['Open in YouTube', 'Play now', 'Add to queue', 'Open in browser']);
});

Deno.test('an app without a title is named by its id', () => {
  const o = { normalized_url: 'https://x', kind: 'ytdlp', options: [{ mode: 'app', app: 'tube', title: null }] };
  assertEquals(shareChoices(o).map((c) => c.label), ['Open in tube']);
});

Deno.test('mode app carries the app id and the result reads as opened in the app', () => {
  assertEquals(playRequest('https://x.org/a', 'app', { sponsorblock: 'default' }, 'youtube'), {
    url: 'https://x.org/a',
    mode: 'app',
    sponsorblock: null,
    source: 'web',
    app: 'youtube',
  });
  assertEquals('app' in playRequest('https://x.org/a', 'now', { sponsorblock: 'default' }), false);
  assertEquals(describeSent({ result: 'opened_in_app', app: 'youtube' }, 'YouTube'), 'Opened in YouTube on the TV.');
  assertEquals(describeSent({ result: 'opened_in_app' }), 'Opened in the app on the TV.');
});
