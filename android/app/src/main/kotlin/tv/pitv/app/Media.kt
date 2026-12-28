package tv.pitv.app

import android.content.ClipboardManager
import android.content.Context
import android.graphics.BitmapFactory
import android.util.LruCache
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Apps
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material.icons.filled.Forward10
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Public
import androidx.compose.material.icons.filled.QueueMusic
import androidx.compose.material.icons.filled.Remove
import androidx.compose.material.icons.filled.Replay10
import androidx.compose.material.icons.filled.SkipNext
import androidx.compose.material.icons.filled.VolumeOff
import androidx.compose.material.icons.filled.VolumeUp
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Slider
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.State
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import tv.pitv.app.layout.TvContext
import tv.pitv.core.PlayMode
import tv.pitv.core.PlaybackState
import tv.pitv.core.ShareUrl
import tv.pitv.core.isHubPicture
import tv.pitv.core.defaultOkHttp
import java.util.concurrent.TimeUnit

/**
 * Tiny thumbnail loader (the app has no image library): a web address is fetched as it is; a path on the hub (the YouTube
 * app's picture) through [hubPicture], which sends this phone's token.
 */
object ImageCache {
    private val cache = LruCache<String, ImageBitmap>(24)
    private val client: OkHttpClient = defaultOkHttp().newBuilder().readTimeout(8, TimeUnit.SECONDS).build()

    suspend fun load(
        url: String,
        hubPicture: (suspend (String) -> ByteArray?)? = null,
    ): ImageBitmap? {
        cache.get(url)?.let { return it }
        return withContext(Dispatchers.IO) {
            runCatching {
                val bytes =
                    if (isHubPicture(url)) {
                        hubPicture?.invoke(url)
                    } else {
                        client.newCall(Request.Builder().url(url).build()).execute().use { it.body?.bytes() }
                    }
                bytes?.let { BitmapFactory.decodeByteArray(it, 0, it.size) }?.asImageBitmap()
            }.getOrNull()
        }?.also { cache.put(url, it) }
    }
}

@Composable
fun Artwork(
    url: String?,
    modifier: Modifier = Modifier,
    hubPicture: (suspend (String) -> ByteArray?)? = null,
) {
    val bitmap by produceState<ImageBitmap?>(null, url) { value = url?.let { ImageCache.load(it, hubPicture) } }
    Box(modifier.background(Pt.accentFill).clearAndSetSemantics { }, contentAlignment = Alignment.Center) {
        bitmap?.let { Image(it, null, Modifier.fillMaxSize(), contentScale = ContentScale.Crop) }
            ?: Icon(Icons.Filled.PlayArrow, null, tint = Pt.accentText)
    }
}

/** Ticks `System.currentTimeMillis()` so a position can advance between the hub's 1 Hz events. */
@Composable
fun rememberNow(periodMs: Long = 250): State<Long> =
    produceState(System.currentTimeMillis()) {
        while (true) {
            value = System.currentTimeMillis()
            delay(periodMs)
        }
    }

fun TvContext.icon(): ImageVector =
    when (this) {
        TvContext.Launcher, TvContext.App -> Icons.Filled.Apps
        TvContext.Player -> Icons.Filled.PlayArrow
        TvContext.Browse -> Icons.Filled.Public
    }

