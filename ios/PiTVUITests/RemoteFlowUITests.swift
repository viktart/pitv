import XCTest

/// Runs against a real fake hub (`tools/test-ui.sh` starts it and passes host and token via the environment).
@MainActor
final class RemoteFlowUITests: XCTestCase {
    private func launch() throws -> XCUIApplication {
        let env = ProcessInfo.processInfo.environment
        guard let host = env["PITV_UI_HOST"], let token = env["PITV_UI_TOKEN"] else { throw XCTSkip("needs tools/test-ui.sh") }
        let app = XCUIApplication()
        app.launchArguments = ["-uitest-host", host, "-uitest-token", token]
        app.launch()
        return app
    }

    private func connected(_ app: XCUIApplication) -> Bool {
        app.descendants(matching: .any).matching(NSPredicate(format: "label == 'Connection: Connected'")).firstMatch.waitForExistence(timeout: 20)
    }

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
        let toggle = app.switches["AirPlay receiver"]
        var tries = 0
        while !toggle.exists && tries < 6 { app.swipeUp(); tries += 1 }
        XCTAssertTrue(toggle.waitForExistence(timeout: 5))
        let before = toggle.value as? String
        toggle.coordinate(withNormalizedOffset: CGVector(dx: 0.93, dy: 0.5)).tap()
        let expect = before == "1" ? "0" : "1"
        let pred = NSPredicate(format: "value == %@", expect)
        let exp = XCTNSPredicateExpectation(predicate: pred, object: toggle)
        XCTAssertEqual(XCTWaiter().wait(for: [exp], timeout: 10), .completed, "toggle should follow the hub's mirroring state")
    }
}
