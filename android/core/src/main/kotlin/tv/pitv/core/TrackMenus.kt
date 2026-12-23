package tv.pitv.core

/** Which menus Now Playing shows for what is playing (E13-S11). Pure, so both players (mpv and a page video) and the tests share it. */
data class TrackMenu(
    val kind: Kind,
    val entries: List<Entry>,
) {
    enum class Kind(
        val wire: String,
        val title: String,
    ) {
        Season("season", "Season"),
        Episode("episode", "Episode"),
        Subtitles("subtitles", "Subtitles"),
        Audio("audio", "Audio"),
        Quality("quality", "Quality"),
    }

    /** A null [id] is "Off" (subtitles only). */
    data class Entry(
        val id: String?,
        val label: String,
        val selected: Boolean,
    )
}

object TrackMenus {
    /** Subtitles needs one track or more and gets "Off"; the others need a choice, so two or more. Season and episode come first. */
    fun make(playback: PlaybackState?): List<TrackMenu> {
        val tracks = playback?.tracks ?: return emptyList()
        return buildList {
            tracks.season?.takeIf { it.size >= 2 }?.let { add(TrackMenu(TrackMenu.Kind.Season, it.map(::entry))) }
            tracks.episode?.takeIf { it.size >= 2 }?.let { add(TrackMenu(TrackMenu.Kind.Episode, it.map(::entry))) }
            tracks.subtitles?.takeIf { it.isNotEmpty() }?.let { list ->
                val off = TrackMenu.Entry(null, "Off", list.none { it.selected })
                add(TrackMenu(TrackMenu.Kind.Subtitles, listOf(off) + list.map(::entry)))
            }
            tracks.audio?.takeIf { it.size >= 2 }?.let { add(TrackMenu(TrackMenu.Kind.Audio, it.map(::entry))) }
            tracks.quality?.takeIf { it.size >= 2 }?.let { add(TrackMenu(TrackMenu.Kind.Quality, it.map(::entry))) }
        }
    }

    private fun entry(track: Track) = TrackMenu.Entry(track.id, track.label, track.selected)
}