/** What the TV is doing, one line: the player when media is loaded, an error, or just the foreground app. */
@Composable
fun OnTvSlot(
    vm: AppModel,
    onOpenPlayer: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val pb by vm.playback.collectAsState()
    val state by vm.hubState.collectAsState()
    val apps by vm.apps.collectAsState()
    val context = LocalContext.current
    val shape = RoundedCornerShape(18.dp)
    Box(modifier.fillMaxWidth().height(60.dp)) {
        when {
            pb.hasMedia -> MiniPlayer(vm, onOpenPlayer)
            pb?.status == "error" ->
                Row(
                    Modifier.fillMaxSize().clip(shape).background(Pt.warnFill).padding(horizontal = 14.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    Icon(Icons.Filled.Warning, null, tint = Pt.warn)
                    Column {
                        Text("Playback failed", style = MaterialTheme.typography.titleSmall)
                        Text(pb?.error?.message ?: "The player stopped.", style = MaterialTheme.typography.bodySmall, color = Pt.textSecondary, maxLines = 2)
                    }
                }
            else ->
                Row(
                    Modifier.fillMaxSize().clip(shape).background(Pt.surface).border(1.dp, Pt.border, shape).padding(start = 10.dp, end = 4.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    Box(Modifier.size(40.dp).clip(RoundedCornerShape(12.dp)).background(Pt.surfaceHigh), contentAlignment = Alignment.Center) {
                        Icon(TvContext.resolve(state?.foreground, apps).icon(), null, tint = Pt.textSecondary)
                    }
                    Column(Modifier.weight(1f)) {
                        Text("On the TV", style = MaterialTheme.typography.labelSmall, color = Pt.textTertiary)
                        Text(TvContext.title(state?.foreground, apps), style = MaterialTheme.typography.titleMedium, maxLines = 1)
                    }
                    TextButton({ pasteLink(context, vm) }, Modifier.testTag("paste-link")) { Text("Paste link", color = Pt.accentText) }
                }
        }
    }
}

/** Plays the first link on the clipboard, or says there isn't one. */
fun pasteLink(
    context: Context,
    vm: AppModel,
) {
    val clip = context.getSystemService(ClipboardManager::class.java)?.primaryClip
    val text = clip?.takeIf { it.itemCount > 0 }?.getItemAt(0)?.coerceToText(context)?.toString().orEmpty()
    val url = ShareUrl.extract(text)
    if (url == null) vm.notice.value = "No link on the clipboard" else vm.playUrl(url, PlayMode.Now)
}

@Composable
fun MiniPlayer(
    vm: AppModel,
    onOpen: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val pb by vm.playback.collectAsState()
    val p = pb ?: return
    val now by rememberNow(500)
    val shape = RoundedCornerShape(18.dp)
    val enabled = LocalControlsEnabled.current
    Box(modifier.fillMaxWidth().height(60.dp).clip(shape).background(Pt.surfaceHigh).border(1.dp, Pt.accent.copy(alpha = 0.25f), shape)) {
        Row(Modifier.fillMaxSize().padding(start = 8.dp, end = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            Row(
                Modifier.weight(1f).fillMaxHeight().clickable(onClickLabel = "Open player", onClick = onOpen).testTag("mini-player")
                    .semantics { contentDescription = "Now playing: ${p.item?.title ?: "video"}" },
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Artwork(p.item?.thumbnail, Modifier.size(64.dp, 40.dp).clip(RoundedCornerShape(9.dp)), vm::picture)
                Column(Modifier.weight(1f)) {
                    Text(p.item?.title ?: p.item?.url ?: "Loading…", style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    val line =
                        when {
                            p.status == "loading" -> "Loading…"
                            p.live -> "LIVE"
                            p.duration != null ->
                                formatTime(estimatePosition(p.position, vm.playbackStampMs, now, p.speed, p.isPlaying, p.duration)) +
                                    " / " + formatTime(p.duration!!) + if (p.queue.isEmpty()) "" else " · ${p.queue.size} up next"
                            else -> p.status.replaceFirstChar { it.uppercase() }
                        }
                    Text(line, style = MaterialTheme.typography.bodySmall, color = if (p.live) Pt.danger else Pt.textSecondary)
                }
            }
            if (p.status == "loading") {
                CircularProgressIndicator(Modifier.padding(12.dp).size(24.dp), strokeWidth = 2.dp)
            } else {
                IconButton({ vm.playback("toggle") }, enabled = enabled) {
                    Icon(if (p.isPlaying) Icons.Filled.Pause else Icons.Filled.PlayArrow, if (p.isPlaying) "Pause" else "Play")
                }
            }
            if (p.queue.isNotEmpty()) {
                IconButton({ vm.next() }, enabled = enabled) { Icon(Icons.Filled.SkipNext, "Next in queue") }
            }
        }
        val duration = p.duration
        if (duration != null && duration > 0 && !p.live) {
            val shown = estimatePosition(p.position, vm.playbackStampMs, now, p.speed, p.isPlaying, duration)
            LinearProgressIndicator(
                progress = { (shown / duration).toFloat().coerceIn(0f, 1f) },
                modifier = Modifier.align(Alignment.BottomCenter).fillMaxWidth().height(3.dp),
                color = Pt.accent,
                trackColor = Pt.border,
                drawStopIndicator = {},
            )
        }
    }
}

/** The full player: artwork, title, scrubber, transport, speed, up next. Adaptive's Player layout and the sheet in A and C. */
@Composable
fun PlayerPanel(
    vm: AppModel,
    modifier: Modifier = Modifier,
) {
    val pb by vm.playback.collectAsState()
    val p = pb ?: return
    if (!pb.hasMedia) return
    if (p.isApp) {
        AppPlayerPanel(vm, p, modifier)
        return
    }
    var queueOpen by remember { mutableStateOf(false) }
    Column(modifier, verticalArrangement = Arrangement.spacedBy(14.dp)) {
        Artwork(p.item?.thumbnail, Modifier.fillMaxWidth().aspectRatio(16f / 9f).clip(RoundedCornerShape(20.dp)).border(1.dp, Pt.border, RoundedCornerShape(20.dp)))
        Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
            Text(p.item?.title ?: p.item?.url ?: "Loading…", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold, maxLines = 2)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                (p.page?.topHost ?: p.item?.url?.substringAfter("://")?.substringBefore('/'))?.removePrefix("www.")?.takeIf { it.isNotEmpty() }
                    ?.let { Text(it, style = MaterialTheme.typography.bodyMedium, color = Pt.textSecondary) }
                if (p.isPage) InBrowserBadge()
                if (p.live) Text("LIVE", style = MaterialTheme.typography.labelMedium, color = Pt.danger, fontWeight = FontWeight.Bold)
            }
        }
        Scrubber(vm, p)
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceEvenly, verticalAlignment = Alignment.CenterVertically) {
            RoundIconButton(Icons.Filled.Replay10, "Back 10 seconds", size = 60.dp, showLabel = false, tag = "seek-back") { vm.playback("seek", -10.0) }
            PlayPauseButton(vm, size = 84.dp, showLabel = false)
            RoundIconButton(Icons.Filled.Forward10, "Forward 10 seconds", size = 60.dp, showLabel = false, tag = "seek-forward") { vm.playback("seek", 10.0) }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterHorizontally)) {
            listOf(1.0, 1.25, 1.5, 2.0).forEach { s ->
                FilterChip(
                    selected = kotlin.math.abs(p.speed - s) < 0.01,
                    onClick = { vm.speed(s) },
                    label = { Text(if (s == 1.0) "1×" else "${s.toString().trimEnd('0').trimEnd('.')}×") },
                    modifier = Modifier.testTag("speed-$s"),
                )
            }
        }
        PlayerExtras(vm, p)
        // the queue is the TV player's
        if (!p.isPage) Surface(
            onClick = { queueOpen = true },
            shape = RoundedCornerShape(16.dp),
            color = Pt.surface,
            modifier = Modifier.fillMaxWidth().heightIn(min = 60.dp).testTag("up-next"),
        ) {
            Row(Modifier.padding(horizontal = 14.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Icon(Icons.Filled.QueueMusic, null, tint = Pt.textSecondary)
                Column(Modifier.weight(1f)) {
                    Text(
                        if (p.queue.isEmpty()) "Queue" else "Up next · ${p.queue.size} in queue",
                        style = MaterialTheme.typography.labelMedium,
                        color = Pt.textTertiary,
                    )
                    Text(p.queue.firstOrNull()?.let { it.title ?: it.url } ?: "Nothing queued", style = MaterialTheme.typography.titleSmall, maxLines = 1)
                }
                Icon(Icons.Filled.ChevronRight, null, tint = Pt.textTertiary)
            }
        }
    }
    if (queueOpen) QueueSheet(vm, p) { queueOpen = false }
}

/** Position slider that advances between the hub's events and seeks on release. */
@Composable
fun Scrubber(
    vm: AppModel,
    p: PlaybackState,
) {
    val duration = p.duration ?: return
    if (p.live || duration <= 0) return
    val now by rememberNow(250)
    var scrub by remember { mutableStateOf<Float?>(null) }
    val shown = estimatePosition(p.position, vm.playbackStampMs, now, p.speed, p.isPlaying, duration)
    val followed = vm.scrubTarget.collectAsState().value
    Column {
        Slider(
            value = scrub ?: followed?.toFloat() ?: shown.toFloat(),
            onValueChange = { scrub = it },
            onValueChangeFinished = {
                scrub?.let { vm.seekTo(it.toDouble()) }
                scrub = null
            },
            valueRange = 0f..duration.toFloat(),
            modifier = Modifier.testTag("scrubber"),
        )
        val at = scrub?.toDouble() ?: followed ?: shown
        Row(Modifier.fillMaxWidth().padding(horizontal = 4.dp), horizontalArrangement = Arrangement.SpaceBetween) {
            Text(formatTime(at), style = MaterialTheme.typography.bodySmall, color = Pt.textSecondary)
            Text("−" + formatTime(duration - at), style = MaterialTheme.typography.bodySmall, color = Pt.textSecondary)
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun QueueSheet(
    vm: AppModel,
    p: PlaybackState,
    onDismiss: () -> Unit,
) {
    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true), containerColor = Pt.background) {
        Column(Modifier.padding(horizontal = 20.dp).padding(bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("Up next", style = MaterialTheme.typography.titleLarge)
            if (p.queue.isEmpty()) Text("Nothing queued", color = Pt.textSecondary)
            p.queue.forEach { item ->
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Text(item.title ?: item.url, Modifier.weight(1f), maxLines = 2)
                    TextButton({ vm.queueRemove(item.id) }) { Text("Remove") }
                }
            }
            if (p.queue.isNotEmpty()) {
                TextButton({
                    vm.queueClear()
                    onDismiss()
                }) { Text("Clear queue", color = Pt.dangerText) }
            }
        }
    }
}

/** The player in a sheet, for layouts where the mini player is the entry point. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun PlayerSheet(
    vm: AppModel,
    onDismiss: () -> Unit,
) {
    val pb by vm.playback.collectAsState()
    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true), containerColor = Pt.background) {
        Column(
            Modifier.weight(1f, fill = false).verticalScroll(rememberScrollState()).padding(horizontal = 20.dp).padding(bottom = 12.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text("Now playing", style = MaterialTheme.typography.titleLarge, modifier = Modifier.weight(1f))
                if (pb.hasMedia) {
                    TextButton({
                        vm.playback("stop")
                        onDismiss()
                    }) { Text("Stop", color = Pt.dangerText) }
                }
            }
            if (pb.hasMedia) PlayerPanel(vm) else Text("Nothing playing. Send a link from any app with Share → Pi TV.", color = Pt.textSecondary)
        }
        // Always in reach, however far the player is scrolled.
        if (pb.hasMedia) VolumeBar(vm, Modifier.padding(horizontal = 20.dp).padding(bottom = 16.dp))
    }
}

// ---- volume

/** Mute, −, slider, +, value: one pill as wide as the screen. */
@Composable
fun VolumeBar(
    vm: AppModel,
    modifier: Modifier = Modifier,
) {
    val state by vm.hubState.collectAsState()
    val enabled = LocalControlsEnabled.current
    val haptics = LocalHaptics.current
    var dragging by remember { mutableStateOf<Float?>(null) }
    var lastSent by remember { mutableStateOf(-1) }
    val muted = state?.volume?.muted == true
    val level = dragging ?: (state?.volume?.level ?: 0).toFloat()
    Row(
        modifier.fillMaxWidth().height(52.dp).clip(CircleShape).background(Pt.surface).padding(horizontal = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        IconButton({ haptics.tap(); vm.volume("toggle_mute") }, Modifier.testTag("volume-mute"), enabled = enabled) {
            Icon(if (muted) Icons.Filled.VolumeOff else Icons.Filled.VolumeUp, "Mute", tint = if (muted) Pt.warn else Pt.textSecondary)
        }
        IconButton({ haptics.tap(); vm.volume("step", -5) }, Modifier.testTag("volume-down"), enabled = enabled) { Icon(Icons.Filled.Remove, "Volume down") }
        Slider(
            value = level,
            onValueChange = {
                dragging = it
                val r = it.toInt()
                if (kotlin.math.abs(r - lastSent) >= 2) {
                    lastSent = r
                    vm.setVolume(r)
                }
            },
            onValueChangeFinished = {
                dragging?.let { vm.setVolume(it.toInt()) }
                dragging = null
                lastSent = -1
            },
            valueRange = 0f..100f,
            enabled = enabled,
            modifier = Modifier.weight(1f).testTag("volume-slider"),
        )
        IconButton({ haptics.tap(); vm.volume("step", 5) }, Modifier.testTag("volume-up"), enabled = enabled) { Icon(Icons.Filled.Add, "Volume up") }
        Text(
            "${level.toInt()}",
            style = MaterialTheme.typography.titleSmall,
            color = Pt.textSecondary,
            modifier = Modifier.width(36.dp).padding(end = 8.dp).clearAndSetSemantics { },
        )
    }
}

/** Compact − 45 + for the Adaptive bottom bar. Tapping the number mutes. */
@Composable
fun VolumePill(
    vm: AppModel,
    modifier: Modifier = Modifier,
) {
    val state by vm.hubState.collectAsState()
    val enabled = LocalControlsEnabled.current
    val haptics = LocalHaptics.current
    val muted = state?.volume?.muted == true
    Row(modifier.height(48.dp).clip(CircleShape).background(Pt.surfaceHigh), verticalAlignment = Alignment.CenterVertically) {
        IconButton({ haptics.tap(); vm.volume("step", -5) }, Modifier.testTag("volume-down"), enabled = enabled) { Icon(Icons.Filled.Remove, "Volume down") }
        TextButton(
            { haptics.tap(); vm.volume("toggle_mute") },
            Modifier.testTag("volume-mute").semantics { contentDescription = if (muted) "Unmute" else "Mute" },
            enabled = enabled,
        ) {
            Icon(if (muted) Icons.Filled.VolumeOff else Icons.Filled.VolumeUp, null, Modifier.size(18.dp), tint = if (muted) Pt.warn else Pt.textSecondary)
            Spacer(Modifier.width(4.dp))
            Text("${state?.volume?.level ?: 0}", color = if (muted) Pt.warn else Pt.textSecondary)
        }
        IconButton({ haptics.tap(); vm.volume("step", 5) }, Modifier.testTag("volume-up"), enabled = enabled) { Icon(Icons.Filled.Add, "Volume up") }
    }
}

/** Tall + / − under the right thumb, like the rocker on a physical remote. */
@Composable
fun VolumeRocker(
    vm: AppModel,
    modifier: Modifier = Modifier,
) {
    val state by vm.hubState.collectAsState()
    val enabled = LocalControlsEnabled.current
    val haptics = LocalHaptics.current
    val muted = state?.volume?.muted == true
    Column(modifier.width(66.dp).clip(CircleShape).background(Pt.surface), horizontalAlignment = Alignment.CenterHorizontally) {
        IconButton({ haptics.tap(); vm.volume("step", 5) }, Modifier.size(66.dp, 56.dp).testTag("volume-up"), enabled = enabled) { Icon(Icons.Filled.Add, "Volume up") }
        TextButton(
            { haptics.tap(); vm.volume("toggle_mute") },
            Modifier.height(36.dp).testTag("volume-mute").semantics { contentDescription = if (muted) "Unmute" else "Mute" },
            enabled = enabled,
        ) {
            Text("${state?.volume?.level ?: 0}", style = MaterialTheme.typography.titleSmall, color = if (muted) Pt.warn else Pt.textSecondary)
        }
        IconButton({ haptics.tap(); vm.volume("step", -5) }, Modifier.size(66.dp, 56.dp).testTag("volume-down"), enabled = enabled) { Icon(Icons.Filled.Remove, "Volume down") }
    }
}
