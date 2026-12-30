package tv.pitv.app

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ClosedCaption
import androidx.compose.material.icons.filled.ExpandLess
import androidx.compose.material.icons.filled.Forward10
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Replay10
import androidx.compose.material.icons.filled.SkipNext
import androidx.compose.material.icons.filled.SkipPrevious
import androidx.compose.material.icons.filled.Speed
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Slider
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import tv.pitv.core.AppPlayerInfo
import tv.pitv.core.HubState
import tv.pitv.core.PlaybackState

// The video of the YouTube app in front (E13-S12, ADR-024).

/** The video of the YouTube app, when that is what plays. */
val PlaybackState?.isAppVideo get() = this != null && isApp && hasMedia

/**
 * The layouts keep the strip's place while the YouTube app is in front, with or without a video, so that the D-pad does not
 * move when one starts. "youtube" is the id of the one app the hub ships that has a video to show.
 */
val HubState?.showsAppStrip get() = this != null && (playback.isAppVideo || foreground.app == "youtube")

/** One height, whatever is in the strip's place. */
private val STRIP_HEIGHT = 144.dp

/** The place of the strip. */
@Composable
fun AppStripSlot(
    vm: AppModel,
    onOpen: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val pb by vm.playback.collectAsState()
    val p = pb
    Box(modifier.fillMaxWidth().height(STRIP_HEIGHT), contentAlignment = Alignment.Center) {
        when {
            p != null && p.isAppVideo -> AppStrip(vm, p, onOpen)
            // No video in the app: a video of the TV player may wait behind it.
            p.hasMedia -> MiniPlayer(vm, onOpen)
            else ->
                Box(
                    Modifier.fillMaxSize().border(1.dp, Pt.border, RoundedCornerShape(18.dp)).testTag("app-strip-empty"),
                    contentAlignment = Alignment.Center,
                ) { Text("Controls for a video in YouTube show here.", style = MaterialTheme.typography.bodySmall, color = Pt.textTertiary) }
        }
    }
}

/** Title, seek bar and the buttons, next to the D-pad that YouTube needs for browsing. */
@Composable
private fun AppStrip(
    vm: AppModel,
    p: PlaybackState,
    onOpen: () -> Unit,
) {
    val info = p.appPlayer ?: AppPlayerInfo("")
    val title = p.item?.title ?: "Video"
    val shape = RoundedCornerShape(18.dp)
    Column(
        Modifier.fillMaxSize().clip(shape).background(Pt.surfaceHigh).border(1.dp, Pt.accent.copy(alpha = 0.25f), shape)
            .padding(horizontal = 10.dp, vertical = 6.dp).testTag("app-strip"),
        verticalArrangement = Arrangement.SpaceBetween,
    ) {
        Row(
            Modifier.fillMaxWidth().height(32.dp).clickable(onClickLabel = "Open player", onClick = onOpen).testTag("app-strip-title")
                .semantics(mergeDescendants = true) { contentDescription = "Now playing: $title" },
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            Text(title, style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f, fill = false))
            Icon(Icons.Filled.ExpandLess, null, Modifier.size(18.dp), tint = Pt.textTertiary)
        }
        AppSeekBar(vm, p, compact = true)
        Row(Modifier.fillMaxWidth().height(48.dp), verticalAlignment = Alignment.CenterVertically) {
            if (info.offers("seek")) StripButton(Icons.Filled.Replay10, "Back 10 seconds", "app-seek-back") { vm.playback("seek", -10.0) }
            StripButton(if (p.isPlaying) Icons.Filled.Pause else Icons.Filled.PlayArrow, if (p.isPlaying) "Pause" else "Play", "app-play") {
                vm.playback("toggle")
            }
            if (info.offers("seek")) StripButton(Icons.Filled.Forward10, "Forward 10 seconds", "app-seek-forward") { vm.playback("seek", 10.0) }
            if (info.offers("next")) StripButton(Icons.Filled.SkipNext, "Next video", "app-next") { vm.appControl("next") }
            if (info.offers("subtitles")) StripButton(Icons.Filled.ClosedCaption, "Subtitles on or off", "app-subtitles") { vm.appControl("subtitles") }
            if (info.offers("speed_step")) {
                StripButton(Icons.Filled.Speed, "Slower", "app-slower", sign = "−") { vm.appControl("speed_step", "down") }
                StripButton(Icons.Filled.Speed, "Faster", "app-faster", sign = "+") { vm.appControl("speed_step", "up") }
            }
        }
    }
}

