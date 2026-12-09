import UIKit

/// Home-screen quick actions (long-press the app icon): one per layout, with a checkmark on the current one.
/// They are dynamic items, so the list is rewritten whenever the layout changes.
@MainActor
enum QuickActions {
    static let typePrefix = "pitv.layout."

    static func item(for layout: RemoteLayout, current: RemoteLayout) -> UIApplicationShortcutItem {
        let isCurrent = layout == current
        return UIApplicationShortcutItem(
            type: typePrefix + layout.rawValue,
            localizedTitle: layout.title,
            localizedSubtitle: isCurrent ? "Current layout" : layout.shortSummary,
            icon: isCurrent ? UIApplicationShortcutIcon(type: .confirmation) : UIApplicationShortcutIcon(systemImageName: layout.symbol),
            userInfo: nil
        )
    }

    static func items(current: RemoteLayout) -> [UIApplicationShortcutItem] {
        RemoteLayout.concepts.map { item(for: $0, current: current) }
    }

    static func refresh(current: RemoteLayout) {
        UIApplication.shared.shortcutItems = items(current: current)
    }

    /// The layout a shortcut item selects, or nil if it is not ours.
    static func layout(for item: UIApplicationShortcutItem) -> RemoteLayout? {
        guard item.type.hasPrefix(typePrefix) else { return nil }
        return RemoteLayout(rawValue: String(item.type.dropFirst(typePrefix.count)))
    }

    @discardableResult
    static func handle(_ item: UIApplicationShortcutItem, store: LayoutStore? = nil) -> Bool {
        guard let layout = layout(for: item) else { return false }
        (store ?? LayoutStore.shared).layout = layout
        return true
    }
}

final class AppDelegate: NSObject, UIApplicationDelegate {
    func application(
        _ application: UIApplication,
        configurationForConnecting connectingSceneSession: UISceneSession,
        options: UIScene.ConnectionOptions
    ) -> UISceneConfiguration {
        // Cold launch from a quick action: apply it before the first frame so the chosen layout is what shows.
        if let item = options.shortcutItem { QuickActions.handle(item) }
        let config = UISceneConfiguration(name: connectingSceneSession.configuration.name, sessionRole: connectingSceneSession.role)
        config.delegateClass = SceneDelegate.self
        return config
    }
}

final class SceneDelegate: NSObject, UIWindowSceneDelegate {
    /// App already running (or suspended in the background).
    func windowScene(_ windowScene: UIWindowScene, performActionFor shortcutItem: UIApplicationShortcutItem, completionHandler: @escaping (Bool) -> Void) {
        completionHandler(QuickActions.handle(shortcutItem))
    }
}
