# Check in future versions

Checks that were deferred on purpose: they are not blocking anything, and nobody is waiting on them. Look at this list when
a new version of the app or the web client is about to ship, or when you have the phones to hand and a spare minute. Tick or
delete items when done. (Things that block work are in `docs/owner-todo.md`.)

## E15 web client

- [ ] **Screen readers (E15-S11):** with VoiceOver (iPhone, Safari) and TalkBack (Android, Chrome), every button on the Remote
  screen can be reached and operated, and is announced by a sensible name ("Up", "Volume up"), never just "button". The
  browser tests already check that every control has an accessible name in WebKit and Chromium; this is the real-device check.
- [ ] **Load time (E15-S11):** the page is interactive within about a second of opening `http://pitv.local:8765/` on the LAN,
  on both phones. Local headless browsers load it in well under a second.
