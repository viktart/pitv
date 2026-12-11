// @ts-check
// Quick actions: grouping, which ones are running, and what to tell the user when one finishes (FR-ACT-02).

/**
 * Actions by `group`, ungrouped ones first. Keeps the order the hub gave.
 * @param {import('./protocol.js').ActionEntry[]} actions
 * @returns {Array<{ name: string | null, items: import('./protocol.js').ActionEntry[] }>}
 */
export function groupActions(actions) {
  /** @type {Map<string | null, import('./protocol.js').ActionEntry[]>} */
  const groups = new Map();
  for (const a of actions) {
    const key = a.group ?? null;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key)?.push(a);
  }
  const out = [...groups].map(([name, items]) => ({ name, items }));
  return [...out.filter((g) => g.name === null), ...out.filter((g) => g.name !== null)];
}

/**
 * What a finished run means for the user.
 * @param {import('./protocol.js').ActionEntry | undefined} action the action that ran (undefined if the list changed meanwhile)
 * @param {{ id: string, exit_code: number | null, duration_ms: number | null, output_tail: string | null }} finished an `action_finished` event's data
 * @returns {{ kind: 'toast' | 'sheet', title: string, text: string, ok: boolean, exitCode: number | null, tail: string }}
 */
export function describeRun(action, finished) {
  const title = action?.title ?? finished.id;
  const ok = finished.exit_code === 0;
  const text = ok
    ? `${title}: done`
    : finished.exit_code === null
    ? `${title}: stopped`
    : `${title}: failed (exit ${finished.exit_code})`;
  const tail = finished.output_tail ?? '';
  const mode = action?.output ?? 'none';
  // A failure is always worth saying, even for an action that is quiet when it works.
  const kind = mode === 'sheet' ? 'sheet' : 'toast';
  return { kind, title, text, ok, exitCode: finished.exit_code, tail };
}

/** Whether to say anything at all for a finished run. @param {import('./protocol.js').ActionEntry | undefined} action @param {number | null} exitCode */
export function shouldAnnounce(action, exitCode) {
  const mode = action?.output ?? 'none';
  return mode === 'toast' || mode === 'sheet' || exitCode !== 0;
}

/** Tracks the runs this page started, so a spinner shows until `action_finished` arrives. */
export class RunTracker {
  /** @type {Map<string, string>} run id → action id */
  #runs = new Map();

  /** @param {string} runId @param {string} actionId */
  start(runId, actionId) {
    this.#runs.set(runId, actionId);
  }

  /** @param {string} runId @returns {string | undefined} the action that was running */
  finish(runId) {
    const id = this.#runs.get(runId);
    this.#runs.delete(runId);
    return id;
  }

  /** @param {string} actionId */
  isRunning(actionId) {
    return [...this.#runs.values()].includes(actionId);
  }

  /** The hub dropped us: whatever was running is unknown now. */
  clear() {
    this.#runs.clear();
  }

  get size() {
    return this.#runs.size;
  }
}
