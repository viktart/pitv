package tv.pitv.app

import androidx.compose.foundation.background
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
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Gamepad
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Keyboard
import androidx.compose.material.icons.filled.Mouse
import androidx.compose.material.icons.filled.PlayCircle
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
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
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import tv.pitv.app.layout.DPadCaptions
import tv.pitv.app.layout.TvContext

/**
 * Concept B: the remote follows the TV. The hub tells us what is in front (launcher, player, browser, an app) and the
 * controls change to match; Back, Home and volume stay put in the bottom bar so muscle memory survives the switch.
 */
@Composable
fun AdaptiveShell(vm: AppModel) {
    val state by vm.hubState.collectAsState()
    val apps by vm.apps.collectAsState()
    val pb by vm.playback.collectAsState()
    var override by remember { mutableStateOf<TvContext?>(null) }
    var alternate by remember { mutableStateOf(false) }
    var keyboard by remember { mutableStateOf(false) }
    var allApps by remember { mutableStateOf(false) }
    var player by remember { mutableStateOf(false) }
    val context = override ?: TvContext.resolve(state?.foreground, apps)
    LaunchedEffect(context) { alternate = false }
    Column(Modifier.fillMaxSize().padding(horizontal = 20.dp).padding(bottom = 12.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        ContextHeader(vm, context, override, showsClose = context != TvContext.App) { override = it } // the app layout has a full-width one
        ConnectionBanner(vm)
        ConnectionGate(vm, Modifier.weight(1f)) {
            Column(Modifier.weight(1f).fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                when (context) {
                    TvContext.Launcher -> {
                        PasteLinkRow(vm)
                        DpadArea(vm, Modifier.weight(1f), swipeCapable = true)
                        JumpTo(vm) { allApps = true }
                    }
                    TvContext.App -> {
                        DpadArea(vm, Modifier.weight(1f), swipeCapable = true)
                        if (TvContext.closableTitle(state?.foreground, apps) != null) {
                            Surface(
                                onClick = { vm.closeFront() },
                                shape = RoundedCornerShape(16.dp),
                                color = Pt.surface,
                                modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp).testTag("close-app"),
                            ) {
                                Row(Modifier.padding(horizontal = 14.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.Center) {
                                    Icon(Icons.Filled.Close, null, Modifier.size(18.dp), tint = Pt.textSecondary)
                                    Text("  Close ${TvContext.title(state?.foreground, apps)}", color = Pt.textSecondary)
                                }
                            }
                        }
                        // The YouTube app's video has its strip where "Jump to" is, below the D-pad, which so stays put.
                        if (state.showsAppStrip) AppStripSlot(vm, { player = true }) else JumpTo(vm) { allApps = true }
                    }
                    TvContext.Player ->
                        if (pb.hasMedia && !alternate) {
                            Column(Modifier.weight(1f).verticalScroll(rememberScrollState())) { PlayerPanel(vm) }
                        } else {
                            DpadArea(vm, Modifier.weight(1f), captions = DPadCaptions.video, swipeCapable = true)
                        }
                    TvContext.Browse -> {
                        // A video in the page is playing: its controls are one tap away, and the trackpad stays.
                        if (pb?.isPage == true && pb.hasMedia) MiniPlayer(vm, { player = true })
                        if (alternate) {
                            DpadArea(vm, Modifier.weight(1f), swipeCapable = true)
                        } else {
                            TrackpadSurface(vm, Modifier.weight(1f).fillMaxWidth())
                            PointerButtons(vm)
                        }
                        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            LiveTypingField(vm, Modifier.weight(1f))
                            Text("LIVE", style = MaterialTheme.typography.labelMedium, color = Pt.ok, fontWeight = FontWeight.Bold)
                        }
                        ShortcutKeys(vm, scrolling = true)
                    }
                }
            }
            BottomBar(vm, context, alternate, { alternate = !alternate }) { keyboard = true }
        }
    }
    if (keyboard) KeyboardSheet(vm) { keyboard = false }
    if (allApps) ControlSheet(vm, ControlSection.Apps) { allApps = false }
    if (player) PlayerSheet(vm) { player = false }
}

@Composable
private fun JumpTo(
    vm: AppModel,
    onAll: () -> Unit,
) {
    val apps by vm.apps.collectAsState()
    val haptics = LocalHaptics.current
    val enabled = LocalControlsEnabled.current
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text("Jump to", Modifier.weight(1f), style = MaterialTheme.typography.titleSmall)
            TextButton(onAll) { Text("All apps", color = Pt.accentText) }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            apps.take(3).forEach { app ->
                val (fg, bg) = HubIcons.badge(app.icon)
                Surface(
                    onClick = {
                        haptics.tap(true)
                        vm.launch(app.id)
                    },
                    enabled = enabled,
                    shape = RoundedCornerShape(18.dp),
                    color = Pt.surface,
                    modifier = Modifier.weight(1f).heightIn(min = 84.dp).testTag("app-${app.id}").semantics { contentDescription = app.title + if (app.running) ", running" else "" },
                ) {
                    Column(Modifier.padding(vertical = 8.dp), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Box(Modifier.size(40.dp).clip(RoundedCornerShape(11.dp)).background(bg), contentAlignment = Alignment.Center) {
                            Icon(HubIcons.vector(app.icon), null, tint = fg)
                        }
                        Text(app.title, style = MaterialTheme.typography.labelMedium, fontWeight = FontWeight.SemiBold, maxLines = 1)
                    }
                }
            }
        }
    }
}

@Composable
private fun BottomBar(
    vm: AppModel,
    context: TvContext,
    alternate: Boolean,
    toggle: () -> Unit,
    openKeyboard: () -> Unit,
) {
    Row(
        Modifier.fillMaxWidth().height(64.dp).clip(CircleShape).background(Pt.surface).padding(horizontal = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        BarButton(Icons.AutoMirrored.Filled.Undo, "Back", "bar-back") { vm.key("back", haptic = false) }
        BarButton(Icons.Filled.Home, "Home", "bar-home") { vm.nav("home") }
        when (context) {
            TvContext.Player ->
                BarButton(if (alternate) Icons.Filled.PlayCircle else Icons.Filled.Gamepad, if (alternate) "Show player" else "Show D-pad", "bar-toggle", toggle)
            TvContext.Browse ->
                BarButton(if (alternate) Icons.Filled.Mouse else Icons.Filled.Gamepad, if (alternate) "Show trackpad" else "Show D-pad", "bar-toggle", toggle)
            TvContext.Launcher, TvContext.App -> BarButton(Icons.Filled.Keyboard, "Keyboard", "bar-keyboard", openKeyboard)
        }
        Spacer(Modifier.weight(1f))
        VolumePill(vm)
    }
}
