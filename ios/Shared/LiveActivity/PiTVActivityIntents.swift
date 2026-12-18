import ActivityKit
import AppIntents
import Foundation
import PiTVKit

// The five buttons on the card. Each is a LiveActivityIntent: it runs in the app's process without opening it, sends the command
// through the same short-lived connection Shortcuts use, reads the hub's state and updates the card.

enum ActivityRunner {
    static func perform(_ command: LiveActivityCommand) async {
        await apply(await update(for: command))
    }

    private static func update(for command: LiveActivityCommand) async -> LiveActivityUpdate {
        let info = Bundle.main.infoDictionary
        let prefs = PrefsStore(suite: info?["PiTVAppGroup"] as? String)
        let keychainGroup = (info?["PiTVKeychainGroup"] as? String).flatMap { $0.hasPrefix("$") ? nil : $0 }
        guard let hub = prefs.lastHubId.flatMap({ id in prefs.hubs.first { $0.id == id } }) ?? prefs.hubs.first else {
            return .failed(OneShotError.notPaired.message)
        }
        let tokens = KeychainTokenStore(accessGroup: keychainGroup)
        return await LiveActivityRunner.run(
            command,
            send: { cmd, args in try await OneShot(tokens: tokens).send(cmd, args, to: hub) },
            readState: {
                guard let token = tokens.token(hubId: hub.id) else { throw OneShotError.notPaired }
                return try await HubHTTP(base: hub.httpBase, token: token, fetch: HubHTTP.pinned(hub.tlsFingerprint)).state()
            }
        )
    }

    @MainActor
    static func apply(_ update: LiveActivityUpdate) async {
        for activity in Activity<PiTVActivityAttributes>.activities {
            let current = activity.content
            switch update {
            case .content(let c):
                await activity.update(ActivityContent(state: .init(content: c, message: nil), staleDate: c.staleDate))
            case .ended:
                await activity.end(nil, dismissalPolicy: .immediate)
            case .failed(let message):
                await activity.update(ActivityContent(state: .init(content: current.state.content, message: message), staleDate: current.staleDate))
            }
        }
    }
}

struct SeekBackActivityIntent: LiveActivityIntent {
    static let title: LocalizedStringResource = "Back 10 seconds"
    static let isDiscoverable = false
    func perform() async throws -> some IntentResult { await ActivityRunner.perform(.back); return .result() }
}

struct PlayPauseActivityIntent: LiveActivityIntent {
    static let title: LocalizedStringResource = "Play or pause"
    static let isDiscoverable = false
    func perform() async throws -> some IntentResult { await ActivityRunner.perform(.playPause); return .result() }
}

struct SeekForwardActivityIntent: LiveActivityIntent {
    static let title: LocalizedStringResource = "Forward 10 seconds"
    static let isDiscoverable = false
    func perform() async throws -> some IntentResult { await ActivityRunner.perform(.forward); return .result() }
}

struct VolumeDownActivityIntent: LiveActivityIntent {
    static let title: LocalizedStringResource = "Volume down"
    static let isDiscoverable = false
    func perform() async throws -> some IntentResult { await ActivityRunner.perform(.volumeDown); return .result() }
}

struct VolumeUpActivityIntent: LiveActivityIntent {
    static let title: LocalizedStringResource = "Volume up"
    static let isDiscoverable = false
    func perform() async throws -> some IntentResult { await ActivityRunner.perform(.volumeUp); return .result() }
}
