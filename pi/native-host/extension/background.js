// Service worker (E13-S07 "Play on TV", E13-S11 page video). It gathers the frames of the visible tab, picks one video,
// reports it to the hub through the native host tv.pitv.page, and passes the hub's operations to that video's frame.
import { pickActive, shouldSend } from './select.js';

const PLAY_HOST = 'tv.pitv.play';
const PAGE_HOST = 'tv.pitv.page';
const BACKOFF_S = [1, 2, 5, 10];
const OP_TIMEOUT_MS = 1300; // the hub gives up after 1.5 s
const REFRESH_MS = 5000; // while playing: a video that stops reporting while it buffers must not be dropped by the hub

/** "tab:frame" -> {tabId, frameId, port, video, area, playedAt} */
const frames = new Map();
/** op id -> resolve */
const waiting = new Map();

let native = null;
let attempts = 0;
let sent = null;
let sentAt = 0;
let refresh = null;

// ------------------------------------------------------------------ Play on TV
function send(url) {
  chrome.runtime.sendNativeMessage(PLAY_HOST, { url }, (reply) => {
    const ok = reply && reply.ok;
    chrome.action.setBadgeText({ text: ok ? 'OK' : '!' });
    setTimeout(() => chrome.action.setBadgeText({ text: '' }), 2000);
  });
}

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({ id: 'pitv-link', title: 'Play link on TV', contexts: ['link'] });
    chrome.contextMenus.create({ id: 'pitv-page', title: 'Play page on TV', contexts: ['page'] });
  });
});
chrome.contextMenus.onClicked.addListener((info) => send(info.linkUrl || info.pageUrl));
chrome.action.onClicked.addListener((tab) => tab.url && send(tab.url));

// ---------------------------------------------------------------------- bridge
function connect() {
  if (native) return;
  try {
    native = chrome.runtime.connectNative(PAGE_HOST);
  } catch {
    return retry();
  }
  native.onMessage.addListener(onHub);
  native.onDisconnect.addListener(() => {
    void chrome.runtime.lastError; // not installed, or the host exited
    native = null;
    sent = null;
    retry();
  });
  const brand = navigator.userAgentData?.brands?.find((b) => !/not|chromium/i.test(b.brand));
  post({
    t: 'hello',
    ext_version: chrome.runtime.getManifest().version,
    browser: brand ? `${brand.brand}/${brand.version}` : 'Chromium',
  });
  update(true);
}

function retry() {
  const delay = BACKOFF_S[Math.min(attempts++, BACKOFF_S.length - 1)];
  setTimeout(connect, delay * 1000);
}

function post(message) {
  try {
    native?.postMessage(message);
  } catch {
    native = null;
    retry();
  }
}

