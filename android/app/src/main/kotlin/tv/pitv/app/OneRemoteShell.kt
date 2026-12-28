package tv.pitv.app

import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Undo
import androidx.compose.material.icons.filled.Apps
import androidx.compose.material.icons.filled.Bolt
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Keyboard
import androidx.compose.material.icons.filled.Tv
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import tv.pitv.app.layout.DPadCaptions

/** Header shared by the layouts: the connection chip on the left, Settings on the right. */
@Composable
fun ShellHeader(
    vm: AppModel,
    modifier: Modifier = Modifier,
    trailing: @Composable () -> Unit = {},
) {
    Row(modifier.fillMaxWidth().height(48.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        ConnectionChip(vm, Modifier.weight(1f, fill = false))
        Spacer(Modifier.weight(1f))
        trailing()
        CloseAppButton(vm)
        SettingsButton()
    }
}

/** Marks the controls inside as live (or paused while the hub is unreachable) and dims them accordingly. */
@Composable
fun ConnectionGate(
    vm: AppModel,
    modifier: Modifier = Modifier,
    content: @Composable ColumnScope.() -> Unit,
) {
    val link by vm.link.collectAsState()
    val enabled = link == Link.Connected
    CompositionLocalProvider(LocalControlsEnabled provides enabled) {
        Column(modifier.alpha(if (enabled) 1f else 0.4f), verticalArrangement = Arrangement.spacedBy(12.dp)) { content() }
    }
}

/** The D-pad (or the touch surface, per Settings) sized to the space it is given. */
@Composable
fun DpadArea(
    vm: AppModel,
    modifier: Modifier = Modifier,
    captions: DPadCaptions? = null,
    maxSize: Dp = 300.dp,
    swipeCapable: Boolean = false,
) {
    val mode by vm.ui.dpadMode.collectAsState()
    BoxWithConstraints(modifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
        if (swipeCapable && mode == "swipe") {
            TouchSurface(Modifier.fillMaxSize(), vm)
        } else {
            val side = minOf(maxSize, maxWidth, maxHeight).coerceAtLeast(160.dp)
            DPadControl(side, captions) { vm.key(it, haptic = false) }
        }
    }
}

@Composable
fun BackButton(
    vm: AppModel,
    size: Dp = 60.dp,
    showLabel: Boolean = true,
) = RoundIconButton(Icons.AutoMirrored.Filled.Undo, "Back", size = size, showLabel = showLabel, tag = "back") { vm.key("back", haptic = false) }

@Composable
fun HomeButton(
    vm: AppModel,
    size: Dp = 60.dp,
    showLabel: Boolean = true,
) = RoundIconButton(Icons.Filled.Home, "Home", size = size, showLabel = showLabel, tag = "home") { vm.nav("home") }

/** Concept A: one screen, nothing scrolls, nothing moves when playback starts. */
@Composable
fun OneRemoteShell(vm: AppModel) {
    val surface by vm.ui.surfaceMode.collectAsState()
    val state by vm.hubState.collectAsState()
    var sheet by remember { mutableStateOf<ControlSection?>(null) }
    var keyboard by remember { mutableStateOf(false) }
    var player by remember { mutableStateOf(false) }
    val captions = if (state?.foreground?.app == "mpv") DPadCaptions.video else null
    Column(Modifier.fillMaxSize().padding(horizontal = 20.dp).padding(bottom = 12.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        ShellHeader(vm)
        if (state.showsAppStrip) AppStripSlot(vm, { player = true }) else OnTvSlot(vm, onOpenPlayer = { player = true })
        ConnectionBanner(vm)
        ConnectionGate(vm, Modifier.weight(1f)) {
            SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth().testTag("surface-picker")) {
                listOf("dpad" to "D-pad", "touch" to "Touch", "trackpad" to "Trackpad").forEachIndexed { i, (id, label) ->
                    SegmentedButton(
                        selected = surface == id,
                        onClick = { vm.ui.setSurfaceMode(id) },
                        shape = SegmentedButtonDefaults.itemShape(i, 3),
                        enabled = LocalControlsEnabled.current,
                    ) { Text(label) }
                }
            }
            val surfaceModifier = Modifier.weight(1f).fillMaxWidth()
            when (surface) {
                "touch" -> TouchSurface(surfaceModifier, vm)
                "trackpad" -> TrackpadSurface(vm, surfaceModifier)
                else -> BoxWithConstraints(surfaceModifier, contentAlignment = Alignment.Center) {
                    DPadControl(minOf(300.dp, maxWidth, maxHeight).coerceAtLeast(160.dp), captions) { vm.key(it, haptic = false) }
                }
            }
            Row(Modifier.fillMaxWidth().padding(horizontal = 6.dp), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.Top) {
                BackButton(vm)
                HomeButton(vm)
                PlayPauseButton(vm, 72.dp)
                RoundIconButton(Icons.Filled.Keyboard, "Keyboard", tag = "keyboard") { keyboard = true }
            }
            VolumeBar(vm)
            Dock(
                listOf(
                    DockItem("Apps", Icons.Filled.Apps, ControlSection.Apps, "dock-apps"),
                    DockItem("Actions", Icons.Filled.Bolt, ControlSection.Actions, "dock-actions"),
                    DockItem("TV & audio", Icons.Filled.Tv, ControlSection.Tv, "dock-tv"),
                ),
            ) { sheet = it }
        }
    }
    sheet?.let { ControlSheet(vm, it) { sheet = null } }
    if (keyboard) KeyboardSheet(vm) { keyboard = false }
    if (player) PlayerSheet(vm) { player = false }
}

private class DockItem(val label: String, val icon: ImageVector, val section: ControlSection, val tag: String)

@Composable
private fun Dock(
    items: List<DockItem>,
    onOpen: (ControlSection) -> Unit,
) {
    val enabled = LocalControlsEnabled.current
    val haptics = LocalHaptics.current
    val shape = RoundedCornerShape(20.dp)
    Row(Modifier.fillMaxWidth().height(58.dp).border(1.dp, Pt.border, shape)) {
        items.forEach { item ->
            Surface(
                onClick = {
                    haptics.tap()
                    onOpen(item.section)
                },
                enabled = enabled,
                shape = shape,
                color = Pt.surface.copy(alpha = 0.6f),
                modifier = Modifier.weight(1f).height(58.dp).testTag(item.tag).semantics { contentDescription = item.label },
            ) {
                Column(Modifier.fillMaxSize(), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center) {
                    Icon(item.icon, null, Modifier.height(22.dp))
                    Text(item.label, style = MaterialTheme.typography.labelSmall)
                }
            }
        }
    }
}
