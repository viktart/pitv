import PiTVKit
import SwiftUI

enum TimeFormat {
    static func clock(_ seconds: Double) -> String {
        let t = Int(max(0, seconds))
        return t >= 3600 ? String(format: "%d:%02d:%02d", t / 3600, t % 3600 / 60, t % 60) : String(format: "%d:%02d", t / 60, t % 60)
    }
}

struct Artwork: View {
    let url: String?
    var body: some View {
        AsyncImage(url: url.flatMap(URL.init(string:))) { phase in
            switch phase {
            case .success(let image): image.resizable().aspectRatio(16 / 9, contentMode: .fill)
            default: Theme.accentFill.overlay(Image(systemName: "play.fill").foregroundStyle(Theme.accentText))
            }
        }
        .accessibilityHidden(true)
    }
}

/// What the TV is doing, one line: the player when media is loaded, an error, or just the foreground app.
struct OnTVSlot: View {
    @Environment(AppModel.self) private var model
    var onOpenPlayer: () -> Void
    var showsPasteLink = true

    var body: some View {
        Group {
            if model.hasMedia {
                MiniPlayer(onOpen: onOpenPlayer)
            } else if let err = playbackError {
                HStack(spacing: 12) {
                    Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(Theme.warn)
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Playback failed").font(.subheadline.weight(.semibold))
                        Text(err).font(.caption).foregroundStyle(Theme.textSecondary).lineLimit(2)
                    }
                    Spacer(minLength: 0)
                }
                .padding(.horizontal, 14).frame(height: 60).background(Theme.warnFill, in: RoundedRectangle(cornerRadius: 18))
            } else {
                idle
            }
        }
        .frame(height: 60)
    }

    private var playbackError: String? {
        guard model.playback?.status == "error" else { return nil }
        return model.playback?.error?.message ?? "The player stopped."
    }

    private var idle: some View {
        HStack(spacing: 12) {
            Image(systemName: TVContext.resolve(foreground: model.hubState?.foreground, apps: model.apps).icon)
                .foregroundStyle(Theme.textSecondary).frame(width: 40, height: 40).background(Theme.surfaceHigh, in: RoundedRectangle(cornerRadius: 12))
            VStack(alignment: .leading, spacing: 2) {
                Text("On the TV").font(.caption).foregroundStyle(Theme.textTertiary)
                Text(TVContext.title(for: model.hubState?.foreground, apps: model.apps)).font(.headline)
            }
            Spacer(minLength: 0)
            if showsPasteLink {
                PasteButton(payloadType: String.self) { strings in
                    guard let url = strings.compactMap(ShareURL.extract(from:)).first else { model.showToast("No link on the clipboard"); return }
                    model.play(url: url)
                }
                .labelStyle(.titleAndIcon).buttonBorderShape(.capsule).tint(Theme.accentFill).foregroundStyle(Theme.accentText)
                .accessibilityIdentifier("paste-link")
            }
        }
        .padding(.horizontal, 10)
        .frame(height: 60)
        .background(Theme.surface, in: RoundedRectangle(cornerRadius: 18))
        .overlay(RoundedRectangle(cornerRadius: 18).strokeBorder(Theme.border, lineWidth: 1))
    }
}

struct MiniPlayer: View {
    @Environment(AppModel.self) private var model
    var onOpen: () -> Void

