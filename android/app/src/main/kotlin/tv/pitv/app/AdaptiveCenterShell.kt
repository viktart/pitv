package tv.pitv.app

import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Undo
import androidx.compose.material.icons.filled.Dashboard
import androidx.compose.material.icons.filled.DesktopWindows
import androidx.compose.material.icons.filled.Gamepad
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Keyboard
import androidx.compose.material.icons.filled.Mouse
import androidx.compose.material.icons.filled.PlayCircle
import androidx.compose.material.icons.filled.PowerSettingsNew
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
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
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import tv.pitv.app.layout.DPadCaptions
import tv.pitv.app.layout.MainSurface
import tv.pitv.app.layout.QuickActionList
import tv.pitv.app.layout.TvContext
import tv.pitv.core.TvControl

private val MainSurface.icon: ImageVector
    get() =
        when (this) {
            MainSurface.Player -> Icons.Filled.PlayCircle
            MainSurface.Dpad -> Icons.Filled.Gamepad
            MainSurface.Trackpad -> Icons.Filled.Mouse
        }

private val side = Modifier.padding(horizontal = 16.dp)

/**
 * Concept D: Adaptive's middle, which follows the TV, over Control center's reach. Everything below the middle stays in
 * the same place whatever the TV shows: app and action shortcuts, TV power, keyboard, D-pad or trackpad, the full control
 * center, and Back, Home, play/pause and volume.
 */
@Composable
fun AdaptiveCenterShell(vm: AppModel) {
    val state by vm.hubState.collectAsState()
    val apps by vm.apps.collectAsState()
    val pb by vm.playback.collectAsState()
    var override by remember { mutableStateOf<TvContext?>(null) }
    var alternate by remember { mutableStateOf(false) }
    var keyboard by remember { mutableStateOf(false) }
    var center by remember { mutableStateOf(false) }
    var player by remember { mutableStateOf(false) }
    val context = override ?: TvContext.resolve(state?.foreground, apps)
    val surfaces = MainSurface.pair(context, pb.hasMedia)
    val surface = if (alternate) surfaces.other else surfaces.main
    LaunchedEffect(context, surfaces) { alternate = false }
    Column(Modifier.fillMaxSize().padding(bottom = 12.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Column(side, verticalArrangement = Arrangement.spacedBy(12.dp)) {
            ContextHeader(vm, context, override) { override = it }
            ConnectionBanner(vm)
        }
        ConnectionGate(vm, Modifier.weight(1f)) {
            // What is playing takes the paste row's place, so the D-pad does not move when a video starts.
            if (state.showsAppStrip && surface != MainSurface.Player) {
                AppStripSlot(vm, { player = true }, side)
            } else if (pb.hasMedia) {
                if (surface != MainSurface.Player) MiniPlayer(vm, { player = true }, side) // the full player shows the same
            } else if (context == TvContext.Launcher) {
                PasteLinkRow(vm, side.height(60.dp))
            }
            val middle = side.weight(1f).fillMaxWidth()
            when (surface) {
                MainSurface.Player -> Column(middle.verticalScroll(rememberScrollState())) { PlayerPanel(vm) }
                MainSurface.Dpad ->
                    DpadArea(vm, middle, captions = if (state?.foreground?.app == "mpv") DPadCaptions.video else null, swipeCapable = true)
                MainSurface.Trackpad -> {
                    KeepScreenOn()
                    TrackpadSurface(vm, middle)
                    Box(side) { PointerButtons(vm) }
                }
            }
            ShortcutStrip(vm)
            QuickRow(
                vm,
                if (alternate) surfaces.main else surfaces.other,
                onKeyboard = { keyboard = true },
                onSurface = { alternate = !alternate },
                onControls = { center = true },
            )
            CenterBottomBar(vm)
        }
    }
    if (keyboard) KeyboardSheet(vm) { keyboard = false }
    if (player) PlayerSheet(vm) { player = false }
    // The control center shows an action's output itself.
    if (center) ControlCenterSheet(vm) { center = false } else ActionOutputDialog(vm)
}

/** One tap to any app and to the quick actions that don't ask first; the ones that do are in the control center. */
@Composable
private fun ShortcutStrip(vm: AppModel) {
    val apps by vm.apps.collectAsState()
    val actions by vm.actions.collectAsState()
    val busy by vm.runningActions.collectAsState()
    // The padding is inside the scroll: chips run to the screen's edge, so a cut-off one shows there is more.
    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        apps.forEach { app ->
            Chip(app.title, HubIcons.vector(app.icon), HubIcons.badge(app.icon).first, "chip-${app.id}", running = app.running) { vm.launch(app.id) }
        }
        // Leaving the launcher must always be possible (FR-TV-05), even if apps.yaml has no Desktop entry.
        if (apps.none { it.id == "desktop" }) {
            Chip("Desktop", Icons.Filled.DesktopWindows, HubIcons.badge("desktop_windows").first, "chip-desktop") { vm.nav("desktop") }
        }
        QuickActionList.shortcuts(actions).forEach { a ->
            Chip(a.title, HubIcons.vector(a.icon), Pt.accentText, "chip-${a.id}", busy = a.id in busy) { vm.runAction(a) }
        }
    }
}

