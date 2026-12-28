package tv.pitv.app

import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material.icons.filled.Dashboard
import androidx.compose.material.icons.filled.Gamepad
import androidx.compose.material.icons.filled.Keyboard
import androidx.compose.material.icons.filled.Mouse
import androidx.compose.material.icons.filled.Thermostat
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import tv.pitv.app.layout.DPadCaptions

private enum class CcTab(val label: String, val icon: ImageVector, val tag: String) {
    Remote("Remote", Icons.Filled.Gamepad, "tab-remote"),
    Trackpad("Trackpad", Icons.Filled.Mouse, "tab-trackpad"),
    Home("Home", Icons.Filled.Dashboard, "tab-home"),
}

/**
 * Concept C: three tabs (Remote, Trackpad, Home) with a mini player that follows you across them, and a Home tab that
 * works like a control center (TV, input, output, AirPlay, apps, actions, system).
 */
@Composable
fun ControlCenterShell(vm: AppModel) {
    var tab by rememberSaveable { mutableStateOf(CcTab.Remote) }
    var keyboard by remember { mutableStateOf(false) }
    var player by remember { mutableStateOf(false) }
    var system by remember { mutableStateOf(false) }
    val pb by vm.playback.collectAsState()
    val state by vm.hubState.collectAsState()
    Scaffold(
        containerColor = Pt.background,
        contentWindowInsets = WindowInsets(0, 0, 0, 0),
        bottomBar = {
            Column {
                val bar = Modifier.padding(horizontal = 12.dp, vertical = 8.dp)
                if (tab == CcTab.Remote && state.showsAppStrip) {
                    AppStripSlot(vm, { player = true }, bar)
                } else if (pb.hasMedia) {
                    MiniPlayer(vm, { player = true }, bar)
                }
                NavigationBar(containerColor = Pt.surface, windowInsets = WindowInsets(0, 0, 0, 0)) {
                    CcTab.entries.forEach { t ->
                        NavigationBarItem(
                            selected = tab == t,
                            onClick = { tab = t },
                            icon = { Icon(t.icon, null) },
                            label = { Text(t.label) },
                            modifier = Modifier.testTag(t.tag),
                            colors =
                                NavigationBarItemDefaults.colors(
                                    selectedIconColor = Pt.accentText,
                                    selectedTextColor = Pt.accentText,
                                    indicatorColor = Pt.accentFill,
                                ),
                        )
                    }
                }
            }
        },
    ) { pad ->
        Column(Modifier.fillMaxSize().padding(pad).padding(horizontal = 20.dp)) {
            when (tab) {
                CcTab.Remote -> RemoteTab(vm) { keyboard = true }
                CcTab.Trackpad -> TrackpadTab(vm) { keyboard = true }
                CcTab.Home -> HomeTab(vm) { system = true }
            }
        }
    }
    if (keyboard) KeyboardSheet(vm) { keyboard = false }
    if (player) PlayerSheet(vm) { player = false }
    if (system) SystemSheet(vm) { system = false }
}

@Composable
private fun StatusLine(vm: AppModel): String {
    val state by vm.hubState.collectAsState()
    val power =
        when (state?.tv?.power) {
            "on" -> "TV on"
            "standby" -> "TV standby"
            else -> null
        }
    return listOfNotNull(power, state?.volume?.sink?.name).joinToString(" · ")
}

@Composable
private fun ColumnScope.RemoteTab(
    vm: AppModel,
    openKeyboard: () -> Unit,
) {
    val state by vm.hubState.collectAsState()
    val link by vm.link.collectAsState()
    val captions = if (state?.foreground?.app == "mpv") DPadCaptions.video else null
    val status = StatusLine(vm)
    ShellHeader(vm) { if (link == Link.Connected && status.isNotEmpty()) Text(status, style = MaterialTheme.typography.bodySmall, color = Pt.textSecondary, maxLines = 1) }
    ConnectionBanner(vm)
    ConnectionGate(vm, Modifier.weight(1f)) {
        DpadArea(vm, Modifier.weight(1f), captions = captions, swipeCapable = true)
        Row(Modifier.fillMaxWidth().padding(bottom = 8.dp), horizontalArrangement = Arrangement.SpaceEvenly, verticalAlignment = Alignment.CenterVertically) {
            Column(verticalArrangement = Arrangement.spacedBy(16.dp)) {
                BackButton(vm, 66.dp, showLabel = false)
                RoundIconButton(Icons.Filled.Keyboard, "Keyboard", size = 66.dp, showLabel = false, tag = "keyboard") { openKeyboard() }
            }
            Column(verticalArrangement = Arrangement.spacedBy(16.dp)) {
                HomeButton(vm, 66.dp, showLabel = false)
                PlayPauseButton(vm, 66.dp, showLabel = false)
            }
            VolumeRocker(vm)
        }
    }
}