    var body: some View {
        if let pb = model.playback {
            HStack(spacing: 4) {
                Button(action: onOpen) {
                    HStack(spacing: 12) {
                        Artwork(url: pb.item?.thumbnail).frame(width: 64, height: 40).clipShape(RoundedRectangle(cornerRadius: 9))
                        VStack(alignment: .leading, spacing: 2) {
                            Text(pb.item?.title ?? pb.item?.url ?? "Loading…").font(.subheadline.weight(.semibold)).lineLimit(1)
                            timeLine(pb).font(.caption.monospacedDigit()).foregroundStyle(Theme.textSecondary)
                        }
                        Spacer(minLength: 0)
                    }
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel("Now playing: \(pb.item?.title ?? "video")")
                .accessibilityHint("Open player")
                .accessibilityIdentifier("mini-player")
                if pb.status == "loading" {
                    ProgressView().frame(width: Theme.tapTarget, height: Theme.tapTarget).accessibilityLabel("Loading")
                } else {
                    miniButton(model.isPlaying ? "pause.fill" : "play.fill", model.isPlaying ? "Pause" : "Play") { model.playback("toggle") }
                }
                if !pb.queue.isEmpty { miniButton("forward.end.fill", "Next in queue") { model.next() } }
            }
            .padding(.leading, 8).padding(.trailing, 4).frame(height: 60)
            .background(alignment: .bottom) { progress(pb) }
            .background(Theme.surfaceHigh.opacity(0.9), in: RoundedRectangle(cornerRadius: 18))
            .clipShape(RoundedRectangle(cornerRadius: 18))
            .overlay(RoundedRectangle(cornerRadius: 18).strokeBorder(Theme.accent.opacity(0.25), lineWidth: 1))
        }
    }

    private func miniButton(_ icon: String, _ label: String, _ action: @escaping () -> Void) -> some View {
        Button {
            Haptics.tap(.light)
            action()
        } label: {
            Image(systemName: icon).font(.body.weight(.semibold)).frame(width: Theme.tapTarget, height: Theme.tapTarget).contentShape(Rectangle())
        }
        .buttonStyle(PressStyle()).accessibilityLabel(label)
    }

    @ViewBuilder private func timeLine(_ pb: PlaybackState) -> some View {
        if pb.status == "loading" {
            Text("Loading…")
        } else if pb.live {
            Text("LIVE").foregroundStyle(Theme.danger).fontWeight(.bold)
        } else if let d = pb.duration {
            TimelineView(.periodic(from: .now, by: 0.5)) { ctx in
                let position = TimeFormat.clock(model.displayPosition(at: ctx.date) ?? 0)
                let queued = pb.queue.isEmpty ? "" : " · \(pb.queue.count) up next"
                Text("\(position) / \(TimeFormat.clock(d))" + queued)
            }
        } else {
            Text(pb.status.capitalized)
        }
    }

    @ViewBuilder private func progress(_ pb: PlaybackState) -> some View {
        if let d = pb.duration, d > 0, !pb.live {
            TimelineView(.periodic(from: .now, by: 0.5)) { ctx in
                GeometryReader { geo in
                    Rectangle().fill(Theme.accent).frame(width: geo.size.width * min(1, (model.displayPosition(at: ctx.date) ?? 0) / d), height: 3)
                        .frame(maxHeight: .infinity, alignment: .bottom)
                }
            }
        }
    }
}

/// The full player: artwork, title, scrubber, transport, speed, up next. Used as Adaptive's Player layout and the sheet in A and C.
struct PlayerPanel: View {
    @Environment(AppModel.self) private var model
    @State private var scrub: Double?
    @State private var queueOpen = false
    private let speeds: [Double] = [1, 1.25, 1.5, 2]

    var body: some View {
        if let pb = model.playback, model.hasMedia {
            VStack(spacing: 14) {
                Artwork(url: pb.item?.thumbnail).frame(maxWidth: .infinity).aspectRatio(16 / 9, contentMode: .fit)
                    .clipShape(RoundedRectangle(cornerRadius: 20)).overlay(RoundedRectangle(cornerRadius: 20).strokeBorder(Theme.border, lineWidth: 1))
                VStack(alignment: .leading, spacing: 3) {
                    Text(pb.item?.title ?? pb.item?.url ?? "Loading…").font(.title3.weight(.bold)).lineLimit(2).frame(maxWidth: .infinity, alignment: .leading)
                    HStack(spacing: 8) {
                        if let host = (pb.page?.topHost ?? pb.item.flatMap({ URL(string: $0.url)?.host }))?.replacingOccurrences(of: "www.", with: "") {
                            Text(host).font(.subheadline).foregroundStyle(Theme.textSecondary)
                        }
                        if pb.isPage { InBrowserBadge() }
                        if pb.live { Text("LIVE").font(.caption.bold()).foregroundStyle(Theme.danger) }
                    }
                }
                scrubber(pb)
                transport
                speedChips(pb)
                PlayerExtras(playback: pb)
                if !pb.isPage { upNext(pb) } // the queue is mpv's
            }
            .sheet(isPresented: $queueOpen) { QueueSheet(items: pb.queue) }
        }
    }

    @ViewBuilder private func scrubber(_ pb: PlaybackState) -> some View {
        if let duration = pb.duration, !pb.live {
            TimelineView(.periodic(from: .now, by: 0.25)) { ctx in
                let shown = scrub ?? model.scrubTarget ?? model.displayPosition(at: ctx.date) ?? 0
                VStack(spacing: 2) {
                    Slider(value: Binding(get: { shown }, set: { scrub = $0 }), in: 0...max(duration, 1)) { editing in
                        if !editing, let v = scrub { model.playback("seek_to", v); scrub = nil }
                    }
                    .tint(.white).accessibilityLabel("Position").accessibilityValue("\(TimeFormat.clock(shown)) of \(TimeFormat.clock(duration))")
                    HStack { Text(TimeFormat.clock(shown)); Spacer(); Text("−" + TimeFormat.clock(duration - shown)) }
                        .font(.caption.monospacedDigit()).foregroundStyle(Theme.textSecondary).accessibilityHidden(true)
                }
            }
        }
    }

