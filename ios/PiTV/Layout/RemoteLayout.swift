import Foundation
import Observation

/// The app's selectable layouts. `classic` is the original four-tab app, kept as a baseline while the others are compared.
enum RemoteLayout: String, CaseIterable, Identifiable, Sendable {
    case classic
    case oneRemote = "a"
    case adaptive = "b"
    case controlCenter = "c"
    case adaptiveCenter = "d"

    var id: String { rawValue }

    /// The redesign concepts, in the order the quick actions list them.
    static let concepts: [RemoteLayout] = [.oneRemote, .adaptive, .controlCenter, .adaptiveCenter]

    var title: String {
        switch self {
        case .classic: "Classic"
        case .oneRemote: "One remote"
        case .adaptive: "Adaptive"
        case .controlCenter: "Control center"
        case .adaptiveCenter: "Adaptive center"
        }
    }

    var summary: String {
        switch self {
        case .classic: "The original tabs: Remote, Trackpad, Apps, Actions."
        case .oneRemote: "Everything on one screen. D-pad, touch and trackpad share one surface."
        case .adaptive: "Follows the TV: launcher, player or browser each get their own controls."
        case .controlCenter: "Remote, Trackpad and Home tabs with a mini player and TV tiles."
        case .adaptiveCenter: "Follows the TV like Adaptive. Apps, actions, TV power, keyboard and the control center stay one tap away."
        }
    }

    /// One short line for the home-screen quick action.
    var shortSummary: String {
        switch self {
        case .classic: "Remote, Trackpad, Apps, Actions"
        case .oneRemote: "Everything on one screen"
        case .adaptive: "Follows what the TV shows"
        case .controlCenter: "Remote, Trackpad, Home"
        case .adaptiveCenter: "Follows the TV, all controls near"
        }
    }

    var symbol: String {
        switch self {
        case .classic: "rectangle.split.3x1"
        case .oneRemote: "dpad"
        case .adaptive: "rectangle.3.group"
        case .controlCenter: "square.grid.2x2"
        case .adaptiveCenter: "switch.2"
        }
    }

    /// Parses a launch argument or shortcut value: "a", "one-remote", "Control Center", "classic", ...
    init?(argument: String) {
        let key = argument.lowercased().filter { $0.isLetter || $0.isNumber }
        switch key {
        case "classic", "0": self = .classic
        case "a", "1", "oneremote", "one": self = .oneRemote
        case "b", "2", "adaptive": self = .adaptive
        case "c", "3", "controlcenter", "control": self = .controlCenter
        case "d", "4", "adaptivecenter": self = .adaptiveCenter
        default: return nil
        }
    }

    /// `-uitest-layout <name>` on the command line (tests and screenshots). Nil when absent or unrecognised.
    static func launchOverride(arguments: [String] = ProcessInfo.processInfo.arguments) -> RemoteLayout? {
        guard let i = arguments.firstIndex(of: "-uitest-layout"), i + 1 < arguments.count else { return nil }
        return RemoteLayout(argument: arguments[i + 1])
    }
}

/// The current layout, persisted. One instance (`shared`) is used by the UI, the home-screen quick actions and the
/// App Intents, which all run in the app's process.
@MainActor
@Observable
final class LayoutStore {
    /// `-uitest-layout` wins for this launch; quick actions are rewritten on every change.
    static let shared = LayoutStore(override: RemoteLayout.launchOverride(), onChange: { QuickActions.refresh(current: $0) })
    static let key = "remoteLayout"
    static let defaultLayout = RemoteLayout.oneRemote

    private let defaults: UserDefaults
    private let onChange: (@MainActor (RemoteLayout) -> Void)?

    var layout: RemoteLayout {
        didSet {
            guard layout != oldValue else { return }
            defaults.set(layout.rawValue, forKey: Self.key)
            onChange?(layout)
        }
    }

    /// `override` wins for this launch without being saved (UI tests). Choosing a layout in the app saves it as usual.
    init(defaults: UserDefaults = .standard, override: RemoteLayout? = nil, onChange: (@MainActor (RemoteLayout) -> Void)? = nil) {
        self.defaults = defaults
        self.onChange = onChange
        self.layout = override ?? defaults.string(forKey: Self.key).flatMap(RemoteLayout.init(rawValue:)) ?? Self.defaultLayout
    }
}
