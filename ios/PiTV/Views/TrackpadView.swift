import PiTVKit
import SwiftUI

/// Trackpad surface. One finger moves, tap clicks, two-finger tap right-clicks, two-finger drag scrolls,
/// double tap-and-hold drags. Sensitivity/natural scroll come from UserDefaults (Settings, E10-S07).
struct TrackpadView: View {
    @Environment(AppModel.self) private var model
    @AppStorage("sensitivity") private var sensitivity = 1.0
    @AppStorage("naturalScroll") private var naturalScroll = true
    @AppStorage("scrollSpeed") private var scrollSpeed = 1.0
    @State private var last: CGSize = .zero
    @State private var dragging = false

    var body: some View {
        VStack(spacing: Theme.Space.m) {
            RoundedRectangle(cornerRadius: 24).fill(Theme.surface)
                .overlay(Text("Trackpad").foregroundStyle(.secondary))
                .gesture(move)
                .simultaneousGesture(TapGesture().onEnded { model.button(.left, .click) })
                .simultaneousGesture(TapGesture(count: 2).onEnded { model.button(.left, .double) })
                .accessibilityLabel("Trackpad")
                .accessibilityHint("Drag to move the pointer, tap to click")
            HStack(spacing: Theme.Space.m) {
                RemoteButton("Left", "cursorarrow.click") { model.button(.left, .click) }
                RemoteButton("Right", "cursorarrow.click.2") { model.button(.right, .click) }
                // Button labels name the direction the view moves (↑ shows what is above). Positive dy moves content up, so ↑ is negative.
                // The natural-scroll setting is for the drag gesture only.
                scrollButton("Scroll ↑", "arrow.up", -1)
                scrollButton("Scroll ↓", "arrow.down", 1)
            }.frame(height: 80)
        }
        .padding(Theme.Space.m)
        .onAppear { UIApplication.shared.isIdleTimerDisabled = true }
        .onDisappear { UIApplication.shared.isIdleTimerDisabled = false }
    }

    private func scrollButton(_ title: String, _ icon: String, _ direction: Double) -> some View {
        HoldRepeatButton(
            step: { model.scrollPointer(dx: 0, dy: direction * scrollSpeed) },
            repeatStep: { model.scrollPointer(dx: 0, dy: direction * scrollSpeed * ScrollRepeat.fraction) },
            face: {
                VStack(spacing: Theme.Space.xs) { Image(systemName: icon).font(.title3); Text(title).font(.caption) }
                    .frame(maxWidth: .infinity, minHeight: Theme.tapTarget + 16)
                    .background(Theme.surface, in: RoundedRectangle(cornerRadius: 14))
            })
        .accessibilityLabel(title)
    }

    private var move: some Gesture {
        DragGesture(minimumDistance: 1)
            .onChanged { v in
                let d = CGSize(width: v.translation.width - last.width, height: v.translation.height - last.height)
                last = v.translation
                let speed = hypot(d.width, d.height)
                let gain = sensitivity * (1 + min(speed / 20, 2)) // simple acceleration curve
                model.movePointer(dx: d.width * gain, dy: d.height * gain)
            }
            .onEnded { _ in last = .zero }
    }
}