    private var transport: some View {
        HStack(spacing: 34) {
            RoundIconButton(icon: "gobackward.10", label: "Back 10 seconds", size: 60, showsLabel: false) { model.playback("seek", -10) }
            PlayPauseButton(size: 84, showsLabel: false)
            RoundIconButton(icon: "goforward.10", label: "Forward 10 seconds", size: 60, showsLabel: false) { model.playback("seek", 10) }
        }
        .frame(maxWidth: .infinity)
    }

    private func speedChips(_ pb: PlaybackState) -> some View {
        HStack(spacing: 8) {
            ForEach(speeds, id: \.self) { s in
                let selected = abs(pb.speed - s) < 0.01
                Button {
                    Haptics.tap(.light)
                    model.speed(s)
                } label: {
                    Text(s == 1 ? "1×" : "\(s.formatted())×").font(.subheadline.weight(selected ? .semibold : .medium))
                        .padding(.horizontal, 14).frame(minHeight: 36)
                        .background(selected ? Color.white : Theme.surface, in: Capsule())
                        .foregroundStyle(selected ? Theme.background : Theme.textSecondary)
                }
                .buttonStyle(PressStyle())
                .accessibilityLabel("Speed \(s.formatted()) times")
                .accessibilityAddTraits(selected ? .isSelected : [])
            }
        }
    }

    private func upNext(_ pb: PlaybackState) -> some View {
        Button { queueOpen = true } label: {
            HStack(spacing: 12) {
                Image(systemName: "list.bullet").foregroundStyle(Theme.textSecondary).frame(width: 36)
                VStack(alignment: .leading, spacing: 2) {
                    Text(pb.queue.isEmpty ? "Queue" : "Up next · \(pb.queue.count) in queue").font(.caption).foregroundStyle(Theme.textTertiary)
                    Text(pb.queue.first.map { $0.title ?? $0.url } ?? "Nothing queued").font(.subheadline.weight(.semibold)).lineLimit(1)
                }
                Spacer(minLength: 0)
                Image(systemName: "chevron.right").font(.footnote.weight(.semibold)).foregroundStyle(Theme.textTertiary)
            }
            .padding(.horizontal, 14).frame(minHeight: 60).frame(maxWidth: .infinity)
            .background(Theme.surface, in: RoundedRectangle(cornerRadius: 16))
            .overlay(RoundedRectangle(cornerRadius: 16).strokeBorder(Theme.border, lineWidth: 1))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityIdentifier("up-next")
    }
}

/// The player in a sheet, for layouts where the mini player is the entry point.
struct PlayerSheet: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            ScrollView {
                if model.hasMedia {
                    PlayerPanel().padding(Theme.Space.m)
                } else {
                    ContentUnavailableView("Nothing playing", systemImage: "play.slash", description: Text("Send a link from any app with Share → Pi TV."))
                        .padding(.top, 60)
                }
            }
            .background(Theme.background)
            .navigationTitle("Now playing").navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Menu {
                        Button("Stop playback", systemImage: "stop.fill", role: .destructive) { model.playback("stop"); dismiss() }
                    } label: { Image(systemName: "ellipsis.circle") }.accessibilityLabel("More")
                }
                ToolbarItem(placement: .topBarTrailing) { Button("Done") { dismiss() } }
            }
        }
        .presentationDetents([.large])
        .onChange(of: model.hasMedia) { _, has in if !has { dismiss() } }
    }
}

// MARK: volume

/// Mute, −, slider, +, value. One pill, as wide as the screen.
struct VolumeBar: View {
    @Environment(AppModel.self) private var model
    @State private var dragging: Double?
    @State private var lastSent = -1

    private var level: Double { dragging ?? Double(model.hubState?.volume.level ?? 0) }
    private var muted: Bool { model.hubState?.volume.muted ?? false }

