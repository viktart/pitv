import ActivityKit
import AppIntents
import PiTVKit
import SwiftUI
import WidgetKit

@main
struct PiTVLiveActivityBundle: WidgetBundle {
    var body: some Widget { PiTVLiveActivityWidget() }
}

struct PiTVLiveActivityWidget: Widget {
    var body: some WidgetConfiguration {
        ActivityConfiguration(for: PiTVActivityAttributes.self) { context in
            LockScreenCard(state: context.state, hubName: context.attributes.hubName, isStale: context.isStale)
                .activityBackgroundTint(Color.black.opacity(0.85))
                .activitySystemActionForegroundColor(.white)
        } dynamicIsland: { context in
            DynamicIsland {
                DynamicIslandExpandedRegion(.leading) { Image(systemName: context.state.content.paused ? "pause.fill" : "play.fill").font(.title3) }
                DynamicIslandExpandedRegion(.center) {
                    Text(context.state.content.title).font(.subheadline.weight(.semibold)).lineLimit(1)
                }
                DynamicIslandExpandedRegion(.bottom) { Controls(compact: true) }
            } compactLeading: {
                Image(systemName: context.state.content.paused ? "pause.fill" : "play.fill")
            } compactTrailing: {
                Image(systemName: "tv")
            } minimal: {
                Image(systemName: "tv")
            }
        }
    }
}

/// Title, progress and the five buttons.
struct LockScreenCard: View {
    let state: PiTVActivityAttributes.ContentState
    let hubName: String
    let isStale: Bool

    var body: some View {
        let c = state.content
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                VStack(alignment: .leading, spacing: 2) {
                    Text(c.title).font(.headline).lineLimit(2)
                    Text("\(c.source) · \(hubName)").font(.caption).foregroundStyle(.secondary)
                }
                Spacer()
                if c.live { Text("LIVE").font(.caption.bold()).padding(.horizontal, 6).padding(.vertical, 2).background(.red, in: Capsule()) }
            }
            progress(c).opacity(isStale ? 0.35 : 1)
            if let message = state.message {
                Text(message).font(.caption).foregroundStyle(.orange)
            } else if isStale {
                Text("Not updated for 5 min · open Pi TV").font(.caption).foregroundStyle(.secondary)
            }
            Controls(compact: false)
        }
        .padding()
    }

    @ViewBuilder private func progress(_ c: LiveActivityContent) -> some View {
        if c.live {
            EmptyView()
        } else if !c.paused, !isStale, let range = c.timerRange {
            VStack(spacing: 2) {
                ProgressView(timerInterval: range, countsDown: false) { EmptyView() } currentValueLabel: { EmptyView() }
                if c.showsEndTime, let end = c.predictedEnd {
                    HStack { Spacer(); Text("ends ").font(.caption2) + Text(end, style: .time).font(.caption2) }.foregroundStyle(.secondary)
                } else {
                    HStack { Text(clock(c.elapsed ?? 0)); Spacer(); Text(clock(c.duration ?? 0)) }.font(.caption2).foregroundStyle(.secondary)
                }
            }
        } else if let p = c.pausedProgress {
            VStack(spacing: 2) {
                ProgressView(value: p)
                HStack { Text(clock(c.elapsed ?? 0)); Spacer(); Text(clock(c.duration ?? 0)) }.font(.caption2).foregroundStyle(.secondary)
            }
        }
    }

    private func clock(_ s: Double) -> String { LiveActivityContent.clock(s) }
}

/// −10 s · Play/Pause · +10 s · Volume − · Volume +
struct Controls: View {
    let compact: Bool

    var body: some View {
        HStack(spacing: compact ? 14 : 22) {
            Button(intent: SeekBackActivityIntent()) { Image(systemName: "gobackward.10") }
            Button(intent: PlayPauseActivityIntent()) { Image(systemName: "playpause.fill") }
            Button(intent: SeekForwardActivityIntent()) { Image(systemName: "goforward.10") }
            Spacer(minLength: 0)
            Button(intent: VolumeDownActivityIntent()) { Image(systemName: "speaker.minus.fill") }
            Button(intent: VolumeUpActivityIntent()) { Image(systemName: "speaker.plus.fill") }
        }
        .font(compact ? .body : .title3)
        .buttonStyle(.plain)
        .foregroundStyle(.white)
    }
}
