// @ts-check
/// <reference path="./types.d.ts" />
// Runs in every frame (E13-S11): reports the frame's video to the service worker and carries out its fixed list of operations.
// No page script can ask it for anything: it acts only on messages from this extension, never on window.postMessage.
// No MutationObserver and no polling: the page's own media events drive it.

(() => {
  const MIN_WIDTH = 320; // CSS px a video needs while playing to be reported
  const MIN_HEIGHT = 180;
  const AD_AREA = 0.4; // a muted video without controls smaller than this part of the view is taken for an ad or a preview
  const REPORT_MS = 1000; // position updates
  const EVENTS = [
    'play',
    'playing',
    'pause',
    'timeupdate',
    'ratechange',
    'durationchange',
    'loadedmetadata',
    'emptied',
    'ended',
    'seeked',
    'waiting',
    'volumechange',
  ];
  const FILL = 'data-pitv-fill';
  const ABOVE = 'data-pitv-above';
  const CSS = `[${FILL}]{position:fixed!important;inset:0!important;z-index:2147483647!important;width:100vw!important;
    height:100vh!important;max-width:none!important;max-height:none!important;min-width:0!important;min-height:0!important;
    margin:0!important;padding:0!important;border:0!important;background:#000!important;object-fit:contain!important;
    transform:none!important}
    [${ABOVE}]{transform:none!important;filter:none!important;perspective:none!important;contain:none!important;
    will-change:auto!important;z-index:2147483647!important;opacity:1!important}
    html[data-pitv-filled]{overflow:hidden!important}`;

  const Adapters = /** @type {any} */ (globalThis).PitvAdapters;

  /** @type {Map<HTMLVideoElement, {qualified: boolean, playedAt: number}>} */
  const videos = new Map();
  /** @type {any} */
  let port = null;
  let dead = false; // the extension was reloaded: this copy of the script stops
  /** @type {number|undefined} */
  let pending;
  let lastSent = 0;
  let filled = false;
  /** The adapter's menus for the current source. */
  const noMenus = (/** @type {string} */ src) => ({
    src,
    audio: /** @type {any} */ (null),
    quality: /** @type {any} */ (null),
    season: /** @type {any} */ (null),
    episode: /** @type {any} */ (null),
    asked: false,
  });
  let menus = noMenus('');
  /** The subtitle settings the phone chose, or null to leave the player's own look. The delay is for one source.
   * @type {{size: number, lift: number, background: string, yellow: boolean, delay: number}|null} */
  let subStyle = null;
  /** What each cue was before it was moved or retimed. */
  const cueWas = new WeakMap();

  /** @param {HTMLVideoElement} v */
  function looksLikeVideoToControl(v) {
    const r = v.getBoundingClientRect();
    if (r.width < MIN_WIDTH || r.height < MIN_HEIGHT) return false;
    if (
      typeof v.checkVisibility === 'function' && !v.checkVisibility({ visibilityProperty: true, opacityProperty: true })
    ) return false;
    const view = window === window.top ? innerWidth * innerHeight : screen.width * screen.height;
    return !(v.muted && !v.controls && r.width * r.height < AD_AREA * view);
  }

  /** @param {HTMLVideoElement} v */
  function track(v) {
    if (videos.has(v)) return;
    videos.set(v, { qualified: false, playedAt: 0 });
    for (const e of EVENTS) v.addEventListener(e, onMedia); // also on the element: a removed video pauses out of the document
    v.textTracks.addEventListener('addtrack', (ev) => {
      watchCues(/** @type {TrackEvent} */ (ev).track, v);
      schedule();
    });
    v.textTracks.addEventListener('change', () => {
      styleCues(v);
      schedule();
    });
    for (const t of v.textTracks) watchCues(t, v);
  }

  /** Cues arrive after the track does: style them as they show. */
  function watchCues(/** @type {TextTrack|null} */ t, /** @type {HTMLVideoElement} */ v) {
    t?.addEventListener('cuechange', () => subStyle && styleCues(v));
  }

  /** `::cue` sets the look; the height and the delay are properties of each cue. */
  function styleCues(/** @type {HTMLVideoElement} */ v) {
    if (!subStyle) return;
    const { size, lift, background, yellow, delay } = subStyle;
    const rules = [
      size !== 100 ? `font-size:${size}%!important` : '',
      yellow ? 'color:#ff0!important' : '',
      background === 'on' ? 'background-color:rgba(0,0,0,0.85)!important' : '',
      background === 'off'
        ? 'background-color:transparent!important;text-shadow:0 0 4px #000,0 0 2px #000!important'
        : '',
    ].filter(Boolean).join(';');
    let el = document.getElementById('pitv-cue-style');
    if (!el) {
      el = document.createElement('style');
      el.id = 'pitv-cue-style';
      document.documentElement.appendChild(el);
    }
    const css = rules ? `video::cue{${rules}}` : '';
    if (el.textContent !== css) el.textContent = css;
    for (const { t } of subtitleTracks(v)) {
      for (const cue of /** @type {any[]} */ ([...(t.cues ?? [])])) {
        let was = cueWas.get(cue);
        if (!was) {
          was = { start: cue.startTime, end: cue.endTime, line: cue.line, snap: cue.snapToLines };
          cueWas.set(cue, was);
        }
        const start = Math.max(0, was.start + delay), end = Math.max(0, was.end + delay);
        if (cue.startTime !== start || cue.endTime !== end) {
          cue.endTime = end;
          cue.startTime = start;
        }
        const line = lift > 0 ? -(lift + 1) : was.line;
        const snap = lift > 0 ? true : was.snap;
        if (cue.line !== line || cue.snapToLines !== snap) {
          cue.snapToLines = snap;
          cue.line = line;
        }
      }
    }
  }

  /** @param {Event} ev */
  function onMedia(ev) {
    if (dead || !(ev.target instanceof HTMLVideoElement)) return;
    const v = ev.target;
    track(v);
    const s = videos.get(v);
    if (!s) return;
    if (!v.paused && !v.ended) {
      if (!s.qualified) s.qualified = looksLikeVideoToControl(v);
      s.playedAt = Date.now();
    }
    if (ev.type === 'emptied') {
      s.qualified = false;
      if (subStyle) subStyle = { ...subStyle, delay: 0 }; // a delay belongs to one video
    }
    schedule(ev.type === 'timeupdate' ? Math.max(0, REPORT_MS - (Date.now() - lastSent)) : 0);
  }

  /** @returns {[HTMLVideoElement, {qualified: boolean, playedAt: number}]|null} */
  function best() {
    /** @type {[HTMLVideoElement, {qualified: boolean, playedAt: number}][]} */
    const found = [];
    for (const [v, s] of videos) {
      if (!v.isConnected) videos.delete(v);
      else if (s.qualified && v.readyState > 0) found.push([v, s]);
    }
    const rank = (
      /** @type {[HTMLVideoElement, {playedAt: number}]} */ [v, s],
    ) => [v.paused || v.ended ? 0 : 1, s.playedAt, area(v)];
    found.sort((a, b) => {
      const x = rank(a), y = rank(b);
      return y[0] - x[0] || y[1] - x[1] || y[2] - x[2];
    });
    return found[0] ?? null;
  }

  /** @param {Element} el */
  const area = (el) => {
    const r = el.getBoundingClientRect();
    return Math.round(r.width * r.height);
  };

  /** @param {HTMLVideoElement} v */
  const subtitleTracks = (v) =>
    [...v.textTracks].map((t, i) => ({ t, i })).filter(({ t }) => t.kind === 'subtitles' || t.kind === 'captions');

  /** @param {HTMLVideoElement} v */
  function tracksFor(v) {
    const subs = subtitleTracks(v).map(({ t, i }) => ({
      id: `${i}:${t.label}`.slice(0, 120),
      label: (t.label || t.language || `#${i + 1}`).slice(0, 80),
      lang: t.language || null,
      selected: t.mode === 'showing',
    }));
    const { audio, quality, season, episode } = menus;
    return { subtitles: subs.length ? subs : null, audio, quality, season, episode };
  }

  /** Read the player's own menus: without touching the page when the entries exist, else by opening each once per source. */
  async function readMenus(/** @type {HTMLVideoElement} */ v) {
    const adapter = Adapters?.find(document);
    if (menus.src !== v.currentSrc) menus = noMenus(v.currentSrc);
    if (!adapter) return null;
    for (const kind of /** @type {const} */ (['audio', 'quality', 'season', 'episode'])) {
      const found = await Adapters.read(document, adapter, kind);
      if (found) menus[kind] = found;
    }
    if (!menus.asked && !v.paused && ((adapter.audio && !menus.audio) || (adapter.quality && !menus.quality))) {
      menus.asked = true;
      menus.audio ??= await Adapters.read(document, adapter, 'audio', { open: true });
      menus.quality ??= await Adapters.read(document, adapter, 'quality', { open: true });
    }
    return adapter;
  }

  /** @param {HTMLVideoElement} v */
  function describe(v, /** @type {string|null} */ adapter) {
    const meta = navigator.mediaSession?.metadata;
    const finite = (/** @type {number} */ n) => (Number.isFinite(n) ? Math.round(n * 10) / 10 : null);
    let origin = location.hostname;
    try {
      origin = new URL(self.origin).hostname || origin; // about:blank and srcdoc frames carry their parent's origin
    } catch { /* an opaque origin ("null") */ }
    return {
      origin: origin || 'local',
      media_title: meta?.title || null,
      artwork: meta?.artwork?.length ? meta.artwork[meta.artwork.length - 1].src : null,
      status: v.ended ? 'ended' : v.paused ? 'paused' : v.readyState < 3 ? 'loading' : 'playing',
      position: finite(v.currentTime),
      duration: finite(v.duration),
      live: v.duration === Infinity,
      speed: v.playbackRate,
      muted: v.muted,
      tracks: tracksFor(v),
      adapter,
      fill: filled,
      subtitle_style: subStyle,
    };
  }

  function schedule(delay = 0) {
    if (dead) return;
    if (pending !== undefined) {
      if (delay > 0) return; // a report is already on its way
      clearTimeout(pending);
    }
    pending = setTimeout(() => {
      pending = undefined;
      report().catch(() => {});
    }, delay);
  }

  async function report() {
    const found = best();
    if (!found && !port) return; // nothing to say and nobody listening yet
    let video = null;
    if (found) {
      const [v, s] = found;
      const adapter = await readMenus(v);
      video = describe(v, adapter?.name ?? null);
      connect()?.postMessage({ t: 'report', video, area: area(v), playedAt: s.playedAt });
    } else {
      port?.postMessage({ t: 'report', video: null, area: 0, playedAt: 0 });
    }
    lastSent = Date.now();
  }

  function connect() {
    if (port || dead) return port;
    try {
      port = chrome.runtime.connect({ name: 'video' });
    } catch {
      dead = true; // "Extension context invalidated": a reloaded extension injects a new copy
      return null;
    }
    port.onMessage.addListener(onOp);
    port.onDisconnect.addListener(() => {
      port = null;
      if (best()) schedule(1000); // the service worker restarted: tell it again
    });
    return port;
  }

  /** @param {{t: string, id: number, op: string, value: any}} msg */
  async function onOp(msg) {
    if (msg.t !== 'op') return;
    let error = null;
    try {
      error = await perform(msg.op, msg.value);
    } catch (e) {
      error = /** @type {Error} */ (e)?.name === 'NotAllowedError' ? 'blocked' : 'unsupported';
    }
    port?.postMessage({ t: 'result', id: msg.id, ok: error === null, error });
    schedule();
  }

  /** The fixed list of operations. @returns {Promise<string|null>} an error name, or null */
  async function perform(/** @type {string} */ op, /** @type {any} */ value) {
    const v = best()?.[0];
    if (!v) return 'gone';
    const end = Number.isFinite(v.duration) ? v.duration : Number.MAX_SAFE_INTEGER;
    const clamp = (/** @type {number} */ t) => Math.min(Math.max(0, t), end);
    switch (op) {
      case 'play':
        await v.play();
        return null;
      case 'pause':
        v.pause();
        return null;
      case 'stop':
        v.pause();
        setFill(false, v);
        return null;
      case 'seek':
        v.currentTime = clamp(v.currentTime + Number(value));
        return null;
      case 'seek_to':
        v.currentTime = clamp(Number(value));
        return null;
      case 'speed':
        v.preservesPitch = true;
        v.playbackRate = Number(value);
        return null;
      case 'fill':
        setFill(Boolean(value), v);
        return null;
      case 'next': {
        const adapter = Adapters?.find(document);
        return adapter && Adapters.next(document, adapter) ? null : 'unsupported';
      }
      case 'select_track':
        return await selectTrack(v, value.kind, value.id);
      case 'subtitle_style':
        subStyle = {
          size: Number(value.size),
          lift: Number(value.lift),
          background: String(value.background),
          yellow: Boolean(value.yellow),
          delay: Number(value.delay),
        };
        styleCues(v);
        return null;
      default:
        return 'unsupported';
    }
  }

  /** @param {HTMLVideoElement} v @param {'subtitles'|'audio'|'quality'|'season'|'episode'} kind @param {string|null} id */
  async function selectTrack(v, kind, id) {
    const adapter = Adapters?.find(document);
    if (kind === 'subtitles') {
      const subs = subtitleTracks(v);
      const chosen = id === null ? null : subs.find(({ t, i }) => `${i}:${t.label}`.slice(0, 120) === id);
      if (id !== null && !chosen) return 'unsupported';
      // Through the player's own menu when it has one, so that the menu and the browser agree.
      const viaMenu = adapter?.subtitles &&
        await Adapters.select(
          document,
          adapter,
          'subtitles',
          chosen ? chosen.t.label : null,
          subs.map(({ t }) => t.label),
        );
      if (!viaMenu) { for (const { t } of subs) t.mode = chosen && t === chosen.t ? 'showing' : 'disabled'; }
      return null;
    }
    if (!adapter || !(await Adapters.select(document, adapter, kind, id))) return 'unsupported';
    if (menus[kind]) menus[kind] = menus[kind].map((/** @type {any} */ t) => ({ ...t, selected: t.id === id }));
    return null;
  }

  function style() {
    if (document.getElementById('pitv-fill-style')) return;
    const el = document.createElement('style');
    el.id = 'pitv-fill-style';
    el.textContent = CSS;
    document.documentElement.appendChild(el);
  }

  /** Make `el` cover this frame's view. */
  function cover(/** @type {Element} */ el) {
    style();
    el.setAttribute(FILL, '');
    document.documentElement.setAttribute('data-pitv-filled', '');
    for (let p = el.parentElement; p && p !== document.documentElement; p = p.parentElement) p.setAttribute(ABOVE, '');
  }

  function uncover() {
    for (const el of document.querySelectorAll(`[${FILL}],[${ABOVE}]`)) {
      el.removeAttribute(FILL);
      el.removeAttribute(ABOVE);
    }
    document.documentElement.removeAttribute('data-pitv-filled');
  }

  /** In the video's own frame: the video is stretched only when it does not already cover the frame. */
  function setFill(/** @type {boolean} */ on, /** @type {HTMLVideoElement} */ v) {
    filled = on;
    if (!on) uncover();
    else if (window === window.top || area(v) < 0.9 * innerWidth * innerHeight) cover(v);
  }

  /** Where this frame sits: the index of each frame among its parent's frames, from the top. Works across origins. */
  function framePath() {
    const path = [];
    for (let w = /** @type {Window} */ (window); w !== w.parent; w = w.parent) {
      let at = -1;
      for (let i = 0; i < w.parent.frames.length; i++) if (w.parent.frames[i] === w) at = i;
      if (at < 0) return null;
      path.unshift(at);
    }
    return path;
  }

  chrome.runtime.onMessage.addListener(
    /** @type {(msg: any, sender: any, reply: (v: unknown) => void) => void} */ ((msg, sender, reply) => {
      if (sender.id !== chrome.runtime.id) return;
      if (msg.t === 'path') {
        reply(framePath()); // asked of one frame: the one with the video
      } else if (msg.t === 'fill-chain') {
        // Sent to every frame: each frame above the video covers the view with the <iframe> that leads to it.
        const mine = framePath();
        const above = mine && mine.length < msg.path.length && mine.every((n, i) => n === msg.path[i]);
        if (!msg.on) uncover();
        else if (above) {
          const child = window.frames[msg.path[mine.length]];
          const frame = [...document.querySelectorAll('iframe,frame')].find((f) =>
            /** @type {HTMLIFrameElement} */ (f).contentWindow === child
          );
          if (frame) cover(frame);
        }
      }
    }),
  );

  for (const e of EVENTS) document.addEventListener(e, onMedia, true);
  addEventListener('pagehide', () => port?.disconnect());
  for (const v of document.querySelectorAll('video')) {
    track(v);
    if (!v.paused) onMedia(/** @type {any} */ ({ target: v, type: 'playing' }));
  }
})();
