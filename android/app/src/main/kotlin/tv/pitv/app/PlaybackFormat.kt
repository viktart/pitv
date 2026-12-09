package tv.pitv.app

/** Position to show now: the last reported position plus elapsed time while actually playing, clamped to the duration. */
fun estimatePosition(
    reported: Double?,
    stampMs: Long,
    nowMs: Long,
    speed: Double,
    playing: Boolean,
    duration: Double?,
): Double {
    val base = reported ?: 0.0
    if (!playing) return base
    val p = base + maxOf(0L, nowMs - stampMs) / 1000.0 * speed
    return if (duration != null) minOf(p, duration) else p
}

fun formatTime(seconds: Double): String {
    val t = maxOf(0, seconds.toInt())
    return if (t >= 3600) "%d:%02d:%02d".format(t / 3600, t % 3600 / 60, t % 60) else "%d:%02d".format(t / 60, t % 60)
}