// ----------------------------------------------------------------- the video
async function activeTab() {
  const [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  return tab ?? null;
}

function chosen(tabId) {
  return pickActive([...frames.values()].filter((f) => f.tabId === tabId));
}

let updating = Promise.resolve();

function update(force = false) {
  updating = updating.then(() => publish(force)).catch(() => {});
  return updating;
}

async function publish(force) {
  const tab = await activeTab();
  const frame = tab ? chosen(tab.id) : null;
  const state = frame
    ? { ...frame.video, tab: frame.tabId, frame: frame.frameId, top_url: tab.url ?? '', top_title: tab.title ?? '' }
    : null;
  const playing = state && (state.status === 'playing' || state.status === 'loading');
  if (playing && !refresh) refresh = setInterval(() => update(true), REFRESH_MS);
  if (!playing && refresh) {
    clearInterval(refresh);
    refresh = null;
  }
  if (!native) return;
  if (force || shouldSend(sent, state, Date.now() - sentAt)) {
    sent = state;
    sentAt = Date.now();
    post({ t: 'page_state', state });
  }
}

chrome.runtime.onConnect.addListener((port) => {
  if (port.name !== 'video' || port.sender?.id !== chrome.runtime.id || !port.sender.tab) return;
  const tabId = port.sender.tab.id;
  const frameId = port.sender.frameId ?? 0;
  const key = `${tabId}:${frameId}`;
  const entry = { tabId, frameId, port, video: null, area: 0, playedAt: 0 };
  frames.set(key, entry);
  attempts = 0;
  connect();
  port.onMessage.addListener((msg) => {
    if (msg.t === 'report') {
      Object.assign(entry, { video: msg.video, area: msg.area, playedAt: msg.playedAt });
      update();
    } else if (msg.t === 'result') {
      waiting.get(msg.id)?.(msg);
      waiting.delete(msg.id);
    }
  });
  port.onDisconnect.addListener(() => {
    if (frames.get(key) === entry) frames.delete(key);
    update();
  });
});

chrome.tabs.onActivated.addListener(() => update());
chrome.tabs.onUpdated.addListener((_id, change) => (change.title || change.url) && update());
chrome.tabs.onRemoved.addListener(() => update());
chrome.windows.onFocusChanged.addListener(() => update());

// -------------------------------------------------------------- operations
function ask(frame, id, op, value) {
  return new Promise((resolve) => {
    const timer = setTimeout(() => {
      waiting.delete(id);
      resolve({ ok: false, error: 'timeout' });
    }, OP_TIMEOUT_MS);
    waiting.set(id, (result) => {
      clearTimeout(timer);
      resolve(result);
    });
    try {
      frame.port.postMessage({ t: 'op', id, op, value });
    } catch {
      clearTimeout(timer);
      waiting.delete(id);
      resolve({ ok: false, error: 'gone' });
    }
  });
}

/** Cover the view with the chain of <iframe>s that leads to the video (or give it back). */
async function fillChain(frame, on) {
  const path = frame.frameId === 0
    ? []
    : await chrome.tabs.sendMessage(frame.tabId, { t: 'path' }, { frameId: frame.frameId });
  if (path === null) return;
  await chrome.tabs.sendMessage(frame.tabId, { t: 'fill-chain', on, path }).catch(() => {});
}

/** For writing adapters (pitvctl page dump): what each frame holds. No cookies, storage or addresses with their queries. */
function inspectFrame() {
  const cut = (s) => (s ?? '').replace(/\s+/g, ' ').trim().slice(0, 40);
  const videos = [...document.querySelectorAll('video')].map((v) => ({
    size: `${Math.round(v.getBoundingClientRect().width)}x${Math.round(v.getBoundingClientRect().height)}`,
    picture: `${v.videoWidth}x${v.videoHeight}`,
    paused: v.paused,
    duration: v.duration,
    controls: v.controls,
    tracks: [...v.textTracks].map((t) => ({ kind: t.kind, label: t.label, lang: t.language, mode: t.mode })),
  }));
  const menu = document.querySelectorAll('li, [role^="menuitem"], [role="option"], [class*="item_"]');
  // Players build menus from anything, so the frame with the video also lists its structure: tags, classes, attribute names
  // and short labels, never an address. "~" marks what is not shown.
  const skeleton = [];
  const walk = (el, depth) => {
    if (skeleton.length >= 600 || /^(script|style|svg|img|iframe|noscript)$/i.test(el.tagName)) return;
    const own = cut([...el.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join(' '));
    const cls = cut(el.getAttribute('class'));
    const names = el.getAttributeNames().filter((n) => /^(data-|aria-|role$|id$)/.test(n)).map((n) => `[${n}]`).join(
      '',
    );
    if (own || cls || names) {
      const hidden = el.getClientRects().length ? '' : '~';
      skeleton.push(`${depth} ${hidden}${el.tagName.toLowerCase()}${cls ? '.' + cls : ''}${names} | ${own}`);
    }
    for (const child of el.children) walk(child, depth + 1);
  };
  if (videos.length) walk(document.body, 0);
  return {
    host: location.hostname,
    videos,
    skeleton,
    adapter: globalThis.PitvAdapters?.find(document)?.name ?? null,
    shadow_roots: [...document.querySelectorAll('*')].filter((e) => e.shadowRoot).length,
    menu_labels: [...menu].slice(0, 80).map((e) =>
      `${e.tagName.toLowerCase()}.${cut(e.getAttribute('class'))} | ${cut(e.textContent)}`
    ),
  };
}

async function dump() {
  const tab = await activeTab();
  if (!tab) return { frames: [] };
  const results = await chrome.scripting.executeScript({
    target: { tabId: tab.id, allFrames: true },
    func: inspectFrame,
  });
  // Cut to fit one bridge message.
  const out = results.map((r) => ({ frame: r.frameId, ...r.result }));
  while (JSON.stringify(out).length > 48_000 && out.length) {
    const longest = out.reduce((a, b) => ((b.skeleton?.length ?? 0) > (a.skeleton?.length ?? 0) ? b : a));
    if (longest.skeleton?.length > 20) {
      longest.skeleton = longest.skeleton.slice(0, Math.floor(longest.skeleton.length * 0.8));
    } else out.pop();
  }
  return { frames: out };
}

async function onHub(msg) {
  if (msg.t !== 'page_cmd') return;
  const reply = (result) => post({ t: 'page_ack', id: msg.id, ...result });
  try {
    if (msg.op === 'dump') return reply({ ok: true, data: await dump() });
    const tab = await activeTab();
    const frame = tab ? chosen(tab.id) : null;
    if (!frame) return reply({ ok: false, error: 'gone' });
    const result = await ask(frame, msg.id, msg.op, msg.value);
    if (result.ok && (msg.op === 'fill' || msg.op === 'stop')) {
      await fillChain(frame, msg.op === 'fill' && msg.value === true);
    }
    reply(result.ok ? { ok: true } : { ok: false, error: result.error ?? 'unsupported' });
  } catch {
    reply({ ok: false, error: 'unsupported' });
  }
}

connect();