@Composable
private fun ColumnScope.TrackpadTab(
    vm: AppModel,
    openKeyboard: () -> Unit,
) {
    KeepScreenOn()
    ShellHeader(vm)
    ConnectionBanner(vm)
    ConnectionGate(vm, Modifier.weight(1f).padding(bottom = 8.dp)) {
        TrackpadSurface(vm, Modifier.weight(1f).fillMaxWidth())
        PointerButtons(vm)
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            RoundIconButton(Icons.Filled.Keyboard, "Keyboard", size = 48.dp, showLabel = false, tag = "keyboard") { openKeyboard() }
            Text("Keyboard", style = MaterialTheme.typography.titleSmall, color = Pt.textSecondary)
        }
    }
}

@Composable
private fun HomeTab(
    vm: AppModel,
    openSystem: () -> Unit,
) {
    val hub by vm.hub.collectAsState()
    val link by vm.link.collectAsState()
    val status = StatusLine(vm)
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(18.dp)) {
        Row(Modifier.fillMaxWidth().padding(top = 8.dp), verticalAlignment = Alignment.Top) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(hub?.name ?: "Pi TV", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
                Text(
                    if (link == Link.Connected) listOf("Connected", status).filter { it.isNotEmpty() }.joinToString(" · ") else link.pillText,
                    style = MaterialTheme.typography.bodySmall,
                    color = Pt.textSecondary,
                )
            }
            CloseAppButton(vm)
            SettingsButton()
        }
        ConnectionBanner(vm)
        ControlCenterSections(vm, openSystem)
    }
}

/** Control center's Home: TV, volume, apps, actions, system. A tab in Concept C, a sheet in Concept D. */
@Composable
fun ControlCenterSections(
    vm: AppModel,
    openSystem: () -> Unit,
    onLaunch: () -> Unit = {},
) {
    val link by vm.link.collectAsState()
    val st by vm.status2.collectAsState()
    LaunchedEffect(link) { if (link == Link.Connected) vm.loadSettings() }
    ConnectionGate(vm) {
        TvTiles(vm)
        VolumeBar(vm)
        Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            SectionLabel("Apps")
            AppTiles(vm, onLaunch = onLaunch)
        }
        Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            SectionLabel("Quick actions")
            ActionTiles(vm)
        }
        val shape = RoundedCornerShape(16.dp)
        Row(
            Modifier.fillMaxWidth().heightIn(min = 56.dp).border(1.dp, Pt.border, shape).clickable(enabled = LocalControlsEnabled.current, onClick = openSystem)
                .padding(horizontal = 14.dp).testTag("system-row"),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Icon(Icons.Filled.Thermostat, null, tint = Pt.textSecondary)
            Column(Modifier.weight(1f)) {
                Text("System", style = MaterialTheme.typography.titleSmall)
                Text(systemSummary(st), style = MaterialTheme.typography.bodySmall, color = Pt.textSecondary)
            }
            Icon(Icons.Filled.ChevronRight, null, tint = Pt.textTertiary)
        }
        Spacer(Modifier.heightIn(min = 8.dp))
    }
}

/** The screen stays awake while you use the trackpad (FR-APP-08). */
@Composable
fun KeepScreenOn() {
    val view = LocalView.current
    DisposableEffect(view) {
        view.keepScreenOn = true
        onDispose { view.keepScreenOn = false }
    }
}
