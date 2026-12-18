import XCTest

/// Setup, teardown and helpers shared by the real-device end-to-end tests (E17); see `RealPiE2ETests`.
@MainActor
class RealPiE2EBase: XCTestCase {
    var witness: E2EWitness!
    var app: XCUIApplication!

    override func setUp() async throws {
        continueAfterFailure = false
        let env = ProcessInfo.processInfo.environment
        guard let url = env["PITV_E2E_WITNESS"].flatMap(URL.init(string:)), let token = env["PITV_E2E_TOKEN"] else {
            throw XCTSkip("needs tools/test-e2e.sh (real Pi + witness)")
        }
        witness = E2EWitness(base: url, token: token)
        try witness.waitReachable(allowLocalNetwork: allowLocalNetworkAlert)
        witness.step(name, "start")
    }

    override func tearDown() async throws {
        guard let witness else { return }
        let failed = !(testRun?.hasSucceeded ?? true)
        if let app, failed {
            let shot = XCTAttachment(screenshot: app.screenshot())
            shot.name = "phone at failure"
            shot.lifetime = .keepAlways
            add(shot)
        }
        witness.step(name, failed ? "fail" : "pass", failed ? (testRun?.failureCount).map { "\($0) failure(s)" } ?? "" : "")
    }

    // MARK: helpers

    func launch(fresh: Bool = false) -> XCUIApplication {
        let env = ProcessInfo.processInfo.environment
        let app = XCUIApplication()
        if fresh {
            app.launchArguments = ["-uitest-fresh", "-uitest-layout", "a"]
        } else {
            app.launchArguments = ["-uitest-host", env["PITV_UI_HOST"] ?? "", "-uitest-token", env["PITV_UI_TOKEN"] ?? "", "-uitest-layout", "a"]
        }
        app.launch()
        self.app = app
        return app
    }

    func launchConnected() -> XCUIApplication {
        let app = launch()
        XCTAssertTrue(waitConnected(app, timeout: 20), "the app should connect to the real hub\n\(app.debugDescription)")
        return app
    }

    func waitConnected(_ app: XCUIApplication, timeout: TimeInterval) -> Bool {
        app.descendants(matching: .any).matching(NSPredicate(format: "label == 'Connection: Connected'")).firstMatch.waitForExistence(timeout: timeout)
    }

    func el(_ id: String) -> XCUIElement { app.descendants(matching: .any).matching(identifier: id).firstMatch }

    func tap(_ id: String, timeout: TimeInterval = 10, file: StaticString = #filePath, line: UInt = #line) {
        let e = el(id)
        XCTAssertTrue(e.waitForExistence(timeout: timeout), "no '\(id)' on screen", file: file, line: line)
        e.tap()
    }

    /// Taps the right-hand button ("Allow" / "OK" / "Zezwól", whatever the phone's language) of a system alert such as the
    /// Local Network prompt the runner app triggers the first time it talks to the Mac.
    func allowLocalNetworkAlert() {
        let alert = XCUIApplication(bundleIdentifier: "com.apple.springboard").alerts.firstMatch
        guard alert.exists else { return }
        let buttons = alert.buttons
        buttons.element(boundBy: max(0, buttons.count - 1)).tap()
    }

    /// Opens the full-screen probe window on the TV (a focused text field), so keys, text and clicks land somewhere safe.
    func openProbe(_ caption: String) {
        XCTAssertTrue(witness.openProbe(caption), "the probe window on the TV did not take focus")
    }

    /// Waits for a TV event and fails with what the TV did see instead.
    @discardableResult
    func expectTV(_ filters: [String: String], since: Int, timeout: TimeInterval = 10, _ what: String,
                  file: StaticString = #filePath, line: UInt = #line) -> [String: Any]? {
        let (hit, seen) = witness.waitTV(filters, since: since, timeout: timeout)
        if hit == nil { XCTFail("\(what): not seen on the TV within \(Int(timeout)) s. Seen: \(seen)", file: file, line: line) }
        return hit
    }

    func expectHub(_ path: String, _ cond: [String: String], timeout: TimeInterval = 15, _ what: String,
                   file: StaticString = #filePath, line: UInt = #line) {
        let (ok, last) = witness.waitHub(path, cond, timeout: timeout)
        if !ok { XCTFail("\(what): hub \(path) is \(String(describing: last)), wanted \(cond)", file: file, line: line) }
    }

    func poll(_ timeout: TimeInterval, _ cond: () -> Bool) -> Bool {
        let deadline = Date().addingTimeInterval(timeout)
        while Date() < deadline {
            if cond() { return true }
            Thread.sleep(forTimeInterval: 0.3)
        }
        return cond()
    }

    func ensurePlaying() {
        if (witness.hubState()?["playback"] as? [String: Any])?["status"] as? String == "playing" { return }
        witness.hubCmd("play", ["url": witness.videoURL, "mode": "now", "source": "e2e"])
        expectHub("playback.status", ["equals": "playing"], timeout: 60, "the test video plays")
    }
}
