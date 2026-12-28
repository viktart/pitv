import XCTest

/// Real-device end-to-end tests (E17-S04): the real app on the owner's iPhone against the real Pi, checked on the TV.
///
/// Started by `tools/test-e2e.sh --ios`, which creates a test device on the hub, starts the Pi probe and the witness on the
/// Mac and passes them in the environment. Skipped everywhere else (simulator runs, `tools/test-ui.sh`).
/// Tests run in name order; the last one revokes this run's test device.
@MainActor
final class RealPiE2ETests: RealPiE2EBase {
    // MARK: 0 discovery and pairing (only with --pairing)

    func test00_DiscoversAndPairsWithTheCodeFromTheTV() throws {
        guard ProcessInfo.processInfo.environment["PITV_E2E_PAIRING"] == "1" else { throw XCTSkip("run with --pairing") }
        let app = launch(fresh: true)
        let found = app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Pi TV'")).firstMatch
        XCTAssertTrue(found.waitForExistence(timeout: 10), "mDNS discovery should list the Pi within 10 s")
        found.tap()
        let field = app.textFields["Pairing code"]
        XCTAssertTrue(field.waitForExistence(timeout: 10), "the pairing sheet asks for the code")
        field.tap()
        field.typeText("000000")
        XCTAssertTrue(app.staticTexts.matching(NSPredicate(format: "label BEGINSWITH 'Wrong code'")).firstMatch.waitForExistence(timeout: 10),
                      "a wrong code is refused with the attempts left")
        let code = try XCTUnwrap(witness.pairingCode(), "the hub shows a pairing code")
        field.typeText(String(repeating: XCUIKeyboardKey.delete.rawValue, count: 6) + code)
        XCTAssertTrue(waitConnected(app, timeout: 20), "the code from the TV pairs the phone")
        witness.step("pairing", "info", "paired through the TV code flow", screenshot: true)
    }

    // MARK: 1 connection

    func test01_ConnectsToTheRealHubAndListsThisDevice() {
        let app = launchConnected()
        tap("settings-button")
        let me = app.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS 'E2E iPhone'")).firstMatch
        XCTAssertTrue(me.waitForExistence(timeout: 10), "Settings lists this test device from the real hub")
    }

    // MARK: 2–4 remote keys

    func test02_DPadKeysReachTheTV() {
        _ = launchConnected()
        openProbe("iPhone: D-pad")
        for (id, code, gdk) in [("dpad-up", "KEY_UP", "Up"), ("dpad-down", "KEY_DOWN", "Down"), ("dpad-left", "KEY_LEFT", "Left"),
                                ("dpad-right", "KEY_RIGHT", "Right"), ("dpad-ok", "KEY_ENTER", "Return")] {
            let c = witness.cursor()
            tap(id)
            expectTV(["kind": "key", "code": code, "value": "1"], since: c, "\(id) key down")
            expectTV(["kind": "key", "code": code, "value": "0"], since: c, "\(id) key up")
            expectTV(["kind": "win.key", "name": gdk], since: c, "\(id) reaches the focused window")
        }
        let c = witness.cursor()
        tap("Back")
        expectTV(["kind": "key", "code": "KEY_ESC", "value": "1"], since: c, "Back is Esc")
    }

    func test03_TouchSurfaceSwipesAreArrowsAndTapIsOK() {
        let app = launchConnected()
        openProbe("iPhone: touch surface")
        app.segmentedControls["surface-picker"].buttons["Touch"].tap()
        let surface = el("touch-surface")
        XCTAssertTrue(surface.waitForExistence(timeout: 5))
        for (swipe, code) in [({ surface.swipeRight() }, "KEY_RIGHT"), ({ surface.swipeLeft() }, "KEY_LEFT"),
                              ({ surface.swipeUp() }, "KEY_UP"), ({ surface.swipeDown() }, "KEY_DOWN")] as [(() -> Void, String)] {
            let c = witness.cursor()
            swipe()
            expectTV(["kind": "key", "code": code, "value": "1"], since: c, "swipe → \(code)")
        }
        let c = witness.cursor()
        surface.tap()
        expectTV(["kind": "key", "code": "KEY_ENTER", "value": "1"], since: c, "tap → OK")
    }

