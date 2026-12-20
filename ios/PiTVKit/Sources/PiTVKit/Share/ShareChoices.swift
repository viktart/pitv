import Foundation

/// One button of the share sheet.
public struct ShareChoice: Equatable, Sendable, Identifiable {
    public var mode: PlayMode
    public var app: String?
    public var label: String
    public var id: String { mode.rawValue + ":" + (app ?? "") }

    public init(mode: PlayMode, app: String? = nil, label: String) { self.mode = mode; self.app = app; self.label = label }
}

/// Which buttons the share sheet shows, and in which order (E13-S10, ADR-022). The hub decides the order, so iOS, Android and the web client agree.
public enum ShareChoices {
    /// What a phone shows before the hub has answered, when it does not answer in time, errs, or is an older hub.
    public static let classic: [ShareChoice] = [
        ShareChoice(mode: .now, label: "Play now"),
        ShareChoice(mode: .queue, label: "Add to queue"),
        ShareChoice(mode: .browser, label: "Open in browser"),
    ]

    /// `nil` (no answer) gives the classic three. Modes this app does not know, and `auto`, are skipped; an `app` option without an app id is skipped too.
    public static func make(_ options: PlayOptions?) -> [ShareChoice] {
        guard let options else { return classic }
        let choices: [ShareChoice] = options.options.compactMap { option in
            switch PlayMode(rawValue: option.mode) {
            case .app:
                guard let app = option.app, !app.isEmpty else { return nil }
                return ShareChoice(mode: .app, app: app, label: "Open in " + (option.title ?? app))
            case .now: return classic[0]
            case .queue: return classic[1]
            case .browser: return classic[2]
            case .auto, .none: return nil
            }
        }
        return choices.isEmpty ? classic : choices
    }
}
