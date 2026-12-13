# Maybe some day

Ideas the owner likes but has parked on purpose. Nothing here is planned, scheduled or blocking, and none of it should be
built unless the owner brings it back. To promote an item, turn it into an epic or story (see `docs/epics/README.md`) and
remove it from here. (Deferred checks are in `docs/check-later.md`; things waiting on the owner are in `docs/owner-todo.md`.)

## Install streaming services from the app

**What:** a button in the apps that adds a streaming service (Netflix, Disney+, Prime Video, HBO Max, Apple TV+ and the like)
to the TV launcher: a tile that opens the service's website full screen in Brave or Chromium, with its own saved browser
profile, chosen from a fixed catalog in the repo so the app can never make the Pi run an arbitrary command (FR-SEC-06).

**Why it is parked (owner, 2026-12-13):** streaming services often do not give the full experience on a Pi. Netflix is about
720p in a Linux browser, some services refuse or cap quality without a hardware-protected Widevine level the Pi does not have,
and DRM apps show black when mirrored. The owner does not use streaming services now.

**What could be done without an account if it comes back:** the catalog, adding and removing a tile, launching a service's
sign-in page full screen, steering it with the phone's D-pad, trackpad and keyboard, and the public Widevine test streams
(Bitmovin, Shaka) that show which security level and resolution the browser gets (this is the E13-S02 spike). Free services
(YouTube, Twitch, Pluto TV, Tubi) can stand in for the window and remote flow.

**What needs an account:** playing a paid title, whether a service accepts this Pi at all, sign-in and two-factor flows, saved
sessions, region and profile quirks. A free trial month would cover it.

**Related:** OQ-07 (which services matter), E13-S02 (DRM per browser), E13 (browser, streaming apps and extras).
