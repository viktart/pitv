import PiTVKit
import UIKit
import XCTest
@testable import PiTV

@MainActor
final class QuickActionTests: XCTestCase {
    private func store() -> LayoutStore {
        LayoutStore(defaults: UserDefaults(suiteName: "tv.pi.qatests-\(UUID().uuidString)")!)
    }

    func testOneItemPerConceptAndTheCurrentOneIsMarked() {
        let items = QuickActions.items(current: .adaptive)
        XCTAssertEqual(items.map(\.type), ["pitv.layout.a", "pitv.layout.b", "pitv.layout.c", "pitv.layout.d"])
        XCTAssertEqual(items.map(\.localizedTitle), ["One remote", "Adaptive", "Control center", "Adaptive center"])
        XCTAssertEqual(items[1].localizedSubtitle, "Current layout")
        XCTAssertNotEqual(items[0].localizedSubtitle, "Current layout")
    }

    func testChoosingAShortcutSwitchesTheLayout() {
        let s = store()
        let item = QuickActions.item(for: .controlCenter, current: .oneRemote)
        XCTAssertEqual(QuickActions.layout(for: item), .controlCenter)
        XCTAssertTrue(QuickActions.handle(item, store: s))
        XCTAssertEqual(s.layout, .controlCenter)
    }

    func testForeignOrBrokenShortcutsAreIgnored() {
        let s = store()
        XCTAssertFalse(QuickActions.handle(UIApplicationShortcutItem(type: "com.other.thing", localizedTitle: "x"), store: s))
        XCTAssertFalse(QuickActions.handle(UIApplicationShortcutItem(type: "pitv.layout.zzz", localizedTitle: "x"), store: s))
        XCTAssertEqual(s.layout, LayoutStore.defaultLayout)
    }
}

final class IntentOptionTests: XCTestCase {
    func testEveryLayoutOptionMapsToADistinctLayout() {
        XCTAssertEqual(Set(LayoutOption.allCases.map(\.remoteLayout)), Set(RemoteLayout.allCases))
    }

    func testPlayModeOptionsMatchTheProtocolValues() {
        XCTAssertEqual(PlayModeOption.allCases.map(\.playMode), [.auto, .now, .queue, .browser, .app])
    }

    func testFailuresAreReadableAloud() {
        XCTAssertTrue(IntentFailure(.unreachable).message.contains("Wi-Fi"))
        XCTAssertTrue(IntentFailure(.notPaired).message.contains("Pair"))
        XCTAssertEqual(IntentFailure(.hub("Nothing is playing")).message, "Nothing is playing")
    }
}
