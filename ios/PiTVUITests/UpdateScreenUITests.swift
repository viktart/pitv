import Network
import XCTest

/// E09-S04: a hub that speaks another protocol version gets a screen that says what to update. The "hub" is a listener in
/// this test that answers every request with its `/api/v1/info`, so it needs no fake hub.
@MainActor
final class UpdateScreenUITests: XCTestCase {
    private var listener: NWListener?

    override func tearDown() async throws { listener?.cancel() }

    private func oldHub(api: Int, minClientApi: Int) throws -> XCUIApplication {
        let body = #"{"id":"old","name":"Old Pi TV","version":"9.9.9","api":\#(api),"min_client_api":\#(minClientApi),"tls":false}"#
        let reply = "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: \(body.utf8.count)\r\n"
            + "Connection: close\r\n\r\n\(body)"
        let listener = try NWListener(using: .tcp, on: .any)
        self.listener = listener
        let ready = expectation(description: "listening")
        listener.stateUpdateHandler = { if case .ready = $0 { ready.fulfill() } }
        listener.newConnectionHandler = { connection in
            connection.start(queue: .global())
            connection.receive(minimumIncompleteLength: 1, maximumLength: 8192) { _, _, _, _ in
                connection.send(content: Data(reply.utf8), completion: .contentProcessed { _ in connection.cancel() })
            }
        }
        listener.start(queue: .global())
        wait(for: [ready], timeout: 5)
        let port = try XCTUnwrap(listener.port?.rawValue)
        let app = XCUIApplication()
        app.launchArguments = ["-uitest-host", "127.0.0.1:\(port)", "-uitest-token", "not-a-real-token", "-uitest-layout", "a"]
        app.launch()
        return app
    }

    func testAHubThatNeedsANewerApp() throws {
        let app = try oldHub(api: 99, minClientApi: 99)
        XCTAssertTrue(app.staticTexts["Update the app"].waitForExistence(timeout: 20), app.debugDescription)
        XCTAssertTrue(app.buttons["Try again"].exists)
        XCTAssertTrue(app.buttons["Forget this TV"].exists)
    }

    func testAHubOlderThanThisApp() throws {
        let app = try oldHub(api: 0, minClientApi: 0)
        XCTAssertTrue(app.staticTexts["Update the hub"].waitForExistence(timeout: 20), app.debugDescription)
    }
}
