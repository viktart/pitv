package tv.pitv.app

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.relocation.BringIntoViewRequester
import androidx.compose.foundation.relocation.bringIntoViewRequester
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.DesktopWindows
import androidx.compose.material.icons.filled.Cast
import androidx.compose.material.icons.filled.PowerSettingsNew
import androidx.compose.material.icons.filled.SettingsInputHdmi
import androidx.compose.material.icons.filled.Speaker
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import tv.pitv.core.TvControl
import tv.pitv.core.QuickAction

/** Three or two tiles per row, last row padded so every tile has the same width. */
@Composable
private fun <T> TileGrid(
    items: List<T>,
    columns: Int,
    spacing: Int = 10,
    tile: @Composable (T) -> Unit,
) {
    Column(verticalArrangement = Arrangement.spacedBy(spacing.dp)) {
        items.chunked(columns).forEach { row ->
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(spacing.dp)) {
                row.forEach { Box(Modifier.weight(1f)) { tile(it) } }
                repeat(columns - row.size) { Box(Modifier.weight(1f)) }
            }
        }
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
fun AppTiles(
    vm: AppModel,
    columns: Int = 3,
    onLaunch: () -> Unit = {},
) {
    val apps by vm.apps.collectAsState()
    val haptics = LocalHaptics.current
    val enabled = LocalControlsEnabled.current
    var closeFor by remember { mutableStateOf<String?>(null) }
    // Leaving the launcher must always be possible (FR-TV-05), even if apps.yaml has no Desktop entry.
    val items = apps.map { Triple(it.id, it.title, it) } + if (apps.none { it.id == "desktop" }) listOf(Triple("desktop", "Desktop", null)) else emptyList()
    TileGrid(items, columns) { (id, title, app) ->
        val (fg, bg) = HubIcons.badge(app?.icon ?: "desktop_windows")
        val running = app?.running == true
        Surface(
            shape = RoundedCornerShape(18.dp),
            color = Pt.surface,
            modifier =
                Modifier.fillMaxWidth().heightIn(min = 96.dp).testTag("app-$id").semantics { contentDescription = title + if (running) ", running" else "" }
                    .clip(RoundedCornerShape(18.dp))
                    .combinedClickable(
                        enabled = enabled,
                        onClick = {
                            haptics.tap(true)
                            if (app == null) vm.nav("desktop") else vm.launch(id)
                            onLaunch()
                        },
                        onLongClick = { if (running) closeFor = id },
                    ),
        ) {
            Column(Modifier.padding(vertical = 10.dp), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Box(Modifier.size(44.dp).clip(RoundedCornerShape(12.dp)).background(bg), contentAlignment = Alignment.Center) {
                    Icon(if (app == null) Icons.Filled.DesktopWindows else HubIcons.vector(app.icon), null, tint = fg)
                }
                Text(title, style = MaterialTheme.typography.labelLarge, fontWeight = FontWeight.SemiBold, maxLines = 1)
                if (running) Text("Running", style = MaterialTheme.typography.labelSmall, color = Pt.ok)
            }
        }
    }
    closeFor?.let { id ->
        AlertDialog(
            onDismissRequest = { closeFor = null },
            title = { Text("Close ${apps.firstOrNull { it.id == id }?.title ?: id}?") },
            confirmButton = { TextButton({ vm.closeApp(id); closeFor = null }) { Text("Close", color = Pt.dangerText) } },
            dismissButton = { TextButton({ closeFor = null }) { Text("Cancel") } },
        )
    }
}

/** TV power, input, audio output and AirPlay: the things that used to live in Settings. */
@Composable
fun TvTiles(vm: AppModel) {
    val state by vm.hubState.collectAsState()
    var sinks by remember { mutableStateOf<List<AudioSink>>(emptyList()) }
    val link by vm.link.collectAsState()
    LaunchedEffect(link) { if (link == Link.Connected) sinks = vm.loadSinks() }
    val tv = state?.tv
    val airplay = state?.mirroring?.airplay
    val tvOn = tv?.power == "on"
    val method = vm.tvMethod(tv)
    val irSet = vm.irSet(tv)
    val tvDetail =
        when {
            method == TvControl.Method.INFRARED -> "Infrared"
            tv == null -> "Unknown"
            tvOn -> "On"
            else -> "Standby"
        }
    val airplayDetail =
        when {
            airplay == null -> "Unknown"
            airplay.active -> "Mirroring" + (airplay.client?.let { " from $it" } ?: "")
            airplay.enabled -> "Receiver on"
            else -> "Off"
        }
    val outputName = sinks.firstOrNull { it.isDefault }?.name ?: state?.volume?.sink?.name ?: "HDMI"
    var outputOpen by remember { mutableStateOf(false) }
    val rows =
        (
            when (method) {
                TvControl.Method.CEC ->
                    listOf(
                        Tile("tile-tv", Icons.Filled.PowerSettingsNew, "TV", tvDetail, tvOn) { vm.tv(if (tvOn) "standby" else "wake") },
                        Tile("tile-input", Icons.Filled.SettingsInputHdmi, "Input", if (tv?.activeSource == true) "Pi TV is active" else "Switch TV to Pi", false) {
                            vm.tv("activate_input")
                        },
                    )
                // Infrared is one-way: no on/off state, one Power tile, and Input only when the code set has a key for it.
                TvControl.Method.INFRARED ->
                    listOfNotNull(
                        Tile("tile-tv", Icons.Filled.PowerSettingsNew, "TV", tvDetail, false) { vm.notice.value = vm.sendIr("power") },
                        if (vm.irHasInput(irSet)) {
                            Tile("tile-input", Icons.Filled.SettingsInputHdmi, "Input", "Infrared", false) { vm.notice.value = vm.sendIr("input") }
                        } else {
                            null
                        },
                    )
                else -> emptyList()
            } +
        listOf(
            Tile("tile-output", Icons.Filled.Speaker, "Output", outputName, false, menu = { OutputMenu(vm, sinks, outputOpen, { outputOpen = false }) { sinks = it } }) { outputOpen = true },
            Tile("tile-airplay", Icons.Filled.Cast, "AirPlay", airplayDetail, airplay?.enabled == true) { vm.setAirPlay(!(airplay?.enabled ?: false)) },
        )
        )
    TileGrid(rows, 2) { TvTile(it) }
}

@Composable
private fun OutputMenu(
    vm: AppModel,
    sinks: List<AudioSink>,
    open: Boolean,
    onDismiss: () -> Unit,
    onSinks: (List<AudioSink>) -> Unit,
) {
    val scope = rememberCoroutineScope()
    DropdownMenu(open, onDismiss) {
        if (sinks.isEmpty()) DropdownMenuItem(text = { Text("No outputs found") }, onClick = onDismiss, enabled = false)
        sinks.forEach { s ->
            DropdownMenuItem(
                text = { Text(s.name + if (s.isDefault) "  ✓" else "") },
                onClick = {
                    onDismiss()
                    scope.launch {
                        vm.setSink(s.id)
                        onSinks(vm.loadSinks())
                    }
                },
            )
        }
    }
}

private class Tile(
    val tag: String,
    val icon: ImageVector,
    val title: String,
    val detail: String,
    val active: Boolean,
    val menu: (@Composable () -> Unit)? = null,
    val onClick: () -> Unit,
)

@Composable
private fun TvTile(t: Tile) {
    val haptics = LocalHaptics.current
    val enabled = LocalControlsEnabled.current
    Box {
        TvTileSurface(t, enabled) {
            haptics.tap(true)
            t.onClick()
        }
        t.menu?.invoke()
    }
}

@Composable
private fun TvTileSurface(
    t: Tile,
    enabled: Boolean,
    onClick: () -> Unit,
) {
    Surface(
        onClick = onClick,
        enabled = enabled,
        shape = RoundedCornerShape(20.dp),
        color = if (t.active) Pt.accent else Pt.surface,
        contentColor = if (t.active) Pt.onAccent else Color.White,
        modifier = Modifier.fillMaxWidth().heightIn(min = 62.dp).testTag(t.tag).semantics {
            contentDescription = t.title
            stateDescription = t.detail
        },
    ) {
        Row(Modifier.padding(horizontal = 14.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Icon(t.icon, null)
            Column(Modifier.weight(1f)) {
                Text(t.title, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold)
                Text(t.detail, style = MaterialTheme.typography.bodySmall, maxLines = 1, color = if (t.active) Pt.onAccent.copy(alpha = 0.75f) else Pt.textSecondary)
            }
        }
    }
}

/** Quick actions from `actions.yaml`. Risky ones say so and ask before running. */
@Composable
fun ActionTiles(vm: AppModel) {
    val actions by vm.actions.collectAsState()
    val running by vm.runningActions.collectAsState()
    val output by vm.actionOutput.collectAsState()
    val haptics = LocalHaptics.current
    val enabled = LocalControlsEnabled.current
    var confirming by remember { mutableStateOf<QuickAction?>(null) }
    val visible = actions.filter { it.id !in hiddenActionIds }
    if (visible.isEmpty()) {
        Text("No actions yet", style = MaterialTheme.typography.bodyMedium, color = Pt.textSecondary, modifier = Modifier.padding(vertical = 16.dp))
    } else {
        TileGrid(visible, 2) { a ->
            val shape = RoundedCornerShape(16.dp)
            Surface(
                onClick = {
                    haptics.tap(true)
                    if (a.confirm) confirming = a else vm.runAction(a)
                },
                enabled = enabled && a.id !in running,
                shape = shape,
                color = Pt.surface,
                modifier = Modifier.fillMaxWidth().heightIn(min = 52.dp).then(if (a.confirm) Modifier.border(1.dp, Pt.warn.copy(alpha = 0.35f), shape) else Modifier).testTag("action-${a.id}"),
            ) {
                Row(Modifier.padding(horizontal = 14.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Icon(if (a.confirm) Icons.Filled.Warning else HubIcons.vector(a.icon), null, Modifier.size(20.dp), tint = if (a.confirm) Pt.warn else Pt.accentText)
                    Column(Modifier.weight(1f)) {
                        Text(a.title, style = MaterialTheme.typography.titleSmall, maxLines = 1)
                        if (a.confirm) Text("Asks first", style = MaterialTheme.typography.labelSmall, color = Pt.warn)
                    }
                    if (a.id in running) CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
                }
            }
        }
    }
    confirming?.let { a ->
        AlertDialog(
            onDismissRequest = { confirming = null },
            title = { Text(a.title) },
            text = { Text("Run this on the TV?") },
            confirmButton = { TextButton({ vm.runAction(a); confirming = null }) { Text("Run", color = Pt.dangerText) } },
            dismissButton = { TextButton({ confirming = null }) { Text("Cancel") } },
        )
    }
    output?.let { f ->
        AlertDialog(
            onDismissRequest = { vm.actionOutput.value = null },
            title = { Text("Exit code ${f.exitCode}") },
            text = { Text(f.outputTail.orEmpty(), style = MaterialTheme.typography.bodySmall, fontFamily = androidx.compose.ui.text.font.FontFamily.Monospace, modifier = Modifier.verticalScroll(rememberScrollState())) },
            confirmButton = { TextButton({ vm.actionOutput.value = null }) { Text("Done") } },
        )
    }
}

/** Actions the hub ships that the TV tiles and the power section already cover. */
val hiddenActionIds = setOf("sys.restart-hub", "sys.reboot", "sys.shutdown", "sys.airplay-toggle")

/** Restart hub, reboot, shut down: hold to confirm. */
@Composable
fun PowerSection(vm: AppModel) {
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            HoldToConfirmButton("Restart hub", Modifier.weight(1f)) { vm.system("restart_hub") }
            HoldToConfirmButton("Reboot Pi", Modifier.weight(1f)) { vm.system("reboot") }
            HoldToConfirmButton("Shut down", Modifier.weight(1f)) { vm.system("shutdown") }
        }
        Text("Press and hold to confirm.", style = MaterialTheme.typography.bodySmall, color = Pt.textTertiary)
    }
}

enum class ControlSection(val title: String) { Apps("Apps"), Tv("TV and audio"), Actions("Quick actions"), Power("Power") }

/** Apps, TV and audio, quick actions, power: the "everything else" of the remote. */
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun ControlSections(
    vm: AppModel,
    showPower: Boolean = true,
    initial: ControlSection? = null,
    onLaunch: () -> Unit = {},
) {
    val bring = remember { BringIntoViewRequester() }
    LaunchedEffect(initial) {
        if (initial != null) {
            delay(150)
            bring.bringIntoView()
        }
    }
    Column(verticalArrangement = Arrangement.spacedBy(22.dp)) {
        ControlSection.entries.filter { showPower || it != ControlSection.Power }.forEach { s ->
            Column(
                Modifier.then(if (s == initial) Modifier.bringIntoViewRequester(bring) else Modifier),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                SectionLabel(s.title)
                when (s) {
                    ControlSection.Apps -> AppTiles(vm, onLaunch = onLaunch)
                    ControlSection.Tv -> TvTiles(vm)
                    ControlSection.Actions -> ActionTiles(vm)
                    ControlSection.Power -> PowerSection(vm)
                }
            }
        }
    }
}

/** Concept A's sheet: opens at the section whose dock button you pressed. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ControlSheet(
    vm: AppModel,
    initial: ControlSection,
    onDismiss: () -> Unit,
) {
    val hub by vm.hub.collectAsState()
    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true), containerColor = Pt.background) {
        Column(Modifier.verticalScroll(rememberScrollState()).padding(horizontal = 20.dp).padding(bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
            Text(hub?.name ?: "Pi TV", style = MaterialTheme.typography.titleLarge, textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth())
            ControlSections(vm, initial = initial, onLaunch = onDismiss)
        }
    }
}
