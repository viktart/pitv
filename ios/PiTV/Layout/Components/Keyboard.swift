import PiTVKit
import SwiftUI

/// Special keys and shortcuts, as on the Pi (FR-INPUT-04).
struct ShortcutKeys: View {
    @Environment(AppModel.self) private var model
    var scrolling = false

    /// One shortcut: what it shows, what VoiceOver says (when different), and what the hub gets.
    private struct Shortcut: Identifiable {
        let title: String
        let spoken: String?
        let hubKey: String
        var id: String { hubKey }
        init(_ title: String, _ spoken: String?, _ hubKey: String) { self.title = title; self.spoken = spoken; self.hubKey = hubKey }
        init(_ title: String, _ hubKey: String) { self.init(title, nil, hubKey) }
    }

    private let keys = [
        Shortcut("Esc", "esc"), Shortcut("Tab", "tab"), Shortcut("Enter", "enter"), Shortcut("⌫", "Backspace", "backspace"),
        Shortcut("←", "Left", "left"), Shortcut("→", "Right", "right"), Shortcut("↑", "Up", "up"), Shortcut("↓", "Down", "down"), Shortcut("F11", "f11"),
    ]
    private let combos = [
        Shortcut("Ctrl+L", "Control L", "ctrl+l"), Shortcut("Ctrl+T", "Control T", "ctrl+t"),
        Shortcut("Ctrl+W", "Control W", "ctrl+w"), Shortcut("Alt+←", "Alt Left", "alt+left"),
    ]

    var body: some View {
        if scrolling {
            ScrollView(.horizontal, showsIndicators: false) { HStack(spacing: 6) { chips } }
        } else {
            FlowLayout(spacing: 8) { chips }
        }
    }

    @ViewBuilder private var chips: some View {
        ForEach(keys) { k in KeyChip(title: k.title, accessibility: k.spoken) { model.key(k.hubKey) } }
        ForEach(combos) { c in KeyChip(title: c.title, accessibility: c.spoken) { model.combo(c.hubKey) } }
    }
}

/// A text field whose edits go to the TV as you type: insertions as `text`, deletions as Backspace.
struct LiveTypingField: View {
    @Environment(AppModel.self) private var model
    @State private var text = ""
    @FocusState.Binding var focused: Bool
    var placeholder = "Type here, it appears on the TV"

    var body: some View {
        TextField(placeholder, text: $text)
            .focused($focused)
            .textInputAutocapitalization(.never).autocorrectionDisabled()
            .submitLabel(.return)
            .onSubmit { model.key("enter"); focused = true }
            .onChange(of: text) { old, new in model.typeEdit(LiveTyping.edit(from: old, to: new)) }
            .accessibilityLabel("Type on the TV")
            .accessibilityIdentifier("live-typing-field")
    }
}

struct KeyboardSheet: View {
    enum Mode: String, CaseIterable, Identifiable { case live = "Live", compose = "Compose"; var id: String { rawValue } }

    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    @AppStorage("keyboardMode") private var modeRaw = Mode.live.rawValue
    @State private var text = ""
    @FocusState private var focused: Bool

    private var mode: Mode { Mode(rawValue: modeRaw) ?? .live }

    var body: some View {
        NavigationStack {
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                Picker("Typing mode", selection: $modeRaw) { ForEach(Mode.allCases) { Text($0.rawValue).tag($0.rawValue) } }
                    .pickerStyle(.segmented).onChange(of: modeRaw) { _, _ in text = ""; focused = true }
                field
                Text(mode == .live ? "Every key goes to the TV as you type; delete sends Backspace." : "Write first, then send it all at once.")
                    .font(.footnote).foregroundStyle(Theme.textTertiary).fixedSize(horizontal: false, vertical: true)
                ShortcutKeys()
                Spacer(minLength: 0)
            }
            .padding(Theme.Space.m)
            .background(Theme.background)
            .navigationTitle("Keyboard").navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .topBarTrailing) { Button("Done") { dismiss() } } }
            .onAppear { focused = true }
        }
        .presentationDetents([.medium, .large])
    }

    @ViewBuilder private var field: some View {
        VStack(alignment: .leading, spacing: 8) {
            Label(mode == .live ? "Typing on \(model.current?.name ?? "Pi TV")" : "Compose", systemImage: mode == .live ? "circle.fill" : "square.and.pencil")
                .font(.caption.weight(.semibold)).foregroundStyle(mode == .live ? Theme.ok : Theme.textSecondary)
                .imageScale(.small)
            if mode == .live {
                LiveTypingField(focused: $focused).font(.title3)
            } else {
                TextField("Type here, then Send", text: $text, axis: .vertical).lineLimit(1...5).font(.title3).focused($focused)
                    .accessibilityIdentifier("compose-field")
                HStack {
                    Spacer()
                    Button("Send") { model.typeText(text); text = "" }
                        .buttonStyle(.borderedProminent).frame(minHeight: Theme.tapTarget).disabled(text.isEmpty)
                        .accessibilityIdentifier("compose-send")
                }
            }
        }
        .padding(14).frame(maxWidth: .infinity, alignment: .leading)
        .background(Theme.background, in: RoundedRectangle(cornerRadius: 18))
        .overlay(RoundedRectangle(cornerRadius: 18).strokeBorder(Theme.accent.opacity(0.4), lineWidth: 1))
    }
}

/// Wraps its children onto new rows by their real widths (a key chip is as wide as its label).
struct FlowLayout: Layout {
    var spacing: CGFloat = 8

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let maxWidth = proposal.width ?? .infinity
        var x: CGFloat = 0, y: CGFloat = 0, rowHeight: CGFloat = 0, widest: CGFloat = 0
        for view in subviews {
            let size = view.sizeThatFits(.unspecified)
            if x > 0, x + size.width > maxWidth { x = 0; y += rowHeight + spacing; rowHeight = 0 }
            x += size.width + spacing
            rowHeight = max(rowHeight, size.height)
            widest = max(widest, x - spacing)
        }
        return CGSize(width: widest, height: y + rowHeight)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        var x = bounds.minX, y = bounds.minY, rowHeight: CGFloat = 0
        for view in subviews {
            let size = view.sizeThatFits(.unspecified)
            if x > bounds.minX, x + size.width > bounds.maxX { x = bounds.minX; y += rowHeight + spacing; rowHeight = 0 }
            view.place(at: CGPoint(x: x, y: y), proposal: ProposedViewSize(size))
            x += size.width + spacing
            rowHeight = max(rowHeight, size.height)
        }
    }
}
