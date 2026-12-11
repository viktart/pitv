# Pi TV web client (E15)

A secondary, browser-based remote for phones, served by the hub at `/` (see ADR-015 in `docs/decisions.md` and `docs/epics/E15-web-client.md`). The native iOS and Android apps stay the primary clients.

- `app/`: the files the browser loads, exactly as they are. Plain ES modules with JSDoc types. No build step, no npm, no framework, no third-party code, no inline script or style (the hub sends a strict CSP).
- `app/core/`: the client library with no DOM (`protocol.js`, `http.js`, `client.js`, `store.js`, `info.js`); `app/ui/` is the thin DOM layer (no `innerHTML`, no inline styles); `app/main.js` starts it. Non-secret preferences use `localStorage` in `core/prefs.js` only.
- `tests/`: Deno tests (`*.test.js`, helpers in `helpers.js`). They decode every file in `protocol/fixtures/` through the client's parsers; `contract.test.js` runs only from `tools/test-web-contract.sh`.

```bash
cd web && deno task check && deno task test   # Deno 2: brew install deno (the Pi already has it)
tools/run-fake-hub.sh                         # serves web/app at http://localhost:8765/ (edit a file, reload)
```

First load must stay under 150 KB compressed. `hub/tests/test_web_client.py` checks that, the CSP rules and the no-dependencies rule.
