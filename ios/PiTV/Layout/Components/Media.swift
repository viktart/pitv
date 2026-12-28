import PiTVKit
import SwiftUI

enum TimeFormat {
    static func clock(_ seconds: Double) -> String {
        let t = Int(max(0, seconds))
        return t >= 3600 ? String(format: "%d:%02d:%02d", t / 3600, t % 3600 / 60, t % 60) : String(format: "%d:%02d", t / 60, t % 60)
    }
}

/// The picture of what plays: a web address, or a path on the hub (the YouTube app's), which needs this phone's token.
struct Artwork: View {
    @Environment(AppModel.self) private var model
    let url: String?
    @State private var hubPicture: (path: String, image: UIImage)?
    private static let cache = NSCache<NSString, UIImage>()

    var body: some View {
        Group {
            if let url, HubHTTP.isHubPicture(url) {
                if let hubPicture, hubPicture.path == url { fill(Image(uiImage: hubPicture.image)) } else { placeholder }
            } else {
                AsyncImage(url: url.flatMap(URL.init(string:))) { phase in
                    switch phase {
                    case .success(let image): fill(image)
                    default: placeholder
                    }
                }
            }
        }
        .task(id: url) { await load() }
        .accessibilityHidden(true)
    }

    private var placeholder: some View { Theme.accentFill.overlay(Image(systemName: "play.fill").foregroundStyle(Theme.accentText)) }

    private func fill(_ image: Image) -> some View { image.resizable().aspectRatio(16 / 9, contentMode: .fill) }

    private func load() async {
        guard let url, HubHTTP.isHubPicture(url), let http = model.http else { return }
        let key = "\(http.base.absoluteString)\(url)" as NSString
        var image = Self.cache.object(forKey: key)
        if image == nil, let data = try? await http.picture(url) { image = UIImage(data: data) }
        guard let image else { return }
        Self.cache.setObject(image, forKey: key)
        hubPicture = (url, image)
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
        if let pb = model.playback, pb.isApp, model.hasMedia {
            AppPlayerPanel(playback: pb)
        } else if let pb = model.playback, model.hasMedia {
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

/// Never redrawn: the position updates (one a second while playing) would rebuild the open menu, and a tap on it was lost.
private struct PlayerMoreMenu: View, Equatable {
    let stop: () -> Void

    nonisolated static func == (a: Self, b: Self) -> Bool { true }

    var body: some View {
        Menu {
            Button("Stop playback", systemImage: "stop.fill", role: .destructive, action: stop)
        } label: { Image(systemName: "ellipsis.circle") }.accessibilityLabel("More")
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
            .safeAreaInset(edge: .bottom, spacing: 0) {
                // Always in reach, however far the player is scrolled.
                if model.hasMedia {
                    VolumeBar().padding(.horizontal, Theme.Space.m).padding(.vertical, 8).background(Theme.background)
                }
            }
            .background(Theme.background)
            .navigationTitle("Now playing").navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    PlayerMoreMenu { model.playback("stop"); dismiss() }.equatable()
                }
                ToolbarItem(placement: .topBarTrailing) { Button("Done") { dismiss() } }
            }
        }
        .presentationDetents([.large])
        .onChange(of: model.hasMedia) { _, has in if !has { dismiss() } }
    }
}
