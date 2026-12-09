import PiTVKit
import SwiftUI
import UIKit

/// The pointer surface: one finger moves, tap clicks, two-finger tap right-clicks, two fingers scroll,
/// press-and-hold then move drags (FR-INPUT-03). Sensitivity, scroll speed and natural scrolling come from Settings.
struct TrackpadSurface: View {
    @Environment(AppModel.self) private var model
    @AppStorage("sensitivity") private var sensitivity = 1.0
    @AppStorage("naturalScroll") private var naturalScroll = true
    @AppStorage("scrollSpeed") private var scrollSpeed = 1.0
    var showsHints = true

    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 28).fill(Theme.surface)
            if showsHints { hints.allowsHitTesting(false) }
            TrackpadGestures(
                onMove: { d in
                    let r = TrackpadMath.pointerDelta(dx: d.width, dy: d.height, sensitivity: sensitivity)
                    model.movePointer(dx: r.dx, dy: r.dy)
                },
                onScroll: { d in
                    let notches = TrackpadMath.scrollNotches(translation: d.height, natural: naturalScroll, speed: scrollSpeed)
                    model.scrollPointer(dx: 0, dy: notches)
                },
                onTap: { Haptics.tap(.light); model.button(.left, .click) },
                onTwoFingerTap: { Haptics.tap(.medium); model.button(.right, .click) },
                onDragBegan: { Haptics.tap(.medium); model.button(.left, .down) },
                onDragEnded: { model.button(.left, .up) }
            )
        }
        .clipShape(RoundedRectangle(cornerRadius: 28))
        .overlay(RoundedRectangle(cornerRadius: 28).strokeBorder(Theme.border, lineWidth: 1))
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("Trackpad")
        .accessibilityHint("Drag to move the pointer, tap to click, two fingers to scroll")
        .accessibilityIdentifier("trackpad")
        .accessibilityAddTraits(.allowsDirectInteraction)
        .accessibilityAction(named: "Click") { model.button(.left, .click) }
        .accessibilityAction(named: "Right click") { model.button(.right, .click) }
        .accessibilityAction(named: "Scroll up") { model.scrollPointer(dx: 0, dy: -scrollSpeed) }
        .accessibilityAction(named: "Scroll down") { model.scrollPointer(dx: 0, dy: scrollSpeed) }
    }

    private var hints: some View {
        VStack(alignment: .leading, spacing: 8) {
            hint("1", "finger moves · tap clicks")
            hint("2", "fingers scroll · tap right-clicks")
            hint("↧", "hold, then move to drag")
            Spacer()
        }
        .padding(20).frame(maxWidth: .infinity, alignment: .leading)
    }

    private func hint(_ glyph: String, _ text: String) -> some View {
        HStack(spacing: 8) {
            Text(glyph).fontWeight(.bold).foregroundStyle(Theme.textSecondary).frame(width: 20)
            Text(text)
        }
        .font(.footnote).foregroundStyle(Theme.textTertiary)
    }
}

/// UIKit gesture recognizers, because SwiftUI cannot tell one finger from two.
struct TrackpadGestures: UIViewRepresentable {
    var onMove: @MainActor (CGSize) -> Void
    var onScroll: @MainActor (CGSize) -> Void
    var onTap: @MainActor () -> Void
    var onTwoFingerTap: @MainActor () -> Void
    var onDragBegan: @MainActor () -> Void
    var onDragEnded: @MainActor () -> Void

    func makeCoordinator() -> Coordinator { Coordinator() }

    func makeUIView(context: Context) -> UIView {
        let view = UIView()
        view.backgroundColor = .clear
        view.isMultipleTouchEnabled = true
        let c = context.coordinator

        let move = UIPanGestureRecognizer(target: c, action: #selector(Coordinator.move(_:)))
        move.minimumNumberOfTouches = 1; move.maximumNumberOfTouches = 1
        let scroll = UIPanGestureRecognizer(target: c, action: #selector(Coordinator.scroll(_:)))
        scroll.minimumNumberOfTouches = 2; scroll.maximumNumberOfTouches = 2
        let tap = UITapGestureRecognizer(target: c, action: #selector(Coordinator.tap(_:)))
        let twoTap = UITapGestureRecognizer(target: c, action: #selector(Coordinator.twoFingerTap(_:)))
        twoTap.numberOfTouchesRequired = 2
        let hold = UILongPressGestureRecognizer(target: c, action: #selector(Coordinator.hold(_:)))
        hold.minimumPressDuration = 0.35; hold.numberOfTouchesRequired = 1

        // A quick move starts as a pan; a held finger becomes a drag. They must not both win.
        move.require(toFail: hold)
        for g in [move, scroll, tap, twoTap, hold] { view.addGestureRecognizer(g) }
        return view
    }

    func updateUIView(_ uiView: UIView, context: Context) {
        let c = context.coordinator
        c.onMove = onMove; c.onScroll = onScroll; c.onTap = onTap
        c.onTwoFingerTap = onTwoFingerTap; c.onDragBegan = onDragBegan; c.onDragEnded = onDragEnded
    }

    @MainActor final class Coordinator: NSObject {
        var onMove: @MainActor (CGSize) -> Void = { _ in }
        var onScroll: @MainActor (CGSize) -> Void = { _ in }
        var onTap: @MainActor () -> Void = {}
        var onTwoFingerTap: @MainActor () -> Void = {}
        var onDragBegan: @MainActor () -> Void = {}
        var onDragEnded: @MainActor () -> Void = {}
        private var holdLast = CGPoint.zero

        @objc func move(_ g: UIPanGestureRecognizer) {
            guard g.state == .began || g.state == .changed, let v = g.view else { return }
            let t = g.translation(in: v)
            g.setTranslation(.zero, in: v)
            onMove(CGSize(width: t.x, height: t.y))
        }

        @objc func scroll(_ g: UIPanGestureRecognizer) {
            guard g.state == .began || g.state == .changed, let v = g.view else { return }
            let t = g.translation(in: v)
            g.setTranslation(.zero, in: v)
            onScroll(CGSize(width: t.x, height: t.y))
        }

        @objc func tap(_ g: UITapGestureRecognizer) { if g.state == .ended { onTap() } }
        @objc func twoFingerTap(_ g: UITapGestureRecognizer) { if g.state == .ended { onTwoFingerTap() } }

        @objc func hold(_ g: UILongPressGestureRecognizer) {
            guard let v = g.view else { return }
            let p = g.location(in: v)
            switch g.state {
            case .began:
                holdLast = p
                onDragBegan()
            case .changed:
                onMove(CGSize(width: p.x - holdLast.x, height: p.y - holdLast.y))
                holdLast = p
            case .ended, .cancelled, .failed:
                onDragEnded()
            default: break
            }
        }
    }
}
