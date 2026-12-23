import AppIntents
import Foundation
import PiTVKit

// Shortcuts and Siri (FR-APP-10): Send URL, Play/Pause, Home, and a way to change the layout from an automation.
// They run in the app's process without showing UI, talk to the hub the phone used last, and say what went wrong
// in words Siri can read out.

/// What Siri and Shortcuts show when an intent fails.
struct IntentFailure: Error, CustomLocalizedStringResourceConvertible {
    let message: String
    init(_ error: OneShotError) { message = error.message }
    var localizedStringResource: LocalizedStringResource { LocalizedStringResource(stringLiteral: message) }

    /// Runs an intent body, turning hub errors into something that can be read out.
    static func run<T>(_ body: () async throws -> T) async throws -> T {
        do { return try await body() } catch let e as OneShotError { throw IntentFailure(e) }
    }
}

/// The hub and tokens an intent talks to: the one the app used last, found the same way the share extension finds it.
struct IntentHub: Sendable {
    let hub: HubRecord
    let tokens: TokenStore

    static func load() throws -> IntentHub {
        let info = Bundle.main.infoDictionary
        let prefs = PrefsStore(suite: info?["PiTVAppGroup"] as? String)
        let keychainGroup = (info?["PiTVKeychainGroup"] as? String).flatMap { $0.hasPrefix("$") ? nil : $0 }
        guard let hub = prefs.lastHubId.flatMap({ id in prefs.hubs.first { $0.id == id } }) ?? prefs.hubs.first else { throw OneShotError.notPaired }
        return IntentHub(hub: hub, tokens: KeychainTokenStore(accessGroup: keychainGroup))
    }

    func send(_ cmd: String, _ args: JSONValue) async throws {
        try await OneShot(tokens: tokens).send(cmd, args, to: hub)
    }
}

struct PlayPauseIntent: AppIntent {
    static let title: LocalizedStringResource = "Play or pause Pi TV"
    static let description = IntentDescription("Plays or pauses the video on your TV. If nothing is loaded in the player, it sends the media key instead.")

    func perform() async throws -> some IntentResult {
        try await IntentFailure.run {
            let target = try IntentHub.load()
            do {
                try await target.send("playback", .object(["op": "toggle"]))
            } catch OneShotError.hub {
                try await target.send("key", .object(["key": "playpause"]))
            }
        }
        return .result()
    }
}

struct PiTVHomeIntent: AppIntent {
    static let title: LocalizedStringResource = "Pi TV home"
    static let description = IntentDescription("Goes back to the Pi TV launcher on your TV.")

    func perform() async throws -> some IntentResult {
        try await IntentFailure.run { try await IntentHub.load().send("nav", .object(["to": "home"])) }
        return .result()
    }
}

enum PlayModeOption: String, AppEnum {
    case auto, now, queue, browser, app

    static let typeDisplayRepresentation: TypeDisplayRepresentation = "Play mode"
    static let caseDisplayRepresentations: [PlayModeOption: DisplayRepresentation] = [
        .auto: "Automatic", .now: "Play now", .queue: "Add to queue", .browser: "Open in browser", .app: "YouTube app (YouTube links)",
    ]

    var playMode: PlayMode { PlayMode(rawValue: rawValue) ?? .auto }
}

struct SendURLIntent: AppIntent {
    static let title: LocalizedStringResource = "Send URL to Pi TV"
    static let description = IntentDescription("Plays a link on your TV, adds it to the queue, or opens it in the browser.")

    @Parameter(title: "URL") var url: URL
    @Parameter(title: "Mode", default: .auto) var mode: PlayModeOption

    static var parameterSummary: some ParameterSummary { Summary("Send \(\.$url) to Pi TV (\(\.$mode))") }

    func perform() async throws -> some IntentResult & ProvidesDialog {
        let target = try await IntentFailure.run { try IntentHub.load() }
        switch await ShareService(tokens: target.tokens).send(url: url, mode: mode.playMode, to: target.hub) {
        case .sent: return .result(dialog: "Sent to \(target.hub.name).")
        case .needsRepair: throw IntentFailure(.revoked)
        case .unreachable: throw IntentFailure(.unreachable)
        case .rejected(let message): throw IntentFailure(.hub(message))
        }
    }
}

enum LayoutOption: String, AppEnum {
    case oneRemote, adaptive, controlCenter, adaptiveCenter, classic

    static let typeDisplayRepresentation: TypeDisplayRepresentation = "Layout"
    static let caseDisplayRepresentations: [LayoutOption: DisplayRepresentation] = [
        .oneRemote: "One remote", .adaptive: "Adaptive", .controlCenter: "Control center",
        .adaptiveCenter: "Adaptive center", .classic: "Classic",
    ]

    var remoteLayout: RemoteLayout {
        switch self {
        case .oneRemote: .oneRemote
        case .adaptive: .adaptive
        case .controlCenter: .controlCenter
        case .adaptiveCenter: .adaptiveCenter
        case .classic: .classic
        }
    }
}

struct SetLayoutIntent: AppIntent {
    static let title: LocalizedStringResource = "Set Pi TV layout"
    static let description = IntentDescription("Switches the Pi TV app to another layout.")

    @Parameter(title: "Layout") var layout: LayoutOption

    static var parameterSummary: some ParameterSummary { Summary("Set Pi TV layout to \(\.$layout)") }

    @MainActor func perform() async throws -> some IntentResult & ProvidesDialog {
        LayoutStore.shared.layout = layout.remoteLayout
        return .result(dialog: "Pi TV now uses the \(layout.remoteLayout.title) layout.")
    }
}

struct PiTVShortcuts: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(intent: PlayPauseIntent(), phrases: ["Play or pause \(.applicationName)", "Toggle \(.applicationName)"],
                    shortTitle: "Play/Pause", systemImageName: "playpause.fill")
        AppShortcut(intent: PiTVHomeIntent(), phrases: ["\(.applicationName) home", "Go home on \(.applicationName)"],
                    shortTitle: "Home", systemImageName: "house")
        AppShortcut(intent: SendURLIntent(), phrases: ["Send a link to \(.applicationName)"],
                    shortTitle: "Send URL", systemImageName: "paperplane")
        AppShortcut(intent: SetLayoutIntent(), phrases: ["Change \(.applicationName) layout"],
                    shortTitle: "Set layout", systemImageName: "rectangle.3.group")
    }
}