    func test04_HomeAndDesktopChangeWhatTheTVShows() {
        _ = launchConnected()
        tap("Home")
        expectHub("foreground.app", ["equals": "launcher"], "Home shows the launcher")
        witness.step("home", "info", "launcher", screenshot: true)
        tap("dock-apps")
        tap("app-desktop")
        expectHub("foreground.app", ["equals": "desktop"], "Desktop shows the desktop")
        witness.step("desktop", "info", "desktop", screenshot: true)
        if el("dock-apps").exists == false { app.swipeDown() }
        tap("Home")
        expectHub("foreground.app", ["equals": "launcher"], "Home returns to the launcher")
    }

    // MARK: 5 volume

    func test05_VolumeButtonsChangeTheRealSink() throws {
        _ = launchConnected()
        let start = try XCTUnwrap(witness.piVolume()?.percent, "wpctl reports the sink volume")
        let (first, second) = start > 90 ? ("volume-down", "volume-up") : ("volume-up", "volume-down")
        let expected = start > 90 ? start - 5 : start + 5
        tap(first)
        XCTAssertTrue(poll(5) { witness.piVolume()?.percent == expected },
                      "\(first): PipeWire volume \(start) → \(expected), is \(String(describing: witness.piVolume()))")
        tap(second)
        XCTAssertTrue(poll(5) { witness.piVolume()?.percent == start }, "\(second): back to \(start)")
        // Mute is a toggle and the Pi may already be muted, so assert on the flip, not on "muted".
        let startMuted = try XCTUnwrap(witness.piVolume()?.muted, "wpctl reports the mute state")
        tap("volume-mute")
        XCTAssertTrue(poll(5) { witness.piVolume()?.muted == !startMuted }, "mute toggles the real sink (was muted=\(startMuted))")
        tap("volume-mute")
        XCTAssertTrue(poll(5) { witness.piVolume()?.muted == startMuted }, "mute toggles back to muted=\(startMuted)")
    }

    // MARK: 6–8 playback

    func test06_PastedLinkPlaysOnTheTV() {
        let app = launchConnected()
        witness.hubCmd("playback", ["op": "stop"])
        UIPasteboard.general.string = "Watch this: \(witness.videoURL)"
        let paste = el("paste-link").exists ? el("paste-link") : app.buttons["Paste"]
        XCTAssertTrue(paste.waitForExistence(timeout: 10), "the Paste link button is shown while nothing plays")
        let t0 = Date()
        paste.tap()
        witness.markPlayed()
        expectHub("playback.status", ["equals": "playing"], timeout: 60, "yt-dlp + mpv play the pasted link")
        witness.step("handoff", "info", String(format: "playing after %.1f s", Date().timeIntervalSince(t0)), screenshot: true)
        XCTAssertTrue(el("mini-player").waitForExistence(timeout: 10), "the mini player appears")
        expectHub("foreground.app", ["equals": "mpv"], "mpv is in front on the TV")
    }

    /// E13-S10: a YouTube link sent with mode `app` (what "Open in YouTube" sends) opens the YouTube app on the TV; Home silences it.
    /// The share sheet's button order is checked by hand (testing.md 5.3): XCUITest cannot drive a share extension.
    func test06b_YouTubeLinkOpensInTheYouTubeApp() {
        _ = launchConnected()
        witness.hubCmd("playback", ["op": "stop"])
        let t0 = Date()
        witness.hubCmd("play", ["url": witness.videoURL, "mode": "app", "source": "e2e"])
        expectHub("foreground.app", ["equals": "youtube"], timeout: 40, "the YouTube app is in front on the TV")
        XCTAssertTrue(poll(40) { witness.piMedia("vacuumtube") == "Playing" }, "the app plays")
        witness.step("youtube-app", "info", String(format: "in front after %.1f s", Date().timeIntervalSince(t0)), screenshot: true)
        witness.hubCmd("nav", ["to": "home"])
        expectHub("foreground.app", ["equals": "launcher"], timeout: 10, "Home brings the launcher back")
        XCTAssertTrue(poll(5) { witness.piMedia("vacuumtube") == "Paused" }, "Home silenced the app")
        witness.hubCmd("close_app", ["app": "youtube"])
    }