@Composable
private fun RowScope.StripButton(
    icon: ImageVector,
    label: String,
    tag: String,
    sign: String? = null,
    onClick: () -> Unit,
) {
    val haptics = LocalHaptics.current
    val enabled = LocalControlsEnabled.current
    Surface(
        onClick = {
            haptics.tap()
            onClick()
        },
        enabled = enabled,
        shape = CircleShape,
        color = Color.Transparent,
        contentColor = Color.White,
        modifier = Modifier.weight(1f).height(48.dp).testTag(tag).semantics { contentDescription = label },
    ) {
        Row(horizontalArrangement = Arrangement.Center, verticalAlignment = Alignment.CenterVertically) {
            Icon(icon, null, Modifier.size(if (sign == null) 24.dp else 20.dp))
            if (sign != null) Text(sign, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
        }
    }
}

/**
 * The position, and a slider when the video can be seeked. [compact] puts the times beside it, for the strip. A live stream
 * says so; a video whose position the hub cannot tell shows nothing.
 */
@Composable
private fun AppSeekBar(
    vm: AppModel,
    p: PlaybackState,
    compact: Boolean = false,
) {
    val duration = p.duration
    if (p.live) {
        Box(Modifier.height(32.dp), contentAlignment = Alignment.Center) {
            Text("LIVE", style = MaterialTheme.typography.labelMedium, color = Pt.danger, fontWeight = FontWeight.Bold)
        }
        return
    }
    if (duration == null || duration <= 0) {
        Box(Modifier.height(32.dp))
        return
    }
    val now by rememberNow(250)
    var scrub by remember { mutableStateOf<Float?>(null) }
    val shown = scrub?.toDouble() ?: estimatePosition(p.position, vm.playbackStampMs, now, p.speed, p.isPlaying, duration)
    val enabled = LocalControlsEnabled.current
    val bar: @Composable (Modifier) -> Unit = { modifier ->
        if (p.appPlayer?.offers("seek") == true) {
            Slider(
                value = shown.toFloat().coerceIn(0f, duration.toFloat()),
                onValueChange = { scrub = it },
                onValueChangeFinished = {
                    scrub?.let { vm.seekTo(it.toDouble()) }
                    scrub = null
                },
                valueRange = 0f..duration.toFloat(),
                enabled = enabled,
                modifier = modifier.height(32.dp).testTag("app-seek-bar").semantics { contentDescription = "Position" },
            )
        } else {
            LinearProgressIndicator(progress = { (shown / duration).toFloat().coerceIn(0f, 1f) }, modifier = modifier, color = Pt.accent, trackColor = Pt.border)
        }
    }
    val time: @Composable (String) -> Unit = { Text(it, style = MaterialTheme.typography.bodySmall, color = Pt.textSecondary) }
    if (compact) {
        Row(Modifier.fillMaxWidth().height(32.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            time(formatTime(shown))
            bar(Modifier.weight(1f))
            time("−" + formatTime(duration - shown))
        }
    } else {
        Column {
            bar(Modifier.fillMaxWidth())
            Row(Modifier.fillMaxWidth().padding(horizontal = 4.dp), horizontalArrangement = Arrangement.SpaceBetween) {
                time(formatTime(shown))
                time("−" + formatTime(duration - shown))
            }
        }
    }
}

/** The full player for the app's video: no queue, speed value, track menus or full screen switch. */
@Composable
fun AppPlayerPanel(
    vm: AppModel,
    p: PlaybackState,
    modifier: Modifier = Modifier,
) {
    val apps by vm.apps.collectAsState()
    val info = p.appPlayer ?: AppPlayerInfo("")
    val appTitle = apps.firstOrNull { it.id == info.app }?.title ?: if (info.app == "youtube") "YouTube" else info.app
    Column(modifier, verticalArrangement = Arrangement.spacedBy(14.dp)) {
        Artwork(
            p.item?.thumbnail,
            Modifier.fillMaxWidth().aspectRatio(16f / 9f).clip(RoundedCornerShape(20.dp)).border(1.dp, Pt.border, RoundedCornerShape(20.dp)),
            vm::picture,
        )
        Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
            Text(p.item?.title ?: "Video", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold, maxLines = 2)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                info.artist?.let { Text(it, style = MaterialTheme.typography.bodyMedium, color = Pt.textSecondary, maxLines = 1) }
                Text(
                    "In $appTitle",
                    style = MaterialTheme.typography.labelSmall,
                    color = Pt.accentText,
                    modifier = Modifier.clip(CircleShape).background(Pt.accentFill).padding(horizontal = 8.dp, vertical = 2.dp).testTag("in-app"),
                )
            }
        }
        AppSeekBar(vm, p)
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceEvenly, verticalAlignment = Alignment.CenterVertically) {
            if (info.offers("seek")) {
                RoundIconButton(Icons.Filled.Replay10, "Back 10 seconds", size = 60.dp, showLabel = false, tag = "seek-back") { vm.playback("seek", -10.0) }
            }
            PlayPauseButton(vm, size = 84.dp, showLabel = false)
            if (info.offers("seek")) {
                RoundIconButton(Icons.Filled.Forward10, "Forward 10 seconds", size = 60.dp, showLabel = false, tag = "seek-forward") { vm.playback("seek", 10.0) }
            }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceEvenly, verticalAlignment = Alignment.Top) {
            if (info.offers("previous")) SmallControl(Icons.Filled.SkipPrevious, "Previous", "Previous video", "previous") { vm.appControl("previous") }
            if (info.offers("next")) SmallControl(Icons.Filled.SkipNext, "Next", "Next video", "next") { vm.appControl("next") }
            if (info.offers("subtitles")) SmallControl(Icons.Filled.ClosedCaption, "Subtitles", "Subtitles on or off", "subtitles") { vm.appControl("subtitles") }
            if (info.offers("speed_step")) {
                SmallControl(Icons.Filled.Speed, "Slower", "Slower", "slower") { vm.appControl("speed_step", "down") }
                SmallControl(Icons.Filled.Speed, "Faster", "Faster", "faster") { vm.appControl("speed_step", "up") }
            }
        }
    }
}

@Composable
private fun SmallControl(
    icon: ImageVector,
    title: String,
    label: String,
    id: String,
    onClick: () -> Unit,
) {
    val enabled = LocalControlsEnabled.current
    Column(Modifier.width(60.dp).alpha(if (enabled) 1f else 0.4f), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(4.dp)) {
        RoundIconButton(icon, label, size = 52.dp, showLabel = false, tag = "app-player-$id", onClick = onClick)
        Text(title, style = MaterialTheme.typography.labelSmall, color = Pt.textSecondary, maxLines = 1)
    }
}
