package tv.pitv.app.layout

import tv.pitv.core.AppTile
import tv.pitv.core.Foreground
import tv.pitv.core.QuickAction
import kotlin.math.abs
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min

/** What the TV is showing, as far as the remote cares. The Adaptive layout builds its controls from this. */
enum class TvContext(val title: String) {
    Launcher("Launcher"),
    Player("Player"),
    Browse("Browser & desktop"),
    App("App"),
    ;

    companion object {
        /** Browser names the hub reports as `foreground.app` (they come from `browser.browsers` in the hub config). */
        private val browserNames = setOf("brave", "chromium", "chrome", "firefox", "browser")

        /** Hub `foreground.app` is `launcher`, `mpv`, `desktop`, `mirroring`, `unknown`, an apps.yaml id or a browser name. */
        fun resolve(
            foreground: Foreground?,
            apps: List<AppTile>,
        ): TvContext {
            val name = foreground?.app ?: return Launcher
            return when (name) {
                "launcher", "mirroring" -> Launcher
                "mpv" -> Player
                "desktop", "unknown" -> Browse
                else ->
                    when {
                        name.lowercase() in browserNames -> Browse
                        else -> apps.firstOrNull { it.id == name }?.let { if (it.kind == "browser") Browse else App } ?: App
                    }
            }
        }

        /** A human name for the header: "Launcher", "Player", "YouTube", "Brave". */
        fun title(
            foreground: Foreground?,
            apps: List<AppTile>,
        ): String {
            val name = foreground?.app ?: return "Launcher"
            return when (name) {
                "launcher" -> "Launcher"
                "mpv" -> "Player"
                "desktop" -> "Desktop"
                "mirroring" -> "Screen mirroring"
                "unknown" -> "Another window"
                else -> apps.firstOrNull { it.id == name }?.title ?: name.replaceFirstChar { it.uppercase() }
            }
        }

        /** What "Close" would close, or null when there is nothing: the home screen, or a desktop with no window in front. */
        fun closableTitle(
            foreground: Foreground?,
            apps: List<AppTile>,
        ): String? =
            foreground?.takeIf { it.appId.isNotEmpty() && it.app != "launcher" }?.let { title(it, apps) }
    }
}

/** What fills the middle of the Adaptive center layout, and what its switch button offers instead. */
enum class MainSurface(val title: String) {
    Player("Player"),
    Dpad("D-pad"),
    Trackpad("Trackpad"),
    ;

    data class Pair(val main: MainSurface, val other: MainSurface)

    companion object {
        fun pair(
            context: TvContext,
            hasMedia: Boolean,
        ): Pair =
            when {
                context == TvContext.Player && hasMedia -> Pair(Player, Dpad)
                context == TvContext.Browse -> Pair(Trackpad, Dpad)
                else -> Pair(Dpad, Trackpad)
            }
    }
}

/** Which quick actions are shown where. */
object QuickActionList {
    /** Actions the hub ships that the TV tiles and the power section already cover. */
    private val hiddenIds = setOf("sys.restart-hub", "sys.reboot", "sys.shutdown", "sys.airplay-toggle")

    fun visible(actions: List<QuickAction>): List<QuickAction> = actions.filter { it.id !in hiddenIds }

    /** The ones safe to start with a single tap in passing: those that ask first are left out. */
    fun shortcuts(actions: List<QuickAction>): List<QuickAction> = visible(actions).filter { !it.confirm }
}

/** How a held scroll button keeps scrolling: one full step on the press, then small ones often enough to look smooth. */
object ScrollRepeat {
    const val DELAY_MS = 300L
    const val EVERY_MS = 30L

    /** The part of a press's step sent each time while held. */
    const val FRACTION = 0.25

    /** A release that never arrives must not scroll forever. */
    const val MAX_MS = 30_000L
}

/** Live typing: turns a change in a text field into what has to happen on the TV (Backspaces, then new text). */
object LiveTyping {
    data class Edit(val backspaces: Int, val text: String) {
        val isEmpty get() = backspaces == 0 && text.isEmpty()
    }

    /** Works on code points, which matches what Backspace removes on the Pi for letters and emoji; ZWJ sequences count per part. */
    fun edit(
        old: String,
        new: String,
    ): Edit {
        val o = old.codePoints().toArray()
        val n = new.codePoints().toArray()
        var common = 0
        while (common < o.size && common < n.size && o[common] == n[common]) common++
        return Edit(o.size - common, String(n, common, n.size - common))
    }

    /** The hub accepts at most 4096 bytes per `text` command; stay well under it. */
    fun chunks(
        text: String,
        size: Int = 500,
    ): List<String> {
        val points = text.codePoints().toArray()
        return points.toList().chunked(size).map { part -> String(part.toIntArray(), 0, part.size) }
    }
}

/** Maps a drag to a D-pad key: the dominant axis wins; short drags are taps ("ok"). */
object SwipeKey {
    fun key(
        dx: Float,
        dy: Float,
        threshold: Float = 24f,
    ): String {
        if (abs(dx) < threshold && abs(dy) < threshold) return "ok"
        return if (abs(dx) > abs(dy)) (if (dx > 0) "right" else "left") else (if (dy > 0) "down" else "up")
    }
}

