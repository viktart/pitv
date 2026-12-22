// background.js with a stand-in for the chrome API: "Play on TV" (E13-S07) keeps working next to the page video, and a lost
// native host is retried after 1, 2, 5 and then every 10 seconds.
const assertEquals = (actual, expected) => {
  if (JSON.stringify(actual) !== JSON.stringify(expected)) {
    throw new Error(`expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`);
  }
};

const listeners = {};
const event = (name) => ({ addListener: (fn) => (listeners[name] = fn) });
const menus = [];
const native = [];
const ports = [];
const delays = [];
let retry = null;

const chrome = {
  runtime: {
    id: 'self',
    onInstalled: event('installed'),
    onConnect: event('connect'),
    getManifest: () => ({ version: '0.0.0' }),
    sendNativeMessage: (host, message) => native.push([host, message]),
    connectNative: (host) => {
      const port = {
        host,
        onMessage: event('hubMessage'),
        onDisconnect: event('hostGone'),
        postMessage: () => {},
      };
      ports.push(port);
      return port;
    },
  },
  contextMenus: {
    onClicked: event('menu'),
    removeAll: (done) => done(),
    create: (item) => menus.push(item),
  },
  action: { onClicked: event('button'), setBadgeText: () => {} },
  tabs: {
    onActivated: event('activated'),
    onUpdated: event('updated'),
    onRemoved: event('removed'),
    query: () => Promise.resolve([]),
  },
  windows: { onFocusChanged: event('focus') },
};

Deno.test('Play on TV sends the link to its own host, and a lost page host is retried with backoff', async () => {
  const realTimeout = globalThis.setTimeout;
  globalThis.chrome = chrome;
  globalThis.setTimeout = (fn, ms) => {
    delays.push(ms);
    retry = fn;
    return 0;
  };
  try {
    await import('../background.js');
    listeners.installed();
    assertEquals(menus.map((m) => m.id), ['pitv-link', 'pitv-page']);
    listeners.menu({ linkUrl: 'https://example.com/a', pageUrl: 'https://example.com/page' });
    listeners.menu({ pageUrl: 'https://example.com/page' });
    listeners.button({ url: 'https://example.com/tab' });
    assertEquals(native, [
      ['tv.pitv.play', { url: 'https://example.com/a' }],
      ['tv.pitv.play', { url: 'https://example.com/page' }],
      ['tv.pitv.play', { url: 'https://example.com/tab' }],
    ]);

    assertEquals(ports.map((p) => p.host), ['tv.pitv.page']);
    delays.length = 0;
    for (let i = 0; i < 5; i++) {
      listeners.hostGone();
      retry();
    }
    assertEquals(delays, [1000, 2000, 5000, 10000, 10000]);
    assertEquals(ports.length, 6);
  } finally {
    globalThis.setTimeout = realTimeout;
  }
});
