package tv.pitv.app

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.Tune
import tv.pitv.app.layout.TvContext
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp

/** Cross-cutting UI state any layout can drive: right now, whether Settings is open. */
class Router {
    var showSettings by mutableStateOf(false)
}

val LocalRouter = staticCompositionLocalOf { Router() }

val Link.color: Color
    get() =
        when (this) {
            Link.Connected -> Pt.ok
            Link.Connecting, Link.Reconnecting -> Pt.warn
            Link.Offline, Link.Revoked -> Pt.danger
        }

/** "● Pi TV ⌄": which TV this is, whether it is reachable, and a menu to switch TVs. */
@Composable
fun ConnectionChip(
    vm: AppModel,
    modifier: Modifier = Modifier,
) {
    val hub by vm.hub.collectAsState()
    val hubs by vm.hubs.collectAsState()
    val link by vm.link.collectAsState()
    var open by remember { mutableStateOf(false) }
    Box(modifier) {
        Surface(
            onClick = { open = true },
            shape = CircleShape,
            color = if (link == Link.Connected) Pt.surface else Pt.warnFill,
            modifier =
                Modifier.heightIn(min = 40.dp).testTag("connection-chip").semantics {
                    contentDescription = "Connection: ${link.pillText}"
                    stateDescription = hub?.name.orEmpty()
                },
        ) {
            Row(
                Modifier.padding(start = 12.dp, end = 10.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Box(Modifier.size(9.dp).background(link.color, CircleShape))
                Text(hub?.name ?: "Pi TV", style = MaterialTheme.typography.titleSmall, maxLines = 1)
                if (link != Link.Connected) Text(link.pillText, style = MaterialTheme.typography.bodySmall, color = link.color)
                Icon(Icons.Filled.KeyboardArrowDown, null, Modifier.size(18.dp), tint = Pt.textSecondary)
            }
        }
        DropdownMenu(open, { open = false }) {
            hubs.forEach { h ->
                DropdownMenuItem(
                    text = { Text(h.name) },
                    leadingIcon = { if (h.id == hub?.id) Icon(Icons.Filled.Check, null) },
                    onClick = {
                        open = false
                        vm.select(h)
                    },
                )
            }
        }
    }
}

@Composable
fun SettingsButton(modifier: Modifier = Modifier) {
    val router = LocalRouter.current
    Surface(
        onClick = { router.showSettings = true },
        shape = CircleShape,
        color = Pt.surface,
        modifier = modifier.size(44.dp).testTag("settings-button").semantics { contentDescription = "Settings" },
    ) {
        Box(contentAlignment = Alignment.Center) { Icon(Icons.Filled.Tune, null, Modifier.size(22.dp), tint = Pt.textSecondary) }
    }
}

/** Closes whatever is in front on the TV (an app, the browser, the video). Not there on the home screen. */
@Composable
fun CloseAppButton(
    vm: AppModel,
    modifier: Modifier = Modifier,
) {
    val state by vm.hubState.collectAsState()
    val apps by vm.apps.collectAsState()
    val link by vm.link.collectAsState()
    val haptics = LocalHaptics.current
    val title = TvContext.closableTitle(state?.foreground, apps).takeIf { link == Link.Connected } ?: return
    Surface(
        onClick = {
            haptics.tap()
            vm.closeFront()
        },
        shape = CircleShape,
        color = Pt.surface,
        modifier = modifier.size(44.dp).testTag("close-app").semantics { contentDescription = "Close $title" },
    ) {
        Box(contentAlignment = Alignment.Center) { Icon(Icons.Filled.Close, null, Modifier.size(22.dp), tint = Pt.textSecondary) }
    }
}

/**
 * Shown while the hub is unreachable: says what is going on, offers Retry / Switch TV and the usual causes.
 * [AppModel.offlineNotice] adds the short delay, so a normal connect at launch doesn't flash it.
 */
@Composable
fun ConnectionBanner(vm: AppModel) {
    val noticeVisible by vm.offlineNotice.collectAsState()
    val link by vm.link.collectAsState()
    val hub by vm.hub.collectAsState()
    val hubs by vm.hubs.collectAsState()
    if (!noticeVisible || link == Link.Connected || link == Link.Revoked) return
    var help by remember { mutableStateOf(false) }
    var switchOpen by remember { mutableStateOf(false) }
    val shape = RoundedCornerShape(20.dp)
    Column(
        Modifier.fillMaxWidth().clip(shape).background(Pt.warnFill).border(1.dp, Pt.warn.copy(alpha = 0.35f), shape).padding(16.dp).testTag("connection-banner"),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            CircularProgressIndicator(Modifier.size(20.dp), color = Pt.warn, strokeWidth = 2.dp)
            Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                Text("Can't reach ${hub?.name ?: "Pi TV"}", style = MaterialTheme.typography.titleMedium)
                Text(
                    "Trying again every few seconds. Buttons are paused so nothing fires twice when it comes back.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = Pt.textSecondary,
                )
            }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(
                { vm.reconnect() },
                Modifier.weight(1f).heightIn(min = 48.dp).testTag("retry-now"),
                colors = ButtonDefaults.buttonColors(containerColor = Pt.warn, contentColor = Color(0xFF1A1205)),
            ) { Text("Retry now", fontWeight = FontWeight.Bold) }
            if (hubs.size > 1) {
                Box(Modifier.weight(1f)) {
                    OutlinedButton({ switchOpen = true }, Modifier.fillMaxWidth().heightIn(min = 48.dp)) { Text("Switch TV") }
                    DropdownMenu(switchOpen, { switchOpen = false }) {
                        hubs.filter { it.id != hub?.id }.forEach { h ->
                            DropdownMenuItem(text = { Text(h.name) }, onClick = { switchOpen = false; vm.select(h) })
                        }
                    }
                }
            }
        }
        TextButton({ help = !help }) { Text(if (help) "Hide help" else "If it doesn't come back", color = Pt.textSecondary) }
        if (help) {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("1  Is the phone on the same Wi-Fi as the Pi?", color = Pt.textSecondary, style = MaterialTheme.typography.bodyMedium)
                Text("2  Is the Pi powered on? The TV can be off.", color = Pt.textSecondary, style = MaterialTheme.typography.bodyMedium)
                Text("3  Removed from the hub? Forget it in Settings and pair again.", color = Pt.textSecondary, style = MaterialTheme.typography.bodyMedium)
            }
        }
    }
}