/** Trackpad maths, kept out of the gesture code so it can be tested. Distances are in dp. */
object TrackpadMath {
    /** Pointer delta after the speed-dependent gain (slow = precise, fast = far). */
    fun pointerDelta(
        dx: Double,
        dy: Double,
        sensitivity: Double,
    ): Pair<Double, Double> {
        val gain = sensitivity * (1 + min(hypot(dx, dy) / 20, 2.0))
        return dx * gain to dy * gain
    }

    /** Wheel notches for a two-finger drag. Natural scrolling: the page follows the fingers. Positive = content moves up. */
    fun scrollNotches(
        translation: Double,
        natural: Boolean,
        speed: Double,
        pointsPerNotch: Double = 24.0,
    ): Double {
        val notches = translation / pointsPerNotch * speed
        return if (natural) -notches else notches
    }
}

/** Describes what the D-pad arrows do right now (the player's keys differ from the launcher's). */
data class DPadCaptions(val up: String = "", val down: String = "", val left: String = "", val right: String = "", val ok: String = "") {
    companion object {
        /** mpv bindings from architecture.md: LEFT/RIGHT seek 10 s, UP/DOWN show progress, ENTER pauses. */
        val video = DPadCaptions(up = "info", down = "info", left = "−10 s", right = "+10 s", ok = "pause")
    }
}

data class TouchPoint(val x: Float, val y: Float)

/**
 * Trackpad gestures from raw touches: one finger moves, tap clicks, two fingers scroll, a quick two-finger tap right-clicks,
 * press-and-hold then move drags. Feed it the pressed positions on every pointer event ([onTouches], empty when all lifted)
 * and call [onTick] when [msUntilLongPress] elapses.
 */
class TrackpadGestureMachine(
    private val touchSlop: Float,
    private val out: Output,
    private val longPressMs: Long = 350,
    private val twoFingerTapMs: Long = 400,
) {
    interface Output {
        fun move(
            dx: Float,
            dy: Float,
        )

        fun scroll(
            dx: Float,
            dy: Float,
        )

        fun tap()

        fun twoFingerTap()

        fun dragBegan()

        fun dragEnded()
    }

    private enum class Mode { Idle, Pending, Move, Scroll, Drag }

    private var mode = Mode.Idle
    private var startMs = 0L
    private var maxPointers = 0
    private var lastCount = 0
    private var last: TouchPoint? = null
    private var pendingX = 0f
    private var pendingY = 0f

    fun onTouches(
        timeMs: Long,
        points: List<TouchPoint>,
    ) {
        if (points.isEmpty()) {
            finish(timeMs)
            return
        }
        if (mode == Mode.Idle) {
            mode = Mode.Pending
            startMs = timeMs
            maxPointers = 0
            lastCount = 0
            last = null
            pendingX = 0f
            pendingY = 0f
        }
        maxPointers = max(maxPointers, points.size)
        val centroid = TouchPoint(points.map { it.x }.average().toFloat(), points.map { it.y }.average().toFloat())
        val previous = last
        last = centroid
        // A finger landed or lifted: re-anchor so the centroid jump is not read as movement.
        if (points.size != lastCount || previous == null) {
            lastCount = points.size
            return
        }
        val dx = centroid.x - previous.x
        val dy = centroid.y - previous.y
        when (mode) {
            Mode.Pending -> {
                pendingX += dx
                pendingY += dy
                if (hypot(pendingX, pendingY) > touchSlop) {
                    mode = if (maxPointers >= 2) Mode.Scroll else Mode.Move
                    if (mode == Mode.Scroll) out.scroll(pendingX, pendingY) else out.move(pendingX, pendingY)
                }
            }
            Mode.Move -> {
                if (points.size >= 2) {
                    mode = Mode.Scroll
                    out.scroll(dx, dy)
                } else {
                    out.move(dx, dy)
                }
            }
            Mode.Scroll -> out.scroll(dx, dy)
            Mode.Drag -> out.move(dx, dy)
            Mode.Idle -> Unit
        }
    }

    /** Milliseconds until a held single finger becomes a drag, or null when no long press is possible. */
    fun msUntilLongPress(nowMs: Long): Long? = if (mode == Mode.Pending && maxPointers == 1 && lastCount == 1) max(0L, longPressMs - (nowMs - startMs)) else null

    fun onTick(nowMs: Long) {
        if (mode == Mode.Pending && maxPointers == 1 && lastCount == 1 && nowMs - startMs >= longPressMs) {
            mode = Mode.Drag
            out.dragBegan()
        }
    }

    private fun finish(timeMs: Long) {
        when (mode) {
            Mode.Pending -> if (maxPointers == 1) out.tap() else if (timeMs - startMs <= twoFingerTapMs) out.twoFingerTap()
            Mode.Drag -> out.dragEnded()
            else -> Unit
        }
        mode = Mode.Idle
        last = null
        lastCount = 0
    }
}
