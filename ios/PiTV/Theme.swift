import SwiftUI

/// Design tokens: colors, spacing, typography. One place so both the app and previews agree.
enum Theme {
    static let background = Color(red: 0.06, green: 0.07, blue: 0.10)
    static let surface = Color(red: 0.11, green: 0.13, blue: 0.18)
    /// A step above `surface`: pressed states, inactive chips, thumbnails.
    static let surfaceHigh = Color(red: 0.145, green: 0.17, blue: 0.23)
    /// Outlines on floating surfaces (mini player, tab pill, banners).
    static let border = Color(red: 0.18, green: 0.21, blue: 0.28)
    static let accent = Color(red: 0.36, green: 0.62, blue: 1.0)
    /// The D-pad's OK disc and other accent-tinted fills.
    static let accentFill = Color(red: 0.17, green: 0.23, blue: 0.36)
    static let accentText = Color(red: 0.56, green: 0.72, blue: 1.0)
    static let danger = Color(red: 1.0, green: 0.35, blue: 0.35)
    static let dangerFill = Color(red: 0.165, green: 0.10, blue: 0.12)
    static let dangerText = Color(red: 1.0, green: 0.61, blue: 0.61)
    static let ok = Color(red: 0.35, green: 0.85, blue: 0.55)
    static let warn = Color(red: 1.0, green: 0.71, blue: 0.28)
    static let warnFill = Color(red: 0.12, green: 0.105, blue: 0.08)
    /// WCAG AA on `background` and `surface`: 7.9:1 and 6.7:1.
    static let textSecondary = Color(red: 0.64, green: 0.675, blue: 0.75)
    static let textTertiary = Color(red: 0.54, green: 0.58, blue: 0.66)

    enum Space { static let xs: CGFloat = 4, s: CGFloat = 8, m: CGFloat = 16, l: CGFloat = 24, xl: CGFloat = 40 }
    /// Minimum tap target (HIG).
    static let tapTarget: CGFloat = 44

    static let title = Font.system(.title2, design: .rounded, weight: .semibold)
    static let body = Font.system(.body, design: .rounded)
    static let code = Font.system(size: 40, weight: .bold, design: .monospaced)
}
