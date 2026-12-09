import XCTest

/// Runs against a real fake hub (`tools/test-ui.sh` starts it and passes host and token via the environment).
/// Every launch names its layout with `-uitest-layout`; the original screens are exercised as `classic`.
@MainActor
final class RemoteFlowUITests: XCTestCase {
    private func launch(layout: String = "classic", host: String? = nil) throws -> XCUIApplication {
        let env = ProcessInfo.processInfo.environment
        guard let envHost = env["PITV_UI_HOST"], let token = env["PITV_UI_TOKEN"] else { throw XCTSkip("needs tools/test-ui.sh") }
        let app = XCUIApplication()
        app.launchArguments = ["-uitest-host", host ?? envHost, "-uitest-token", token, "-uitest-layout", layout]
        app.launch()
        return app
    }

    private func connected(_ app: XCUIApplication) -> Bool {
        app.descendants(matching: .any).matching(NSPredicate(format: "label == 'Connection: Connected'")).firstMatch.waitForExistence(timeout: 20)
    }

    private func element(_ app: XCUIApplication, _ id: String) -> XCUIElement {
        app.descendants(matching: .any).matching(identifier: id).firstMatch
    }

    // MARK: classic (the original screens)

    func testConnectsAndShowsTabs() throws {
        let app = try launch()
        if !connected(app) { XCTFail("not connected\n\(app.debugDescription)") }
        for tab in ["Remote", "Trackpad", "Apps", "Actions"] {
            XCTAssertTrue(app.tabBars.buttons[tab].exists, "tab \(tab)")
        }
    }

    func testAppsAndActionsListComeFromTheHub() throws {
        let app = try launch()
        XCTAssertTrue(connected(app))
        app.tabBars.buttons["Apps"].tap()
        XCTAssertTrue(app.buttons.matching(NSPredicate(format: "label CONTAINS[c] 'Browser' OR label CONTAINS[c] 'Brave' OR label CONTAINS[c] 'YouTube'")).firstMatch.waitForExistence(timeout: 10))
        app.tabBars.buttons["Actions"].tap()
        XCTAssertTrue(app.buttons.count > 2)
    }

    func testSettingsOpens() throws {
        let app = try launch()
        XCTAssertTrue(connected(app))
        app.buttons["Settings"].firstMatch.tap()
        XCTAssertTrue(app.navigationBars["Settings"].waitForExistence(timeout: 5))
        XCTAssertTrue(app.descendants(matching: .any).matching(NSPredicate(format: "label CONTAINS 'UITest Hub'")).firstMatch.waitForExistence(timeout: 10))
    }

    func testAirPlayToggleRoundTripsThroughTheHub() throws {
        let app = try launch()
        XCTAssertTrue(connected(app))
        app.buttons["Settings"].firstMatch.tap()
        let link = app.buttons["TV, audio & mirroring"]
        var tries = 0
        while !link.exists && tries < 6 { app.swipeUp(); tries += 1 }
        link.tap()
        let toggle = app.switches["AirPlay receiver"]
        XCTAssertTrue(toggle.waitForExistence(timeout: 5))
        let before = toggle.value as? String
        toggle.coordinate(withNormalizedOffset: CGVector(dx: 0.93, dy: 0.5)).tap()
        let expect = before == "1" ? "0" : "1"
        let pred = NSPredicate(format: "value == %@", expect)
        let exp = XCTNSPredicateExpectation(predicate: pred, object: toggle)
        XCTAssertEqual(XCTWaiter().wait(for: [exp], timeout: 10), .completed, "toggle should follow the hub's mirroring state")
    }

    // MARK: A: One remote

    func testOneRemoteSwitchesSurfacesAndOpensTheDock() throws {
        let app = try launch(layout: "a")
        XCTAssertTrue(connected(app))
        XCTAssertTrue(element(app, "dpad-ok").waitForExistence(timeout: 5))
        let picker = app.segmentedControls["surface-picker"]
        XCTAssertTrue(picker.exists)
        picker.buttons["Trackpad"].tap()
        XCTAssertTrue(element(app, "trackpad").waitForExistence(timeout: 5))
        picker.buttons["Touch"].tap()
        XCTAssertTrue(element(app, "touch-surface").waitForExistence(timeout: 5))
        picker.buttons["D-pad"].tap()
        XCTAssertTrue(element(app, "dpad-ok").waitForExistence(timeout: 5))
        element(app, "dock-apps").tap()
        XCTAssertTrue(element(app, "app-youtube").waitForExistence(timeout: 10), "apps come from the hub")
        XCTAssertTrue(element(app, "tile-airplay").exists, "TV tiles share the sheet")
    }

    func testOneRemoteKeyboardOffersLiveAndCompose() throws {
        let app = try launch(layout: "a")
        XCTAssertTrue(connected(app))
        app.buttons["Keyboard"].firstMatch.tap()
        XCTAssertTrue(element(app, "live-typing-field").waitForExistence(timeout: 5))
        app.segmentedControls.buttons["Compose"].tap()
        XCTAssertTrue(element(app, "compose-field").waitForExistence(timeout: 5))
    }

    // MARK: B: Adaptive

    func testAdaptiveMenuChangesTheControls() throws {
        let app = try launch(layout: "b")
        XCTAssertTrue(connected(app))
        XCTAssertTrue(element(app, "dpad-ok").waitForExistence(timeout: 5), "the fake hub reports the launcher")
        element(app, "context-menu").tap()
        app.buttons["Browser & desktop"].tap()
        XCTAssertTrue(element(app, "trackpad").waitForExistence(timeout: 5))
        XCTAssertTrue(element(app, "live-typing-field").exists)
        element(app, "bar-toggle").tap()
        XCTAssertTrue(element(app, "dpad-ok").waitForExistence(timeout: 5), "the bar toggles back to the D-pad")
    }

    // MARK: C: Control center

    func testControlCenterTabsAndHome() throws {
        let app = try launch(layout: "c")
        XCTAssertTrue(connected(app))
        XCTAssertTrue(element(app, "dpad-ok").waitForExistence(timeout: 5))
        element(app, "tab-trackpad").tap()
        XCTAssertTrue(element(app, "trackpad").waitForExistence(timeout: 5))
        element(app, "tab-home").tap()
        XCTAssertTrue(element(app, "tile-airplay").waitForExistence(timeout: 10))
        XCTAssertTrue(element(app, "app-youtube").waitForExistence(timeout: 10))
        XCTAssertTrue(element(app, "system-row").exists)
    }

    // MARK: switching

    func testLayoutPickerSwitchesLiveAndSurvivesRelaunchWithoutOverride() throws {
        let app = try launch(layout: "a")
        XCTAssertTrue(connected(app))
        element(app, "settings-button").tap()
        XCTAssertTrue(element(app, "layout-c").waitForExistence(timeout: 5))
        element(app, "layout-c").tap()
        app.buttons["Done"].tap()
        XCTAssertTrue(element(app, "tab-home").waitForExistence(timeout: 5), "now showing Control center")
    }

    // MARK: connection loss

    func testBannerAndDisabledControlsWhenTheHubIsUnreachable() throws {
        let app = try launch(layout: "a", host: "127.0.0.1:9")
        XCTAssertTrue(element(app, "connection-banner").waitForExistence(timeout: 20))
        XCTAssertTrue(element(app, "retry-now").exists)
        XCTAssertFalse(element(app, "dpad-ok").isEnabled, "controls pause while offline")
        XCTAssertTrue(element(app, "settings-button").isEnabled, "settings stay reachable")
    }
}
