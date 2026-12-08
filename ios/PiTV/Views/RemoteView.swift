import PiTVKit
import SwiftUI

struct RemoteView: View {
    @Environment(AppModel.self) private var model
    @State private var typing = false
    @State private var text = ""

    var body: some View {
        ScrollView {
            VStack(spacing: Theme.Space.l) {
                NowPlayingCard()
                DPad()
                HStack(spacing: Theme.Space.m) {
                    RemoteButton("Back", "chevron.backward") { model.key("back") }
                    RemoteButton("Home", "house") { model.nav("home") }
                    RemoteButton("Menu", "line.3.horizontal") { model.key("menu") }
                }
                HStack(spacing: Theme.Space.m) {
                    RemoteButton("Vol −", "speaker.minus") { model.volume("step", -5) }
                    RemoteButton("Mute", "speaker.slash") { model.volume("toggle_mute") }
                    RemoteButton("Vol +", "speaker.plus") { model.volume("step", 5) }
                }
                HStack(spacing: Theme.Space.m) {
                    RemoteButton("−10 s", "gobackward.10") { model.playback("seek", -10) }
                    RemoteButton("Play/Pause", "playpause") { model.playback("toggle") }
                    RemoteButton("+10 s", "goforward.10") { model.playback("seek", 10) }
                }
                HStack(spacing: Theme.Space.m) {
                    RemoteButton("Keyboard", "keyboard") { typing = true }
                    RemoteButton("Desktop", "desktopcomputer") { model.nav("desktop") }
                }
            }
            .padding(Theme.Space.m)
        }
        .sheet(isPresented: $typing) { KeyboardSheet() }
    }
}

struct RemoteButton: View {
    let title: String, icon: String, action: () -> Void
    init(_ title: String, _ icon: String, action: @escaping () -> Void) { self.title = title; self.icon = icon; self.action = action }

    var body: some View {
        Button {
            Haptics.tap(.light)
            action()
        } label: {
            VStack(spacing: Theme.Space.xs) { Image(systemName: icon).font(.title3); Text(title).font(.caption) }
                .frame(maxWidth: .infinity, minHeight: Theme.tapTarget + 16)
                .background(Theme.surface, in: RoundedRectangle(cornerRadius: 14))
        }
        .buttonStyle(.plain)
        .accessibilityLabel(title)
    }
}

/// Maps a drag to a D-pad key: the dominant axis wins; short drags are taps ("ok").
enum SwipeKey {
    static func key(dx: Double, dy: Double, threshold: Double = 24) -> String {
        if abs(dx) < threshold && abs(dy) < threshold { return "ok" }
        return abs(dx) > abs(dy) ? (dx > 0 ? "right" : "left") : (dy > 0 ? "down" : "up")
    }
}

struct DPad: View {
    @Environment(AppModel.self) private var model
    @AppStorage("dpadMode") private var dpadMode = "buttons"

    var body: some View {
        if dpadMode == "swipe" { swipePad } else { buttonPad }
    }

    private var swipePad: some View {
        RoundedRectangle(cornerRadius: 28).fill(Theme.surface)
            .frame(height: 300)
            .overlay(Text("Swipe to move, tap for OK").foregroundStyle(.secondary))
            .contentShape(Rectangle())
            .gesture(DragGesture(minimumDistance: 0).onEnded { v in
                Haptics.tap(.light)
                model.key(SwipeKey.key(dx: v.translation.width, dy: v.translation.height))
            })
            .accessibilityElement()
            .accessibilityLabel("Swipe pad")
            .accessibilityAddTraits(.isButton)
            .accessibilityAction(named: "OK") { model.key("ok") }
            .accessibilityAction(named: "Up") { model.key("up") }
            .accessibilityAction(named: "Down") { model.key("down") }
            .accessibilityAction(named: "Left") { model.key("left") }
            .accessibilityAction(named: "Right") { model.key("right") }
    }

    private var buttonPad: some View {
        GeometryReader { geo in
            let side = min(geo.size.width * 0.75, 320)
            ZStack {
                Circle().fill(Theme.surface)
                VStack { arrow("up", "chevron.up"); Spacer(); arrow("down", "chevron.down") }.padding(Theme.Space.m)
                HStack { arrow("left", "chevron.left"); Spacer(); arrow("right", "chevron.right") }.padding(Theme.Space.m)
                Button {
                    Haptics.tap(.medium)
                    model.key("ok")
                } label: {
                    Text("OK").font(Theme.title).frame(width: side * 0.34, height: side * 0.34).background(Theme.accent.opacity(0.25), in: Circle())
                }
                .buttonStyle(.plain).accessibilityLabel("OK")
            }
            .frame(width: side, height: side)
            .frame(maxWidth: .infinity)
        }
        .frame(height: 300)
    }

    private func arrow(_ key: String, _ icon: String) -> some View {
        Button {
            Haptics.tap(.light)
            model.key(key)
        } label: {
            Image(systemName: icon).font(.title).frame(width: Theme.tapTarget + 12, height: Theme.tapTarget + 12).contentShape(Rectangle())
        }
        .buttonStyle(.plain).accessibilityLabel(key.capitalized)
    }
}

