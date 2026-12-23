import PiTVKit
import SwiftUI

struct PressStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .scaleEffect(configuration.isPressed ? 0.94 : 1)
            .opacity(configuration.isPressed ? 0.85 : 1)
            .animation(.easeOut(duration: 0.12), value: configuration.isPressed)
    }
}

/// Acts on touch-down and keeps acting while held. VoiceOver activates it once.
struct HoldRepeatButton<Face: View>: View {
    let step: () -> Void
    let repeatStep: () -> Void
    @ViewBuilder let face: () -> Face
    @State private var repeating: Task<Void, Never>?
    @State private var pressed = false

    var body: some View {
        face()
            .scaleEffect(pressed ? 0.94 : 1)
            .opacity(pressed ? 0.85 : 1)
            .contentShape(Rectangle())
            .onLongPressGesture(minimumDuration: Double(ScrollRepeat.maxSeconds), maximumDistance: 40) {
                stop()
            } onPressingChanged: { down in
                if down { start() } else { stop() }
            }
            .onDisappear(perform: stop)
            .accessibilityElement()
            .accessibilityAddTraits(.isButton)
            .accessibilityAction { step() }
    }

    private func start() {
        stop()
        pressed = true
        Haptics.tap(.light)
        step()
        repeating = Task {
            try? await Task.sleep(for: .milliseconds(ScrollRepeat.delayMs))
            let end = ContinuousClock.now + .seconds(ScrollRepeat.maxSeconds)
            while !Task.isCancelled, ContinuousClock.now < end {
                repeatStep()
                try? await Task.sleep(for: .milliseconds(ScrollRepeat.everyMs))
            }
        }
    }

    private func stop() {
        repeating?.cancel()
        repeating = nil
        pressed = false
    }
}

/// Round icon button, optionally with its label underneath (Back, Home, Keyboard...).
struct RoundIconButton: View {
    let icon: String
    let label: String
    var size: CGFloat = 60
    var prominent = false
    var showsLabel = true
    var identifier: String?
    let action: () -> Void

    var body: some View {
        VStack(spacing: 6) {
            Button {
                Haptics.tap(prominent ? .medium : .light)
                action()
            } label: {
                Image(systemName: icon)
                    .font(.system(size: size * 0.38, weight: .semibold))
                    .frame(width: size, height: size)
                    .foregroundStyle(prominent ? Color(red: 0.04, green: 0.08, blue: 0.15) : Color.primary)
                    .background(prominent ? Theme.accent : Theme.surface, in: Circle())
                    .contentShape(Circle())
            }
            .buttonStyle(PressStyle())
            .accessibilityLabel(label)
            .accessibilityIdentifier(identifier ?? label)
            if showsLabel { Text(label).font(.caption).foregroundStyle(Theme.textSecondary).accessibilityHidden(true) }
        }
    }
}

/// Play/pause that does the right thing for what is on the TV: the player when media is loaded, else the media key.
struct PlayPauseButton: View {
    @Environment(AppModel.self) private var model
    var size: CGFloat = 72
    var showsLabel = true

    private var icon: String { model.hasMedia ? (model.isPlaying ? "pause.fill" : "play.fill") : "playpause.fill" }
    private var label: String { model.hasMedia ? (model.isPlaying ? "Pause" : "Play") : "Play/Pause" }

    var body: some View {
        RoundIconButton(icon: icon, label: label, size: size, prominent: true, showsLabel: showsLabel, identifier: "play-pause") { model.togglePlayPause() }
    }
}

/// What the arrows do right now, shown next to them (the player's keys differ from the launcher's).
struct DPadCaptions: Equatable {
    var up = "", down = "", left = "", right = "", ok = ""
    /// mpv bindings from architecture.md: LEFT/RIGHT seek 10 s, UP/DOWN show progress, ENTER pauses.
    static let video = DPadCaptions(up: "info", down: "info", left: "−10 s", right: "+10 s", ok: "pause")
}

struct DPadControl: View {
    @Environment(AppModel.self) private var model
    var size: CGFloat = 300
    var captions: DPadCaptions?

    private var arrow: CGFloat { size >= 240 ? 52 : Theme.tapTarget }
    private var reach: CGFloat { size / 2 - arrow / 2 - 12 }
    private var ok: CGFloat { size * 0.36 }

    var body: some View {
        ZStack {
            Circle().fill(Theme.surface)
            Circle().strokeBorder(Theme.border, lineWidth: 1)
            arrowButton("up", "chevron.up", captions?.up).offset(y: -reach)
            arrowButton("down", "chevron.down", captions?.down).offset(y: reach)
            arrowButton("left", "chevron.left", captions?.left).offset(x: -reach)
            arrowButton("right", "chevron.right", captions?.right).offset(x: reach)
            Button {
                Haptics.tap(.medium)
                model.key("ok")
            } label: {
                VStack(spacing: 2) {
                    Text("OK").font(.system(size: size * 0.075, weight: .bold, design: .rounded))
                    if let c = captions?.ok, !c.isEmpty { Text(c).font(.caption2.weight(.semibold)).foregroundStyle(Theme.accentText) }
                }
                .frame(width: ok, height: ok)
                .background(Theme.accentFill, in: Circle())
                .contentShape(Circle())
            }
            .buttonStyle(PressStyle())
            .accessibilityLabel(captions?.ok.isEmpty == false ? "OK, \(captions?.ok ?? "")" : "OK")
            .accessibilityIdentifier("dpad-ok")
        }
        .frame(width: size, height: size)
    }

