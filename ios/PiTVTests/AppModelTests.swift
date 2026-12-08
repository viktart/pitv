import PiTVKit
import XCTest
@testable import PiTV

@MainActor
final class AppModelTests: XCTestCase {
    func testStartsUnpairedWithoutToken() {
        let prefs = PrefsStore(suite: "tv.pi.apptests-\(UUID().uuidString)")
        prefs.upsert(HubRecord(id: "h", name: "Pi TV", host: "pitv.local")); prefs.lastHubId = "h"
        let model = AppModel(tokens: InMemoryTokenStore(), prefs: prefs)
        XCTAssertEqual(model.current?.id, "h")
        XCTAssertFalse(model.isPaired)
    }

    func testPairedWhenTokenStored() throws {
        let tokens = InMemoryTokenStore(); try tokens.saveToken("t", hubId: "h")
        let prefs = PrefsStore(suite: "tv.pi.apptests-\(UUID().uuidString)")
        prefs.upsert(HubRecord(id: "h", name: "Pi TV", host: "pitv.local")); prefs.lastHubId = "h"
        XCTAssertTrue(AppModel(tokens: tokens, prefs: prefs).isPaired)
    }
}
