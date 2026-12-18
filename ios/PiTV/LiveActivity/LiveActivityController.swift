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
            _ = try? Activity.request(attributes: PiTVActivityAttributes(hubName: hubName),
                                      content: ActivityContent(state: state, staleDate: content.staleDate))
        }
    }

    func end() {
        lastContent = nil
        for id in Activity<PiTVActivityAttributes>.activities.map(\.id) {
            Task.detached { await Activity<PiTVActivityAttributes>.activities.first { $0.id == id }?.end(nil, dismissalPolicy: .immediate) }
        }
    }
}