    private func arrowButton(_ key: String, _ icon: String, _ caption: String?) -> some View {
        ZStack {
            Button {
                Haptics.tap(.light)
                model.key(key)
            } label: {
                Image(systemName: icon).font(.system(size: size * 0.09, weight: .semibold))
                    .frame(width: arrow, height: arrow).contentShape(Circle())
            }
            .buttonStyle(PressStyle())
            .accessibilityLabel(caption.flatMap { $0.isEmpty ? nil : "\(key.capitalized), \($0)" } ?? key.capitalized)
            .accessibilityIdentifier("dpad-\(key)")
            if let caption, !caption.isEmpty {
                Text(caption).font(.caption2.weight(.semibold)).foregroundStyle(Theme.accentText)
                    .offset(y: arrow / 2 + 4).allowsHitTesting(false).accessibilityHidden(true)
            }
        }
    }
}

/// Siri Remote style. Outside the player: swipe = arrow, tap = OK. While a seekable video plays in mpv: slide to scrub,
/// tap the left or right quarter to skip 10 s, tap the middle for OK (E10-S11).
struct TouchSurface: View {
    @Environment(AppModel.self) private var model
    @Environment(\.layoutDirection) private var layoutDirection
    @State private var gesture: TouchRules.Gesture?
    @State private var touchStart: Date?
    @State private var scrubDelta: Double?
    @State private var skips = TouchRules.SkipAccumulator()
    @State private var skipLabel: (text: String, right: Bool)?
    @State private var skipHide: Task<Void, Never>?
    @State private var lastTick = 0

    @State private var width = 0.0

    var body: some View {
        surface(width: width)
            // Measured on the side: wrapping the surface in a GeometryReader would change how much room the layouts give it.
            .background(GeometryReader { geo in
                Color.clear.onAppear { width = geo.size.width }.onChange(of: geo.size.width) { _, w in width = w }
            })
    }

    private func surface(width: Double) -> some View {
        RoundedRectangle(cornerRadius: 28).fill(Theme.surface)
            .overlay(RoundedRectangle(cornerRadius: 28).strokeBorder(Theme.border, lineWidth: 1))
            .overlay { hints }
            .overlay { feedback }
            .contentShape(Rectangle())
            .gesture(DragGesture(minimumDistance: 0)
                .onChanged { v in change(v, width: width) }
                .onEnded { v in finish(v) })
            .accessibilityElement()
            .accessibilityLabel("Touch surface")
            .accessibilityIdentifier("touch-surface")
            .accessibilityAddTraits(.isButton)
            .accessibilityAdjustableAction { direction in
                guard model.touchScrubs else { return }
                model.playback("seek", direction == .increment ? TouchRules.seekStep : -TouchRules.seekStep)
            }
            .accessibilityAction(named: "OK") { model.key("ok") }
            .accessibilityAction(named: "Up") { model.key("up") }
            .accessibilityAction(named: "Down") { model.key("down") }
            .accessibilityAction(named: "Left") { model.key("left") }
            .accessibilityAction(named: "Right") { model.key("right") }
    }

    private var hints: some View {
        ZStack {
            VStack { Image(systemName: "chevron.up"); Spacer(); Image(systemName: "chevron.down") }.padding(14)
            HStack { Image(systemName: "chevron.left"); Spacer(); Image(systemName: "chevron.right") }.padding(14)
            VStack(spacing: 6) {
                Text(model.touchScrubs ? "Slide to scrub" : "Swipe to move").font(.headline)
                Text(model.touchScrubs ? "Tap the edges to skip 10 s" : "Tap to select").font(.subheadline).foregroundStyle(Theme.textSecondary)
            }
        }
        .foregroundStyle(Theme.textTertiary)
        .allowsHitTesting(false)
        .opacity(scrubDelta == nil ? 1 : 0.15)
    }

    @ViewBuilder private var feedback: some View {
        if let target = model.scrubTarget, let delta = scrubDelta {
            VStack(spacing: 4) {
                Text(TouchRules.clockText(target)).font(.system(size: 56, weight: .semibold, design: .rounded)).monospacedDigit()
                Text(TouchRules.deltaText(delta)).font(.title3).foregroundStyle(Theme.textSecondary).monospacedDigit()
            }
            .allowsHitTesting(false)
            .accessibilityHidden(true)
        }
        if let skip = skipLabel {
            HStack {
                if skip.right { Spacer() }
                Text(skip.text).font(.system(size: 34, weight: .semibold, design: .rounded)).padding(.horizontal, 28)
                if !skip.right { Spacer() }
            }
            .allowsHitTesting(false)
            .accessibilityHidden(true)
        }
    }

