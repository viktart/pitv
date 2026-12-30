import PiTVKit
import SwiftUI

// MARK: the YouTube app's video (E13-S12, ADR-024)

/// The place of the strip. It has one height, whatever is in it, so that what is below does not move when a video starts.
struct AppStripSlot: View {
    @Environment(AppModel.self) private var model
    var onOpen: () -> Void
    static let height: CGFloat = 136

    var body: some View {
        Group {
            if let pb = model.appVideo {
                AppStrip(playback: pb, onOpen: onOpen)
            } else if model.hasMedia {
                // No video in the app: a video of the TV player may wait behind it.
                MiniPlayer(onOpen: onOpen)
            } else {
                Text("Controls for a video in YouTube show here.")
                    .font(.footnote).foregroundStyle(Theme.textTertiary).frame(maxWidth: .infinity, maxHeight: .infinity)
                    .overlay(RoundedRectangle(cornerRadius: 18).strokeBorder(Theme.border, style: StrokeStyle(lineWidth: 1, dash: [4, 3])))
            }
        }
        .frame(height: Self.height)
    }
}

/// Title, seek bar and the buttons, next to the D-pad that YouTube needs for browsing.
struct AppStrip: View {
    @Environment(AppModel.self) private var model
    let playback: PlaybackState
    var onOpen: () -> Void

    private var info: AppPlayerInfo { playback.appPlayer ?? AppPlayerInfo(app: "") }

    var body: some View {
        VStack(spacing: 4) {
            Button(action: onOpen) {
                HStack(spacing: 6) {
                    Text(playback.item?.title ?? "Video").font(.subheadline.weight(.semibold)).lineLimit(1)
                    Image(systemName: "chevron.up").font(.caption2.weight(.bold)).foregroundStyle(Theme.textTertiary)
                    Spacer(minLength: 0)
                }
                .frame(minHeight: 28).contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel("Now playing: \(playback.item?.title ?? "video")").accessibilityHint("Open player")
            .accessibilityIdentifier("app-strip-title")
            AppSeekBar(playback: playback, compact: true)
            HStack(spacing: 0) {
                if info.offers("seek") { button("gobackward.10", "Back 10 seconds", "app-seek-back") { model.playback("seek", -10) } }
                button(model.isPlaying ? "pause.fill" : "play.fill", model.isPlaying ? "Pause" : "Play", "app-play") { model.playback("toggle") }
                if info.offers("seek") { button("goforward.10", "Forward 10 seconds", "app-seek-forward") { model.playback("seek", 10) } }
                if info.offers("next") { button("forward.end.fill", "Next video", "app-next") { model.appControl("next") } }
                if info.offers("subtitles") { button("captions.bubble", "Subtitles on or off", "app-subtitles") { model.appControl("subtitles") } }
                if info.offers("speed_step") {
                    button("tortoise", "Slower", "app-slower") { model.appControl("speed_step", "down") }
                    button("hare", "Faster", "app-faster") { model.appControl("speed_step", "up") }
                }
            }
        }
        .padding(.horizontal, 10).padding(.vertical, 6).frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Theme.surfaceHigh.opacity(0.9), in: RoundedRectangle(cornerRadius: 18))
        .overlay(RoundedRectangle(cornerRadius: 18).strokeBorder(Theme.accent.opacity(0.25), lineWidth: 1))
        .accessibilityElement(children: .contain).accessibilityIdentifier("app-strip")
    }

    private func button(_ icon: String, _ label: String, _ id: String, _ action: @escaping () -> Void) -> some View {
        Button {
            Haptics.tap(.light)
            action()
        } label: {
            Image(systemName: icon).font(.body.weight(.semibold)).frame(maxWidth: .infinity, minHeight: Theme.tapTarget)
                .contentShape(Rectangle())
        }
        .buttonStyle(PressStyle()).accessibilityLabel(label).accessibilityIdentifier(id)
    }
}

/// The position, and a slider when the video can be seeked. `compact` puts the times beside it, for the strip. A live stream
/// says so; a video whose position the hub cannot tell shows nothing.
struct AppSeekBar: View {
    @Environment(AppModel.self) private var model
    let playback: PlaybackState
    var compact = false
    @State private var scrub: Double?

