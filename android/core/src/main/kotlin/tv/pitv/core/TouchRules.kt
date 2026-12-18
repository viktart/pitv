package tv.pitv.core

import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/**
 * Pure rules of the touch surface (E10-S11). Same constants and test table (`protocol/touch-surface-cases.json`)
 * as `PiTVKit` (`TouchRules.swift`) and the web client (`web/app/core/touch.js`).
 */
object TouchRules {
    const val SLOP = 10.0 // a finger may move this far (px-independent: callers pass dp) and still make a tap
    const val TAP_MAX_SECONDS = 0.25
    const val SWIPE_THRESHOLD = 24.0
    const val SEEK_STEP = 10.0
    const val MOVE_INTERVAL = 1.0 / 30.0
    const val CANCEL_WINDOW = 1.0
    const val TAP_ACCUMULATE_SECONDS = 1.2

    /** The surface scrubs only while mpv is in front with a seekable video (not live, duration known). */
    fun scrubs(
        foregroundApp: String?,
        playback: PlaybackState?,
    ): Boolean {
        if (foregroundApp != "mpv" || playback == null || playback.live) return false
        val d = playback.duration ?: return false
        return d > 0 && (playback.status == "playing" || playback.status == "paused")
    }

    enum class Zone { LEFT, MIDDLE, RIGHT }

    /** Left and right quarters skip, the middle half is OK. Physical left stays "back" in right-to-left layouts. */
    fun zone(
        x: Double,
        width: Double,
    ): Zone {
        if (width <= 0) return Zone.MIDDLE
        val f = x / width
        return if (f < 0.25) {
            Zone.LEFT
        } else if (f >= 0.75) {
            Zone.RIGHT
        } else {
            Zone.MIDDLE
        }
    }

    /**
     * Seconds of video per unit of finger travel: 1 s per 8 when slow (fine control); from 800 per second up, 150 units cross the
     * whole video, never less than 13x the slow rate; in between it blends.
     */
    fun gain(
        unitsPerSecond: Double,
        duration: Double = 0.0,
    ): Double {
        val slow = 1.0 / 8.0
        val fast = max(duration / 150, slow * 13)
        val t = min(max((abs(unitsPerSecond) - 100) / 700, 0.0), 1.0)
        return slow + t * (fast - slow)
    }

    fun clampTarget(
        t: Double,
        duration: Double,
    ): Double = min(max(t, 0.0), max(0.0, duration - 1))

    fun clockText(seconds: Double): String {
        val s = max(0, seconds.roundToInt())
        val h = s / 3600
        val m = s % 3600 / 60
        val sec = s % 60
        return if (h > 0) "%d:%02d:%02d".format(h, m, sec) else "%d:%02d".format(m, sec)
    }

    fun deltaText(delta: Double): String = (if (delta >= 0) "+" else "\u2212") + clockText(abs(delta))

    /** The key a drag means outside the player: the dominant axis wins, short drags are OK. */
    fun swipeKey(
        dx: Double,
        dy: Double,
        threshold: Double = SWIPE_THRESHOLD,
    ): String {
        if (abs(dx) < threshold && abs(dy) < threshold) return "ok"
        return if (abs(dx) > abs(dy)) (if (dx > 0) "right" else "left") else (if (dy > 0) "down" else "up")
    }

    sealed interface Action {
        data class ScrubBegin(val position: Double) : Action

        data class ScrubMove(val position: Double, val delta: Double) : Action

        data class ScrubEnd(val position: Double) : Action

        data object ScrubCancel : Action

        data class Seek(val seconds: Double) : Action

        data class Key(val key: String) : Action
    }

    private enum class Phase { UNDECIDED, SCRUBBING, VERTICAL }

    /** Classifies one touch from finger down to lift: feed it [update] for each movement and [end] on lift. */
    class Gesture(
        private val startX: Double,
        private val width: Double,
        // `scrubbing` is fixed at touch-down: a drag that started in one mode finishes in it
        private val scrubbing: Boolean,
        private val startPosition: Double = 0.0,
        private val duration: Double = 0.0,
    ) {
        private var phase = Phase.UNDECIDED
        private var lastX = 0.0
        private var lastT = 0.0
        private var lastSent = -1.0
        var target = startPosition
            private set
        private var tx = 0.0
        private var ty = 0.0

        val isScrubbing: Boolean get() = phase == Phase.SCRUBBING
        val delta: Double get() = target - startPosition

        /** [tx], [ty]: finger travel since touch-down; [t]: seconds since touch-down. */
        fun update(
            tx: Double,
            ty: Double,
            t: Double,
        ): List<Action> {
            this.tx = tx
            this.ty = ty
            if (!scrubbing) return emptyList()
            val out = mutableListOf<Action>()
            if (phase == Phase.UNDECIDED) {
                if (abs(tx) > SLOP && abs(tx) > abs(ty)) {
                    phase = Phase.SCRUBBING
                    out += Action.ScrubBegin(startPosition)
                } else if (abs(ty) > SLOP) {
                    phase = Phase.VERTICAL
                }
            }
            if (phase != Phase.SCRUBBING) return out
            val dt = max(t - lastT, 0.001)
            val dx = tx - lastX
            lastX = tx
            lastT = t
            target = clampTarget(target + dx * gain(dx / dt, duration), duration)
            if (t - lastSent >= MOVE_INTERVAL) {
                lastSent = t
                out += Action.ScrubMove(target, delta)
            }
            return out
        }

        fun end(t: Double): List<Action> {
            if (!scrubbing) return listOf(Action.Key(swipeKey(tx, ty)))
            return when (phase) {
                Phase.SCRUBBING -> listOf(if (abs(delta) <= CANCEL_WINDOW) Action.ScrubCancel else Action.ScrubEnd(target))
                Phase.VERTICAL -> if (abs(ty) >= SWIPE_THRESHOLD) listOf(Action.Key(if (ty > 0) "down" else "up")) else emptyList()
                Phase.UNDECIDED ->
                    if (t >= TAP_MAX_SECONDS || abs(tx) > SLOP || abs(ty) > SLOP) {
                        emptyList()
                    } else {
                        when (zone(startX, width)) {
                            Zone.LEFT -> listOf(Action.Seek(-SEEK_STEP))
                            Zone.RIGHT -> listOf(Action.Seek(SEEK_STEP))
                            Zone.MIDDLE -> listOf(Action.Key("ok"))
                        }
                    }
            }
        }
    }

    /** Edge taps in a row add up (three right taps = +30 s). */
    class SkipAccumulator {
        var total = 0.0
            private set
        private var lastAt = -1e9

        fun add(
            seconds: Double,
            now: Double,
        ): Double {
            if (now - lastAt > TAP_ACCUMULATE_SECONDS || (total != 0.0 && (total > 0) != (seconds > 0))) total = 0.0
            total += seconds
            lastAt = now
            return total
        }

        companion object {
            fun label(total: Double): String = (if (total >= 0) "+" else "\u2212") + abs(total).toInt()
        }
    }
}
