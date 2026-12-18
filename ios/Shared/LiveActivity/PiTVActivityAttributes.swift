import ActivityKit
import Foundation
import PiTVKit

/// The lock-screen card for what plays on the TV (E10-S13, ADR-016). Shared by the app and the widget extension.
struct PiTVActivityAttributes: ActivityAttributes {
    struct ContentState: Codable, Hashable {
        var content: LiveActivityContent
        /// "Can't reach Pi TV" after a button press that failed; cleared by the next successful one.
        var message: String?
    }

    var hubName: String
}