    var body: some View {
        if playback.live {
            Text("LIVE").font(.caption.bold()).foregroundStyle(Theme.danger).frame(minHeight: 34)
        } else if let duration = playback.duration, duration > 0 {
            TimelineView(.periodic(from: .now, by: 0.25)) { ctx in
                let shown = scrub ?? model.displayPosition(at: ctx.date) ?? 0
                let elapsed = Text(TimeFormat.clock(shown))
                let remaining = Text("−" + TimeFormat.clock(duration - shown))
                Group {
                    if compact {
                        HStack(spacing: 8) { elapsed; bar(shown, duration); remaining }
                    } else {
                        VStack(spacing: 2) {
                            bar(shown, duration)
                            HStack { elapsed; Spacer(); remaining }
                        }
                    }
                }
                .font(.caption.monospacedDigit()).foregroundStyle(Theme.textSecondary)
            }
            .frame(minHeight: 34)
        }
    }

    @ViewBuilder private func bar(_ shown: Double, _ duration: Double) -> some View {
        if playback.appPlayer?.offers("seek") == true {
            Slider(value: Binding(get: { min(shown, duration) }, set: { scrub = $0 }), in: 0...max(duration, 1)) { editing in
                if !editing, let v = scrub { model.playback("seek_to", v); scrub = nil }
            }
            .tint(.white).accessibilityLabel("Position").accessibilityValue("\(TimeFormat.clock(shown)) of \(TimeFormat.clock(duration))")
        } else {
            ProgressView(value: min(shown, duration), total: duration).tint(.white).accessibilityLabel("Position")
        }
    }
}

/// The full player for the app's video: no queue, speed value, track menus or full screen switch.
struct AppPlayerPanel: View {
    @Environment(AppModel.self) private var model
    let playback: PlaybackState

    private var info: AppPlayerInfo { playback.appPlayer ?? AppPlayerInfo(app: "") }
    private var appTitle: String { model.apps.first { $0.id == info.app }?.title ?? LiveActivityContent.appName(info.app) }

    var body: some View {
        VStack(spacing: 14) {
            Artwork(url: playback.item?.thumbnail).frame(maxWidth: .infinity).aspectRatio(16 / 9, contentMode: .fit)
                .clipShape(RoundedRectangle(cornerRadius: 20)).overlay(RoundedRectangle(cornerRadius: 20).strokeBorder(Theme.border, lineWidth: 1))
            VStack(alignment: .leading, spacing: 3) {
                Text(playback.item?.title ?? "Video").font(.title3.weight(.bold)).lineLimit(2).frame(maxWidth: .infinity, alignment: .leading)
                HStack(spacing: 8) {
                    if let artist = info.artist { Text(artist).font(.subheadline).foregroundStyle(Theme.textSecondary).lineLimit(1) }
                    Text("In \(appTitle)").font(.caption2.weight(.semibold)).padding(.horizontal, 8).padding(.vertical, 2)
                        .background(Theme.accentFill, in: Capsule()).foregroundStyle(Theme.accentText)
                        .accessibilityIdentifier("in-app")
                }
            }
            AppSeekBar(playback: playback)
            HStack(spacing: 34) {
                if info.offers("seek") {
                    RoundIconButton(icon: "gobackward.10", label: "Back 10 seconds", size: 60, showsLabel: false) { model.playback("seek", -10) }
                }
                PlayPauseButton(size: 84, showsLabel: false)
                if info.offers("seek") {
                    RoundIconButton(icon: "goforward.10", label: "Forward 10 seconds", size: 60, showsLabel: false) { model.playback("seek", 10) }
                }
            }
            .frame(maxWidth: .infinity)
            HStack(alignment: .top, spacing: 12) {
                if info.offers("previous") { small("backward.end.fill", "Previous", "Previous video") { model.appControl("previous") } }
                if info.offers("next") { small("forward.end.fill", "Next", "Next video") { model.appControl("next") } }
                if info.offers("subtitles") { small("captions.bubble", "Subtitles", "Subtitles on or off") { model.appControl("subtitles") } }
                if info.offers("speed_step") {
                    small("tortoise", "Slower", "Slower") { model.appControl("speed_step", "down") }
                    small("hare", "Faster", "Faster") { model.appControl("speed_step", "up") }
                }
            }
            .frame(maxWidth: .infinity)
        }
    }

    private func small(_ icon: String, _ title: String, _ label: String, _ action: @escaping () -> Void) -> some View {
        Button {
            Haptics.tap(.light)
            action()
        } label: {
            VStack(spacing: 4) {
                Image(systemName: icon).font(.body.weight(.semibold)).frame(width: 52, height: 52).background(Theme.surface, in: Circle())
                Text(title).font(.caption).foregroundStyle(Theme.textSecondary).lineLimit(1).minimumScaleFactor(0.8).accessibilityHidden(true)
            }
            .frame(maxWidth: .infinity).contentShape(Rectangle())
        }
        .buttonStyle(PressStyle()).accessibilityLabel(label).accessibilityIdentifier("app-player-\(title.lowercased())")
    }
}