    /// E13-S12: the video of the YouTube app is in Now Playing: the phone's strip pauses and plays it, and a seek lands. An ad at
    /// the start of the clip can make this fail; run it again.
    func test06c_YouTubeAppControls() {
        let app = launchConnected()
        witness.hubCmd("playback", ["op": "stop"])
        witness.hubCmd("play", ["url": witness.videoURL, "mode": "app", "source": "e2e"])
        expectHub("playback.player", ["equals": "app"], timeout: 60, "the app's video is what plays")
        expectHub("playback.status", ["equals": "playing"], timeout: 30, "and it is playing")
        XCTAssertTrue(el("app-strip-title").waitForExistence(timeout: 10), "the strip shows the video\n\(app.debugDescription)")
        witness.step("youtube-app-strip", "info", "the strip is up", screenshot: true)
        tap("app-play")
        XCTAssertTrue(poll(5) { witness.piMedia("vacuumtube") == "Paused" }, "the strip paused the app")
        witness.hubCmd("playback", ["op": "seek_to", "value": 120])
        XCTAssertTrue(poll(10) { abs((witness.hubDouble("playback.position") ?? 0) - 120) <= 5 }, "the position is at 2:00")
        tap("app-play")
        XCTAssertTrue(poll(5) { witness.piMedia("vacuumtube") == "Playing" }, "and plays again")
        witness.hubCmd("nav", ["to": "home"])
        expectHub("foreground.app", ["equals": "launcher"], timeout: 10, "Home brings the launcher back")
        witness.hubCmd("close_app", ["app": "youtube"])
    }

    func test07_NowPlayingControlsRealMpv() throws {
        ensurePlaying()
        let app = launchConnected()
        tap("mini-player")
        let forward = app.buttons["Forward 10 seconds"]
        XCTAssertTrue(forward.waitForExistence(timeout: 10), "the player sheet opens")

        let pause = app.buttons.matching(identifier: "play-pause").allElementsBoundByIndex.last { $0.isHittable }
        try XCTUnwrap(pause).tap()
        expectHub("playback.paused", ["equals": "true"], "Pause pauses mpv")
        try XCTUnwrap(app.buttons.matching(identifier: "play-pause").allElementsBoundByIndex.last { $0.isHittable }).tap()
        expectHub("playback.paused", ["equals": "false"], "Play resumes mpv")

        let before = witness.hubDouble("playback.position") ?? 0
        forward.tap()
        expectHub("playback.position", ["gt": String(before + 7)], "+10 s seeks mpv forward")
        app.buttons["Back 10 seconds"].tap()
        expectHub("playback.position", ["lt": String(before + 7)], "−10 s seeks back")

        app.buttons["Speed 1.25 times"].tap()
        expectHub("playback.speed", ["equals": "1.25"], "speed 1.25×")
        app.buttons["Speed 1 times"].tap()
        expectHub("playback.speed", ["equals": "1.0"], "speed back to 1×")

        witness.hubCmd("play", ["url": witness.queueURL, "mode": "queue", "source": "e2e"])
        XCTAssertTrue(app.staticTexts.matching(NSPredicate(format: "label CONTAINS '1 in queue'")).firstMatch.waitForExistence(timeout: 30),
                      "the queued link shows in Up next")
        tap("up-next")
        app.buttons["Clear"].tap()
        expectHub("playback.queue", ["len": "0"], "Clear empties the real queue")

        app.buttons["More"].tap()
        app.buttons["Stop playback"].tap()
        expectHub("playback.status", ["equals": "idle"], "Stop ends playback")
        XCTAssertTrue(poll(10) { !self.el("mini-player").exists }, "the mini player goes away")
    }

    // MARK: 9 trackpad

