import ActivityKit
import Foundation
import PiTVKit
import UIKit

/// Starts, updates and ends the lock-screen card while the app runs (E10-S13). Without push the card only learns about changes
/// when the app tells it, so it is refreshed on every real change while the app runs and for the short time iOS keeps it alive
/// after leaving; after that it goes stale on its own (`LiveActivityContent.staleDate`).
@MainActor
final class LiveActivityController {
    static let shared = LiveActivityController()
    private var lastContent: LiveActivityContent?

    static var enabled: Bool { UserDefaults.standard.object(forKey: "liveActivity") as? Bool ?? true }

    func sync(_ playback: PlaybackState?, hubName: String) {
        guard Self.enabled, ActivityAuthorizationInfo().areActivitiesEnabled, let playback,
              let content = LiveActivityContent.make(playback, asOf: Date()) else {
            end()
            return
        }
        let state = PiTVActivityAttributes.ContentState(content: content, message: nil)
        if let activity = Activity<PiTVActivityAttributes>.activities.first {
            guard lastContent.map({ content.needsUpdate(over: $0) }) ?? true else { return }
            lastContent = content
            let id = activity.id
            Task.detached { // ActivityKit's handles are not Sendable: look the card up again by id in the task
                await Activity<PiTVActivityAttributes>.activities.first { $0.id == id }?
                    .update(ActivityContent(state: state, staleDate: content.staleDate))
            }
        } else if UIApplication.shared.applicationState == .active {
            // iOS only lets an app start a card while it is in the foreground.
            lastContent = content
            let pushType: PushType? = PushBuild.available && PushBuild.userOptIn ? .token : nil
            _ = try? Activity.request(attributes: PiTVActivityAttributes(hubName: hubName),
                                      content: ActivityContent(state: state, staleDate: content.staleDate), pushType: pushType)
        }
    }

    private var watching = false

    /// Hands every push token iOS gives out to the registrar: the push-to-start token, and one per card, including a card the hub
    /// started by push while the app was closed (adopted here when the app next runs).
    func watchTokens(registrar: PushRegistrar) {
        guard !watching else { return }
        watching = true
        if #available(iOS 17.2, *) {
            Task.detached {
                for await data in Activity<PiTVActivityAttributes>.pushToStartTokenUpdates { await registrar.startTokenChanged(Self.hex(data)) }
            }
        }
        Task.detached {
            for id in Activity<PiTVActivityAttributes>.activities.map(\.id) { Self.observe(id: id, registrar: registrar) }
            for await activity in Activity<PiTVActivityAttributes>.activityUpdates { Self.observe(id: activity.id, registrar: registrar) }
        }
    }

    private nonisolated static func observe(id: String, registrar: PushRegistrar) {
        Task.detached {
            guard let activity = Activity<PiTVActivityAttributes>.activities.first(where: { $0.id == id }) else { return }
            for await data in activity.pushTokenUpdates { await registrar.cardTokenChanged(activityId: id, hex: hex(data)) }
        }
        Task.detached {
            guard let activity = Activity<PiTVActivityAttributes>.activities.first(where: { $0.id == id }) else { return }
            for await state in activity.activityStateUpdates where state == .ended || state == .dismissed { await registrar.cardEnded(activityId: id) }
        }
    }

    private nonisolated static func hex(_ data: Data) -> String { data.map { String(format: "%02x", $0) }.joined() }

    func end() {
        lastContent = nil
        for id in Activity<PiTVActivityAttributes>.activities.map(\.id) {
            Task.detached { await Activity<PiTVActivityAttributes>.activities.first { $0.id == id }?.end(nil, dismissalPolicy: .immediate) }
        }
    }
}

/// Whether this build can receive Apple push (E10-S14): the entitlement is in (`PITV_PUSH = YES` in `Signing.xcconfig`).
enum PushBuild {
    static var available: Bool { (Bundle.main.infoDictionary?["PiTVPush"] as? String) == "YES" }
    #if DEBUG
    static let environment = "sandbox"
    #else
    static let environment = "production"
    #endif
    static var userOptIn: Bool { UserDefaults.standard.object(forKey: "livePush") as? Bool ?? true }
}

extension AppModel {
    /// Pushes follow the hub's setting, this build and the user's switch; the tokens iOS hands out are passed to the hub.
    func updatePush(reconnected: Bool = false) async {
        await pushRegistrar.setActive(hubEnabled: hubPushEnabled, builtWithPush: PushBuild.available, userOptIn: PushBuild.userOptIn)
        if reconnected { await pushRegistrar.hubReconnected() }
        if hubPushEnabled, PushBuild.available { LiveActivityController.shared.watchTokens(registrar: pushRegistrar) }
    }
}
