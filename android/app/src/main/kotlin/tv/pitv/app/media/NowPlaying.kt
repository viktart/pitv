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

/** Percent per press of the phone's volume keys (and the lock screen's Volume − / + buttons) while the card is showing. */
const val VOLUME_STEP_PERCENT = 5

/**
 * What a volume key or button means for the Pi (E10-S13): `volume step ±5`. The system's own direction values are
 * `AudioManager.ADJUST_RAISE` (1), `ADJUST_LOWER` (-1) and `ADJUST_SAME` (0), which does nothing.
 */
fun volumeStepFor(direction: Int): Int? =
    when {
        direction > 0 -> VOLUME_STEP_PERCENT
        direction < 0 -> -VOLUME_STEP_PERCENT
        else -> null
    }

/** An absolute volume the system asks for (the slider on the volume panel), clamped to what the hub accepts. */
fun clampVolume(percent: Int): Int = percent.coerceIn(0, 100)

/** The notification's buttons, in the order they are shown (FR-APP-12: ±10 s, play/pause and the Pi's volume). */
enum class CardButton(val title: String) {
    VolumeDown("Volume down"),
    Back("Back $SEEK_STEP_SECONDS seconds"),
    PlayPause("Play"),
    Forward("Forward $SEEK_STEP_SECONDS seconds"),
    VolumeUp("Volume up"),
    ;

    companion object {
        /** What stays when the card is folded: Android shows three, and volume is what there is no other button for. */
        val compact = intArrayOf(VolumeDown.ordinal, PlayPause.ordinal, VolumeUp.ordinal)

        /**
         * The order of the media session's own buttons, which Android 13+ lays out itself. With no skip action declared the
         * first two take the places either side of play/pause and the others follow; the system shows no rewind or
         * fast-forward action, so ±10 s are custom actions too.
         */
        val session = listOf(VolumeDown, VolumeUp, Back, Forward)
    }
}