    func test08_TrackpadMovesClicksAndRightClicks() throws {
        let app = launchConnected()
        openProbe("iPhone: trackpad")
        app.segmentedControls["surface-picker"].buttons["Trackpad"].tap()
        let pad = el("trackpad")
        XCTAssertTrue(pad.waitForExistence(timeout: 5))

        for direction in ["right", "left", "down", "up"] {
            let (axis, sign) = direction == "right" || direction == "left" ? ("dx", direction == "right" ? 1.0 : -1.0)
                                                                           : ("dy", direction == "down" ? 1.0 : -1.0)
            let c = witness.cursor()
            switch direction {
            case "right": pad.swipeRight()
            case "left": pad.swipeLeft()
            case "down": pad.swipeDown()
            default: pad.swipeUp()
            }
            Thread.sleep(forTimeInterval: 0.6)
            let total = witness.events(since: c, kind: "motion").reduce(0.0) { $0 + (($1[axis] as? Double) ?? 0) }
            XCTAssertGreaterThan(total * sign, 20, "the pointer on the TV moves with the finger (\(axis) total \(total))")
        }
        var c = witness.cursor()
        pad.tap()
        expectTV(["kind": "key", "code": "BTN_LEFT", "value": "1"], since: c, "tap → left button")
        expectTV(["kind": "win.click", "button": "1"], since: c, "the click lands in the TV window")
        c = witness.cursor()
        pad.twoFingerTap()
        expectTV(["kind": "key", "code": "BTN_RIGHT", "value": "1"], since: c, "two-finger tap → right button")
        expectTV(["kind": "win.click", "button": "3"], since: c, "the right click lands in the TV window")
        witness.step("trackpad", "info", "two-finger scroll is a guided check (XCUITest has no two-finger drag)")
    }

    // MARK: 10–11 keyboard

    func test09_LiveKeyboardTypesExactlyOnTheTV() {
        _ = launchConnected()
        openProbe("iPhone: keyboard (Live)")
        tap("Keyboard")
        let field = el("live-typing-field")
        XCTAssertTrue(field.waitForExistence(timeout: 5))
        field.tap()
        var c = witness.cursor()
        field.typeText("zażółć gęślą jaźń")
        expectTV(["kind": "win.text", "text": "zażółć gęślą jaźń"], since: c, timeout: 20, "Polish text arrives exactly")
        c = witness.cursor()
        field.typeText(XCUIKeyboardKey.delete.rawValue)
        expectTV(["kind": "win.text", "text": "zażółć gęślą jaź"], since: c, "delete sends one Backspace")
        c = witness.cursor()
        field.typeText("\n")
        expectTV(["kind": "key", "code": "KEY_ENTER", "value": "1"], since: c, "Return sends Enter")
    }

    func test10_ComposeSendsTheWholeTextWithEmoji() {
        let app = launchConnected()
        openProbe("iPhone: keyboard (Compose)")
        tap("Keyboard")
        app.segmentedControls.buttons["Compose"].tap()
        let field = el("compose-field")
        XCTAssertTrue(field.waitForExistence(timeout: 5))
        field.tap()
        field.typeText("Pi TV ✓ żółw 👍")
        let c = witness.cursor()
        tap("compose-send")
        expectTV(["kind": "win.text", "text": "Pi TV ✓ żółw 👍"], since: c, timeout: 20, "Compose text with emoji arrives exactly")
    }

    // MARK: 12–14 apps, actions, TV & audio

    func test11_BrowserLaunchesAndClosesOnThePi() throws {
        if witness.piProc("brave") { throw XCTSkip("Brave is already open on the TV; not closing the owner's browser") }
        let app = launchConnected()
        tap("dock-apps")
        tap("app-browser")
        XCTAssertTrue(poll(30) { self.witness.piProc("brave") }, "Brave starts on the Pi")
        expectHub("foreground.app", ["in": "browser,brave"], timeout: 30, "the browser is in front")
        witness.step("browser", "info", "Brave in front", screenshot: true)
        if !el("app-browser").exists { tap("dock-apps") }
        let tile = el("app-browser")
        XCTAssertTrue(poll(15) { tile.label.contains("running") }, "the tile shows Running")
        tile.press(forDuration: 1.0)
        app.buttons["Close"].firstMatch.tap()
        XCTAssertTrue(poll(15) { !self.witness.piProc("brave") }, "Close closes Brave on the Pi")
    }

