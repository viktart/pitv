package tv.pitv.app

import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Apps
import androidx.compose.material.icons.filled.Bolt
import androidx.compose.material.icons.filled.Cast
import androidx.compose.material.icons.filled.DesktopWindows
import androidx.compose.material.icons.filled.Headphones
import androidx.compose.material.icons.filled.Movie
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.PowerSettingsNew
import androidx.compose.material.icons.filled.Public
import androidx.compose.material.icons.filled.RestartAlt
import androidx.compose.material.icons.filled.SmartDisplay
import androidx.compose.material.icons.filled.SportsEsports
import androidx.compose.material.icons.filled.Sync
import androidx.compose.material.icons.filled.Terminal
import androidx.compose.material.icons.filled.TvOff
import androidx.compose.material.icons.filled.VideoLibrary
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material.icons.filled.WavingHand
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector

/** The hub names icons with Material Symbols names (apps.yaml / actions.yaml); Android has them natively. */
object HubIcons {
    fun vector(name: String): ImageVector =
        when (name) {
            "smart_display" -> Icons.Filled.SmartDisplay
            "public" -> Icons.Filled.Public
            "movie" -> Icons.Filled.Movie
            "video_library" -> Icons.Filled.VideoLibrary
            "sports_esports" -> Icons.Filled.SportsEsports
            "cast" -> Icons.Filled.Cast
            "desktop_windows" -> Icons.Filled.DesktopWindows
            "sync" -> Icons.Filled.Sync
            "terminal" -> Icons.Filled.Terminal
            "restart_alt" -> Icons.Filled.RestartAlt
            "headphones" -> Icons.Filled.Headphones
            "play_arrow" -> Icons.Filled.PlayArrow
            "bolt" -> Icons.Filled.Bolt
            "power_settings_new" -> Icons.Filled.PowerSettingsNew
            "tv_off" -> Icons.Filled.TvOff
            "waving_hand" -> Icons.Filled.WavingHand
            "warning" -> Icons.Filled.Warning
            else -> Icons.Filled.Apps
        }

    /** Foreground and background colors for an app's icon badge, by the icon name the hub gives it. */
    fun badge(name: String): Pair<Color, Color> =
        when (name) {
            "smart_display", "play_arrow", "movie", "video_library" -> Color(0xFFFF8A8A) to Color(0xFF3B1F27)
            "public", "cast" -> Pt.accentText to Color(0xFF1F2E4A)
            "desktop_windows", "terminal" -> Color(0xFF6ED9C4) to Color(0xFF173631)
            else -> Pt.accentText to Pt.accentFill
        }
}
