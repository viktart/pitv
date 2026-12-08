import SwiftUI

/// Design tokens: colors, spacing, typography. One place so both the app and previews agree.
enum Theme {
    static let background = Color(red: 0.06, green: 0.07, blue: 0.10)
    static let surface = Color(red: 0.11, green: 0.13, blue: 0.18)
    static let accent = Color(red: 0.36, green: 0.62, blue: 1.0)
    static let danger = Color(red: 1.0, green: 0.35, blue: 0.35)
    static let ok = Color(red: 0.35, green: 0.85, blue: 0.55)

    enum Space { static let xs: CGFloat = 4, s: CGFloat = 8, m: CGFloat = 16, l: CGFloat = 24, xl: CGFloat = 40 }
    /// Minimum tap target (HIG).
    static let tapTarget: CGFloat = 44

    static let title = Font.system(.title2, design: .rounded, weight: .semibold)
    static let body = Font.system(.body, design: .rounded)
    static let code = Font.system(size: 40, weight: .bold, design: .monospaced)
}