    var body: some View {
        HStack(spacing: 2) {
            barButton(muted ? "speaker.slash.fill" : "speaker.fill", "Mute", id: "volume-mute") { model.volume("toggle_mute") }
                .foregroundStyle(muted ? Theme.warn : Theme.textSecondary)
            barButton("minus", "Volume down", id: "volume-down") { model.volume("step", -5) }
            Slider(value: Binding(get: { level }, set: { v in
                dragging = v
                let r = Int(v.rounded())
                if abs(r - lastSent) >= 2 { lastSent = r; model.setVolume(r) }
            }), in: 0...100) { editing in
                if !editing, let v = dragging { model.setVolume(Int(v.rounded())); dragging = nil; lastSent = -1 }
            }
            .tint(Theme.accent).accessibilityLabel("Volume").accessibilityValue("\(Int(level)) percent").accessibilityIdentifier("volume-slider")
            barButton("plus", "Volume up", id: "volume-up") { model.volume("step", 5) }
            Text("\(Int(level))").font(.subheadline.weight(.semibold).monospacedDigit()).foregroundStyle(Theme.textSecondary)
                .frame(width: 34, alignment: .trailing).padding(.trailing, 8).accessibilityHidden(true)
        }
        .padding(.horizontal, 6).frame(height: 50).background(Theme.surface, in: Capsule())
    }

    private func barButton(_ icon: String, _ label: String, id: String, _ action: @escaping () -> Void) -> some View {
        Button {
            Haptics.tap(.light)
            action()
        } label: {
            Image(systemName: icon).font(.body.weight(.semibold)).frame(width: Theme.tapTarget, height: Theme.tapTarget).contentShape(Circle())
        }
        .buttonStyle(PressStyle()).accessibilityLabel(label).accessibilityIdentifier(id)
    }
}

/// Compact − 45 + for the Adaptive bottom bar. Tapping the number mutes.
struct VolumePill: View {
    @Environment(AppModel.self) private var model
    private var muted: Bool { model.hubState?.volume.muted ?? false }

    var body: some View {
        HStack(spacing: 0) {
            button("minus", "Volume down", id: "volume-down") { model.volume("step", -5) }
            Button {
                Haptics.tap(.light)
                model.volume("toggle_mute")
            } label: {
                HStack(spacing: 5) {
                    Image(systemName: muted ? "speaker.slash.fill" : "speaker.wave.2.fill").font(.footnote)
                    Text("\(model.hubState?.volume.level ?? 0)").font(.subheadline.weight(.semibold).monospacedDigit())
                }
                .foregroundStyle(muted ? Theme.warn : Theme.textSecondary).frame(minWidth: 52, minHeight: 48).contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel(muted ? "Unmute" : "Mute").accessibilityValue("Volume \(model.hubState?.volume.level ?? 0)")
            .accessibilityIdentifier("volume-mute")
            button("plus", "Volume up", id: "volume-up") { model.volume("step", 5) }
        }
        .background(Theme.surfaceHigh, in: Capsule())
    }

    private func button(_ icon: String, _ label: String, id: String, _ action: @escaping () -> Void) -> some View {
        Button {
            Haptics.tap(.light)
            action()
        } label: {
            Image(systemName: icon).font(.body.weight(.semibold)).frame(width: Theme.tapTarget, height: 48).contentShape(Rectangle())
        }
        .buttonStyle(PressStyle()).accessibilityLabel(label).accessibilityIdentifier(id)
    }
}

/// Tall + / − under the right thumb, like the rocker on a physical remote.
struct VolumeRocker: View {
    @Environment(AppModel.self) private var model
    private var muted: Bool { model.hubState?.volume.muted ?? false }

    var body: some View {
        VStack(spacing: 0) {
            rocker("plus", "Volume up", id: "volume-up") { model.volume("step", 5) }
            Button {
                Haptics.tap(.light)
                model.volume("toggle_mute")
            } label: {
                VStack(spacing: 2) {
                    Image(systemName: muted ? "speaker.slash.fill" : "speaker.wave.2.fill").font(.caption)
                    Text("\(model.hubState?.volume.level ?? 0)").font(.footnote.weight(.bold).monospacedDigit())
                }
                .foregroundStyle(muted ? Theme.warn : Theme.textSecondary).frame(width: 66, height: 36).contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel(muted ? "Unmute" : "Mute").accessibilityValue("Volume \(model.hubState?.volume.level ?? 0)")
            .accessibilityIdentifier("volume-mute")
            rocker("minus", "Volume down", id: "volume-down") { model.volume("step", -5) }
        }
        .frame(width: 66).background(Theme.surface, in: Capsule())
    }

    private func rocker(_ icon: String, _ label: String, id: String, _ action: @escaping () -> Void) -> some View {
        Button {
            Haptics.tap(.light)
            action()
        } label: {
            Image(systemName: icon).font(.title3.weight(.semibold)).frame(width: 66, height: 56).contentShape(Rectangle())
        }
        .buttonStyle(PressStyle()).accessibilityLabel(label).accessibilityIdentifier(id)
    }
}