    /// E13-S11: a video in a web page. The test page on the Pi plays by itself (muted); a subtitle picked on the phone is on in the page.
    func test11b_PageVideoTrackMenus() throws {
        if witness.piProc("brave") { throw XCTSkip("Brave is already open on the TV; not adding a tab to the owner's browser") }
        let app = launchConnected()
        defer { witness.closePageVideo() }
        XCTAssertTrue(witness.openPageVideo(), "the test page plays in Brave on the TV")
        expectHub("playback.player", ["equals": "page"], timeout: 10, "the page video is what plays")
        tap("mini-player")
        tap("track-menu-subtitles")
        app.buttons["Polski"].firstMatch.tap()
        XCTAssertTrue(poll(15) { self.witness.pageSubtitle() == "Polski" }, "the page switched its subtitles")
        witness.step("page-video", "info", "Polish subtitles on in the page", screenshot: true)
    }

    func test12_ConfirmActionAsksFirstAndRunsOnThePi() throws {
        let app = launchConnected()
        tap("dock-actions")
        // tools/test-e2e.sh adds it for the run, unless the Pi has an actions.yaml of its own.
        if !app.buttons["action-e2e-confirm"].waitForExistence(timeout: 5) { throw XCTSkip("the Pi has no e2e-confirm action") }
        tap("action-e2e-confirm")
        XCTAssertTrue(app.buttons["Cancel"].waitForExistence(timeout: 5), "a confirm action asks first")
        var c = witness.cursor()
        app.buttons["Cancel"].tap()
        let (ran, _) = witness.waitTV(["kind": "hub.action_finished"], since: c, timeout: 3)
        XCTAssertNil(ran, "Cancel runs nothing")
        tap("action-e2e-confirm")
        c = witness.cursor()
        let run = app.buttons.matching(NSPredicate(format: "label == 'E2E confirm'")).allElementsBoundByIndex.last { $0.isHittable }
        try XCTUnwrap(run, "the dialog has an E2E confirm button").tap()
        expectTV(["kind": "hub.action_finished", "data.id": "e2e-confirm"], since: c, timeout: 15, "the action runs on the Pi")
    }

    func test13_AirPlaySwitchStartsAndStopsTheReceiver() {
        _ = launchConnected()
        let initially = witness.hubBool("mirroring.airplay.enabled") ?? false
        tap("dock-tv")
        tap("tile-airplay")
        expectHub("mirroring.airplay.enabled", ["equals": String(!initially)], "the AirPlay tile toggles the receiver")
        XCTAssertTrue(poll(10) { self.witness.piProc("uxplay") == !initially }, "uxplay process follows")
        tap("tile-airplay")
        expectHub("mirroring.airplay.enabled", ["equals": String(initially)], "and back")
        XCTAssertTrue(poll(10) { self.witness.piProc("uxplay") == initially }, "uxplay process follows back")
    }

    // MARK: 15–16 resilience

    func test14_ReconnectsAfterTheHubRestarts() {
        let app = launchConnected()
        let restart = witness.restartHub()
        XCTAssertTrue(restart.up, "the hub comes back")
        let t0 = Date()
        XCTAssertTrue(waitConnected(app, timeout: 20), "the app reconnects by itself")
        let detail = String(format: "hub restart %.1f s, app connected %.1f s after the hub was up", restart.seconds, Date().timeIntervalSince(t0))
        witness.step("reconnect", "info", detail)
        openProbe("iPhone: after reconnect")
        let c = witness.cursor()
        tap("dpad-right")
        expectTV(["kind": "key", "code": "KEY_RIGHT", "value": "1"], since: c, timeout: 10, "keys work on the new session")
    }

    func test99_RevokedDeviceLeavesTheRemote() {
        let app = launchConnected()
        witness.revokeSelf()
        XCTAssertTrue(app.alerts["Pairing removed"].waitForExistence(timeout: 15), "the app says this phone was removed")
        app.alerts["Pairing removed"].buttons["OK"].tap()
    }
}