@Composable
private fun Chip(
    title: String,
    icon: ImageVector,
    tint: Color,
    tag: String,
    running: Boolean = false,
    busy: Boolean = false,
    onClick: () -> Unit,
) {
    val haptics = LocalHaptics.current
    Surface(
        onClick = {
            haptics.tap(true)
            onClick()
        },
        enabled = LocalControlsEnabled.current && !busy,
        shape = CircleShape,
        color = Pt.surface,
        modifier = Modifier.heightIn(min = 48.dp).testTag(tag).semantics { contentDescription = title + if (running) ", running" else "" },
    ) {
        Row(Modifier.padding(horizontal = 14.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            if (busy) CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp) else Icon(icon, null, Modifier.size(20.dp), tint = tint)
            Text(title, style = MaterialTheme.typography.labelLarge, fontWeight = FontWeight.SemiBold, maxLines = 1)
            if (running) Box(Modifier.size(7.dp).background(Pt.ok, CircleShape))
        }
    }
}

@Composable
private fun QuickRow(
    vm: AppModel,
    otherSurface: MainSurface,
    onKeyboard: () -> Unit,
    onSurface: () -> Unit,
    onControls: () -> Unit,
) {
    val state by vm.hubState.collectAsState()
    val method = vm.tvMethod(state?.tv)
    val on = method == TvControl.Method.CEC && state?.tv?.power == "on" // infrared can't tell
    Row(side.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        if (method == TvControl.Method.CEC || method == TvControl.Method.INFRARED) {
            val detail = if (method == TvControl.Method.INFRARED) "Infrared" else if (on) "On" else "Standby"
            QuickTile("TV", Icons.Filled.PowerSettingsNew, "quick-tv", Modifier.weight(1f).semantics { stateDescription = detail }, active = on) { vm.toggleTv() }
        }
        QuickTile("Keyboard", Icons.Filled.Keyboard, "quick-keyboard", Modifier.weight(1f), onClick = onKeyboard)
        QuickTile(otherSurface.title, otherSurface.icon, "quick-surface", Modifier.weight(1f), label = "Show ${otherSurface.title}", onClick = onSurface)
        QuickTile("Controls", Icons.Filled.Dashboard, "quick-controls", Modifier.weight(1f), onClick = onControls)
    }
}

/** A small tile in the quick row: icon over its name, as wide as its neighbours. */
@Composable
private fun QuickTile(
    title: String,
    icon: ImageVector,
    tag: String,
    modifier: Modifier,
    active: Boolean = false,
    label: String = title,
    onClick: () -> Unit,
) {
    val haptics = LocalHaptics.current
    Surface(
        onClick = {
            haptics.tap(true)
            onClick()
        },
        enabled = LocalControlsEnabled.current,
        shape = RoundedCornerShape(18.dp),
        color = if (active) Pt.accent else Pt.surface,
        contentColor = if (active) Pt.onAccent else Color.White,
        modifier = modifier.heightIn(min = 56.dp).testTag(tag).semantics { contentDescription = label },
    ) {
        Column(
            Modifier.padding(horizontal = 4.dp, vertical = 8.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(3.dp, Alignment.CenterVertically),
        ) {
            Icon(icon, null, Modifier.size(22.dp))
            Text(title, style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
    }
}

@Composable
private fun CenterBottomBar(vm: AppModel) {
    Row(
        side.fillMaxWidth().height(64.dp).clip(CircleShape).background(Pt.surface).padding(horizontal = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        BarButton(Icons.AutoMirrored.Filled.Undo, "Back", "bar-back") { vm.key("back", haptic = false) }
        BarButton(Icons.Filled.Home, "Home", "bar-home") { vm.nav("home") }
        PlayPauseButton(vm, 48.dp, showLabel = false)
        Spacer(Modifier.weight(1f))
        VolumePill(vm)
    }
}

/** Concept D's control center: opens half way, pull up for the rest. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun ControlCenterSheet(
    vm: AppModel,
    onDismiss: () -> Unit,
) {
    val hub by vm.hub.collectAsState()
    var system by remember { mutableStateOf(false) }
    ModalBottomSheet(onDismissRequest = onDismiss, containerColor = Pt.background) {
        Column(Modifier.verticalScroll(rememberScrollState()).padding(horizontal = 20.dp).padding(bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
            Text(hub?.name ?: "Pi TV", style = MaterialTheme.typography.titleLarge, textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth())
            ControlCenterSections(vm, openSystem = { system = true }, onLaunch = onDismiss)
        }
    }
    if (system) SystemSheet(vm) { system = false }
}
