// @ts-check
// Links to send to the TV: finding the link in whatever was pasted or shared, building the play request, the words for
// the result, and the bookmarklet that sends the current page from another tab.

/** @typedef {'auto' | 'now' | 'queue' | 'browser' | 'app'} PlayMode */
/** @typedef {{ mode: PlayMode, app: string | null, label: string }} ShareChoice */

/** Characters that end a sentence rather than a link. */
const TRAILING = '.,;:!?>]}\'"';

/**
 * The first web link in `text` (a share sheet often hands over a title followed by the link), with sentence punctuation and an
 * unbalanced closing bracket trimmed. null when there is none.
 * @param {string | null | undefined} text
 * @returns {string | null}
 */
export function extractUrl(text) {
  const match = /https?:\/\/[^\s<>"'`]+/i.exec(text ?? '');
  if (!match) return null;
  let url = match[0];
  for (;;) {
    const last = url.at(-1) ?? '';
    const unbalancedParen = last === ')' && count(url, ')') > count(url, '(');
    if (TRAILING.includes(last) || unbalancedParen) url = url.slice(0, -1);
    else break;
  }
  try {
    const parsed = new URL(url);
    if ((parsed.protocol !== 'http:' && parsed.protocol !== 'https:') || parsed.hostname === '') return null;
  } catch {
    return null;
  }
  return url.length <= 8192 ? url : null;
}

/** @param {string} s @param {string} ch */
const count = (s, ch) => s.split(ch).length - 1;

/**
 * The link in a `/send?url=…&text=…&title=…` query: `url` first, then `text`, then `title` (apps put the link in
 * different places).
 * @param {URLSearchParams} params
 */
export function linkFromParams(params) {
  for (const key of ['url', 'text', 'title']) {
    const found = extractUrl(params.get(key));
    if (found) return found;
  }
  return null;
}

/**
 * The request body for `POST /api/v1/play`. `app` (an apps.yaml id) goes with mode `app` only.
 * @param {string} url
 * @param {PlayMode} mode
 * @param {{ sponsorblock: 'default' | 'on' | 'off' }} prefs
 * @param {string | null} [app]
 */
export function playRequest(url, mode, prefs, app = null) {
  const sponsorblock = prefs.sponsorblock === 'on' ? true : prefs.sponsorblock === 'off' ? false : null;
  return app === null ? { url, mode, sponsorblock, source: 'web' } : { url, mode, sponsorblock, source: 'web', app };
}

/**
 * What the hub did, in a sentence.
 * @param {{ result: string } | null | undefined} response
 * @param {string | null} [appTitle] the title of the app that opened the link, when the choice said it
 */
export function describeSent(response, appTitle = null) {
  switch (response?.result) {
    case 'opened_in_app':
      return `Opened in ${appTitle ?? 'the app'} on the TV.`;
    case 'starting':
      return 'Playing on the TV.';
    case 'queued':
      return 'Added to the queue.';
    case 'opened_in_browser':
      return 'Opened in the browser on the TV.';
    default:
      return 'Sent to the TV.';
  }
}

/** Why it did not go through, in a sentence. @param {any} error */
export function describeSendError(error) {
  switch (error?.code) {
    case 'unsupported_url':
      return 'The TV cannot play that link. Try “Open in browser”.';
    case 'network':
      return 'Cannot reach the TV.';
    case 'unauthorized':
      return 'This browser is not paired any more.';
    case 'forbidden_source':
      return 'The hub refused this page.';
    default:
      return String(error?.message || 'That did not work.');
  }
}

/** The buttons of "Send a link" before the hub has answered, when it does not, or when it is an older hub (E13-S10). */
export const SEND_CHOICES = Object.freeze(
  /** @type {ReadonlyArray<ShareChoice>} */ ([
    { mode: 'now', app: null, label: 'Play now' },
    { mode: 'queue', app: null, label: 'Add to queue' },
    { mode: 'browser', app: null, label: 'Open in browser' },
  ]),
);

/**
 * Which buttons "Send a link" shows, in which order: the hub's list (the same on iOS, Android and the web, ADR-022), or the classic
 * three when there is no answer. A mode this client does not know, `auto`, and an `app` choice without an app id are skipped.
 * @param {import('./protocol.js').PlayOptions | null | undefined} options
 * @returns {ShareChoice[]}
 */
export function shareChoices(options) {
  if (!options) return [...SEND_CHOICES];
  /** @type {ShareChoice[]} */
  const out = [];
  for (const o of options.options) {
    if (o.mode === 'app') {
      if (o.app) out.push({ mode: 'app', app: o.app, label: `Open in ${o.title ?? o.app}` });
    } else {
      const known = SEND_CHOICES.find((c) => c.mode === o.mode);
      if (known) out.push(known);
    }
  }
  return out.length > 0 ? out : [...SEND_CHOICES];
}

/**
 * A bookmarklet that sends the page you are on to this hub. Meant to be saved as a bookmark, not clicked here.
 * @param {string} origin the page's own origin (scheme, host and port); anything that is not a plain origin gives an empty string
 */
export function bookmarklet(origin) {
  if (!/^https?:\/\/[A-Za-z0-9.\-]+(?::\d{1,5})?$|^https?:\/\/\[[0-9A-Fa-f:.]+\](?::\d{1,5})?$/.test(origin)) return '';
  return `javascript:(()=>{location.href='${origin}/send?url='+encodeURIComponent(location.href)})()`;
}

/**
 * Which screen the address asks for: the remote, or `/send` (a link to confirm). The link comes in the query
 * (`?url=…`, `?text=…`) or, for a Shortcut that cannot encode it, after the `#`: `/send#<the link as it is>`.
 * @param {{ pathname: string, search: string, hash?: string }} location
 * @returns {{ name: 'remote' } | { name: 'send', link: string | null }}
 */
export function parseRoute({ pathname, search, hash = '' }) {
  if (pathname.replace(/\/+$/, '') !== '/send') return { name: 'remote' };
  return { name: 'send', link: linkFromParams(new URLSearchParams(search)) ?? extractUrl(decoded(hash.slice(1))) };
}

/** Percent-decoded when it is valid, as it is when it is not. @param {string} s */
function decoded(s) {
  try {
    return decodeURIComponent(s);
  } catch {
    return s;
  }
}