struct NowPlayingCard: View {
    @Environment(AppModel.self) private var model
    @State private var queueOpen = false
    @State private var scrub: Double?

    var body: some View {
        if let pb = model.hubState?.playback, pb.status != "idle" {
            VStack(alignment: .leading, spacing: Theme.Space.s) {
                HStack(spacing: Theme.Space.m) {
                    AsyncImage(url: pb.item?.thumbnail.flatMap(URL.init(string:))) { $0.resizable().aspectRatio(16 / 9, contentMode: .fill) } placeholder: { Theme.background }
                        .frame(width: 112, height: 63).clipShape(RoundedRectangle(cornerRadius: 8))
                    VStack(alignment: .leading) {
                        Text(pb.item?.title ?? pb.item?.url ?? "Loading…").font(Theme.body).lineLimit(2)
                        if pb.live { Text("LIVE").font(.caption.bold()).foregroundStyle(Theme.danger) }
                        if pb.status == "error" { Text(pb.error?.message ?? "Playback failed").font(.caption).foregroundStyle(Theme.danger) }
                    }
                    Spacer()
                    Button("Stop", systemImage: "stop.fill") { model.playback("stop") }.labelStyle(.iconOnly).frame(width: Theme.tapTarget, height: Theme.tapTarget)
                }
                if let duration = pb.duration, !pb.live {
                    TimelineView(.periodic(from: .now, by: 0.25)) { ctx in
                        let shown = scrub ?? Interpolation.position(reported: pb.position, stamp: model.playbackStamp, now: ctx.date, speed: pb.speed, playing: pb.status == "playing" && !pb.paused, duration: duration)
                        VStack {
                            Slider(value: Binding(get: { shown }, set: { scrub = $0 }), in: 0...max(duration, 1)) { editing in
                                if !editing, let v = scrub { model.playback("seek_to", v); scrub = nil }
                            }
                            HStack { Text(format(shown)); Spacer(); Text("−" + format(duration - shown)) }.font(.caption).foregroundStyle(.secondary)
                        }
                    }
                }
                if !pb.queue.isEmpty {
                    Button("Queue (\(pb.queue.count))") { queueOpen = true }.frame(minHeight: Theme.tapTarget)
                }
            }
            .padding(Theme.Space.m)
            .background(Theme.surface, in: RoundedRectangle(cornerRadius: 16))
            .sheet(isPresented: $queueOpen) { QueueSheet(items: pb.queue) }
        }
    }

    private func format(_ s: Double) -> String {
        let t = Int(max(0, s)); return t >= 3600 ? String(format: "%d:%02d:%02d", t / 3600, t % 3600 / 60, t % 60) : String(format: "%d:%02d", t / 60, t % 60)
    }
}

struct QueueSheet: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    let items: [PlaybackItem]

    var body: some View {
        NavigationStack {
            List {
                ForEach(items) { item in Text(item.title ?? item.url).lineLimit(2) }
                    .onDelete { idx in idx.map { items[$0].id }.forEach(model.queueRemove) }
            }
            .navigationTitle("Up next")
            .toolbar {
                ToolbarItem(placement: .topBarLeading) { Button("Clear") { model.queueClear(); dismiss() } }
                ToolbarItem(placement: .topBarTrailing) { Button("Done") { dismiss() } }
            }
        }
    }
}

struct KeyboardSheet: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    @State private var text = ""
    private let specials: [(String, () -> Void)] = []

    var body: some View {
        NavigationStack {
            VStack(spacing: Theme.Space.m) {
                TextField("Type here, then Send", text: $text, axis: .vertical).textFieldStyle(.roundedBorder).lineLimit(1...4)
                HStack {
                    Button("Send") { model.typeText(text); text = "" }.buttonStyle(.borderedProminent).frame(minHeight: Theme.tapTarget).disabled(text.isEmpty)
                    Button("Backspace") { model.key("backspace") }.frame(minHeight: Theme.tapTarget)
                    Button("Enter") { model.key("enter") }.frame(minHeight: Theme.tapTarget)
                }
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack {
                        ForEach(["esc", "tab", "left", "right", "up", "down", "f11"], id: \.self) { k in chip(k.uppercased()) { model.key(k) } }
                        ForEach([("Ctrl+L", "ctrl+l"), ("Ctrl+T", "ctrl+t"), ("Ctrl+W", "ctrl+w"), ("Alt+←", "alt+left")], id: \.0) { c in chip(c.0) { model.combo(c.1) } }
                    }
                }
                Spacer()
            }
            .padding(Theme.Space.m)
            .navigationTitle("Keyboard")
            .toolbar { ToolbarItem(placement: .topBarTrailing) { Button("Done") { dismiss() } } }
        }
        .presentationDetents([.medium, .large])
    }

    private func chip(_ title: String, _ action: @escaping () -> Void) -> some View {
        Button(title, action: action).buttonStyle(.bordered).frame(minHeight: Theme.tapTarget)
    }
}

@MainActor
enum Haptics {
    static func tap(_ style: UIImpactFeedbackGenerator.FeedbackStyle) {
        guard UserDefaults.standard.object(forKey: "haptics") as? Bool ?? true else { return }
        UIImpactFeedbackGenerator(style: style).impactOccurred()
    }
}