    private func change(_ v: DragGesture.Value, width: Double) {
        let now = Date()
        if gesture == nil {
            touchStart = now
            let scrubbing = model.touchScrubs
            let p = model.hubState?.playback
            // The coordinates are physical: left stays "back" in right-to-left layouts, as on the Siri Remote.
            gesture = TouchRules.Gesture(startX: v.startLocation.x, width: width, scrubbing: scrubbing,
                                            position: p?.position ?? 0, duration: p?.duration ?? 0)
        }
        let t = now.timeIntervalSince(touchStart ?? now)
        guard var g = gesture else { return }
        let actions = g.update(tx: v.translation.width, ty: v.translation.height, t: t)
        gesture = g
        for a in actions { apply(a, gesture: g) }
        if g.isScrubbing { tick(g.target) }
    }

    private func finish(_ v: DragGesture.Value) {
        guard var g = gesture else { return }
        let t = Date().timeIntervalSince(touchStart ?? Date())
        _ = g.update(tx: v.translation.width, ty: v.translation.height, t: t)
        let actions = g.end(t: t)
        for a in actions { apply(a, gesture: g) }
        gesture = nil; touchStart = nil; scrubDelta = nil; lastTick = 0
    }

    private func apply(_ a: TouchRules.Action, gesture g: TouchRules.Gesture) {
        switch a {
        case .scrubBegin(let p): Haptics.tap(.light); model.scrub("begin", position: p); scrubDelta = 0
        case .scrubMove(let p, let d): model.scrub("move", position: p); scrubDelta = d
        case .scrubEnd(let p): Haptics.tap(.light); model.scrub("end", position: p)
        case .scrubCancel: model.scrub("cancel")
        case .seek(let s):
            Haptics.tap(.light)
            model.playback("seek", s)
            flashSkip(s)
        case .key(let k): Haptics.tap(.light); model.key(k)
        }
    }

    /// A light tick every 10 s crossed, a stronger one at the start or end of the video.
    private func tick(_ target: Double) {
        let n = Int((target / 10).rounded(.down))
        if n != lastTick {
            lastTick = n
            let d = model.hubState?.playback.duration ?? 0
            Haptics.tap(target <= 0 || target >= d - 1 ? .heavy : .light)
        }
    }

    private func flashSkip(_ seconds: Double) {
        let total = skips.add(seconds, at: Date().timeIntervalSinceReferenceDate)
        skipLabel = (TouchRules.SkipAccumulator.label(total), total > 0)
        skipHide?.cancel()
        skipHide = Task {
            try? await Task.sleep(for: .seconds(0.9))
            if !Task.isCancelled { skipLabel = nil }
        }
    }
}

/// A destructive action that needs a deliberate press-and-hold (power buttons). VoiceOver gets an explicit action instead.
struct HoldToConfirmButton: View {
    let title: String
    var hold: Double = 0.9
    let action: () -> Void
    @State private var fill = 0.0

    var body: some View {
        Text(title)
            .font(.subheadline.weight(.semibold))
            .foregroundStyle(Theme.dangerText)
            .frame(maxWidth: .infinity, minHeight: 48)
            .background {
                GeometryReader { geo in
                    ZStack(alignment: .leading) {
                        Theme.dangerFill
                        Theme.danger.opacity(0.35).frame(width: geo.size.width * fill)
                    }
                }
            }
            .clipShape(RoundedRectangle(cornerRadius: 14))
            .contentShape(RoundedRectangle(cornerRadius: 14))
            .onLongPressGesture(minimumDuration: hold, maximumDistance: 40) {
                Haptics.tap(.heavy)
                fill = 0
                action()
            } onPressingChanged: { pressing in
                withAnimation(.linear(duration: pressing ? hold : 0.15)) { fill = pressing ? 1 : 0 }
                if pressing { Haptics.tap(.soft) }
            }
            .accessibilityElement()
            .accessibilityLabel(title)
            .accessibilityHint("Press and hold to confirm")
            .accessibilityAddTraits(.isButton)
            .accessibilityAction(named: "Confirm \(title)") { action() }
            .accessibilityIdentifier("hold-\(title)")
    }
}

struct SectionLabel: View {
    let text: String
    init(_ text: String) { self.text = text }
    var body: some View {
        Text(text).font(.footnote.weight(.semibold)).textCase(.uppercase).tracking(0.6)
            .foregroundStyle(Theme.textTertiary).accessibilityAddTraits(.isHeader)
    }
}

/// A small pill-shaped key: Esc, Tab, Ctrl+L...
struct KeyChip: View {
    let title: String
    var accessibility: String?
    let action: () -> Void
    var body: some View {
        Button {
            Haptics.tap(.light)
            action()
        } label: {
            Text(title).font(.subheadline.weight(.semibold)).foregroundStyle(Color.primary.opacity(0.9)).lineLimit(1).fixedSize()
                .padding(.horizontal, 12).frame(minWidth: 44, minHeight: 40)
                .background(Theme.surfaceHigh, in: RoundedRectangle(cornerRadius: 10))
        }
        .buttonStyle(PressStyle())
        .accessibilityLabel(accessibility ?? title)
    }
}
