package tv.pitv.app.media

import tv.pitv.app.Link
import tv.pitv.app.hasMedia
import tv.pitv.core.PlaybackState

/** How far the notification's back and forward buttons seek, in seconds (FR-APP-09). */
const val SEEK_STEP_SECONDS = 10

/** What the notification and the media session show, derived from a hub playback snapshot. */
data class NowPlaying(
    val title: String,
    val hubName: String,
    val status: Status,
    val positionMs: Long,
    val durationMs: Long?,
    val speed: Float,
    val live: Boolean,
    val thumbnailUrl: String?,
) {
    enum class Status { Loading, Playing, Paused }

    val playing get() = status == Status.Playing

    /** The system may draw a progress bar and offer scrubbing only for a known length. */
    val seekable get() = !live && durationMs != null && durationMs > 0
}

/** Null when nothing is loaded in the player (idle or error): there is nothing to control. */
fun PlaybackState?.toNowPlaying(hubName: String): NowPlaying? {
    if (this == null || !hasMedia) return null
    val name = item?.title?.trim()?.takeIf { it.isNotEmpty() } ?: item?.url?.takeIf { it.isNotBlank() } ?: "Pi TV"
    return NowPlaying(
        title = name,
        hubName = hubName,
        status =
            when {
                status == "loading" -> NowPlaying.Status.Loading
                paused -> NowPlaying.Status.Paused
                else -> NowPlaying.Status.Playing
            },
        positionMs = ((position ?: 0.0).coerceAtLeast(0.0) * 1000).toLong(),
        durationMs = duration?.takeIf { it > 0 }?.let { (it * 1000).toLong() },
        speed = speed.toFloat(),
        live = live,
        thumbnailUrl = item?.thumbnail?.takeIf { it.isNotBlank() },
    )
}

/** The notification exists exactly while the phone is connected to a hub that has something loaded, and the user allows it. */
fun shouldShowMediaNotification(
    enabled: Boolean,
    link: Link,
    playback: PlaybackState?,
) = enabled && link == Link.Connected && playback.hasMedia

/**
 * Whether a change needs the notification to be posted again. Position ticks every second and only feed the media session, so
 * they must not repost it: that would flicker the shade and burn battery.
 */
fun needsRepost(
    old: NowPlaying?,
    new: NowPlaying,
    hadArt: Boolean,
    hasArt: Boolean,
) = old == null ||
    old.title != new.title ||
    old.hubName != new.hubName ||
    old.status != new.status ||
    old.live != new.live ||
    hadArt != hasArt

/** Absolute seek target for the media session's scrubber, clamped to the media length. */
fun clampSeek(
    positionMs: Long,
    durationMs: Long?,
): Double = (positionMs.coerceAtLeast(0).let { p -> if (durationMs != null) minOf(p, durationMs) else p }) / 1000.0
