package tv.pitv.app

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.Link
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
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
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import tv.pitv.app.layout.TvContext

/**
 * "What is on the TV" header of the layouts that follow it: icon, hub and title, with a menu to pin the controls to one
 * context or switch TVs. Close and Settings sit on the right.
 */
@Composable
fun ContextHeader(
    vm: AppModel,
    context: TvContext,
    override: TvContext?,
    showsClose: Boolean = true,
    setOverride: (TvContext?) -> Unit,
) {
    val state by vm.hubState.collectAsState()
    val apps by vm.apps.collectAsState()
    val hub by vm.hub.collectAsState()
    val hubs by vm.hubs.collectAsState()
    val link by vm.link.collectAsState()
    var open by remember { mutableStateOf(false) }
    val title = if (override == null) TvContext.title(state?.foreground, apps) else context.title
    val hubName = hub?.name ?: "Pi TV"
    val caption = if (link != Link.Connected) link.pillText else if (override == null) "On $hubName" else "Manual · $hubName"
    Row(Modifier.fillMaxWidth().height(56.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Box(Modifier.weight(1f)) {
            Surface(
                onClick = { open = true },
                color = Color.Transparent,
                modifier = Modifier.testTag("context-menu").semantics {
                    contentDescription = "Connection: ${link.pillText}"
                    stateDescription = "On the TV: ${TvContext.title(state?.foreground, apps)}"
                },
            ) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Box(Modifier.size(40.dp).clip(RoundedCornerShape(12.dp)).background(Pt.accentFill), contentAlignment = Alignment.Center) {
                        Icon(context.icon(), null, tint = Pt.accentText)
                    }
                    Column {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            Box(Modifier.size(7.dp).background(link.color, CircleShape))
                            Text(caption, style = MaterialTheme.typography.labelMedium, color = Pt.textTertiary)
                        }
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text(title, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold, maxLines = 1)
                            Icon(Icons.Filled.KeyboardArrowDown, null, Modifier.size(18.dp), tint = Pt.textTertiary)
                        }
                    }
                }
            }
            DropdownMenu(open, { open = false }) {
                DropdownMenuItem(
                    text = { Text("Follow the TV") },
                    leadingIcon = { if (override == null) Icon(Icons.Filled.Check, null) },
                    onClick = { open = false; setOverride(null) },
                )
                TvContext.entries.forEach { c ->
                    DropdownMenuItem(
                        text = { Text(c.title) },
                        leadingIcon = { if (override == c) Icon(Icons.Filled.Check, null) else Icon(c.icon(), null) },
                        onClick = { open = false; setOverride(c) },
                    )
                }
                if (hubs.size > 1) {
                    hubs.forEach { h ->
                        DropdownMenuItem(
                            text = { Text(h.name) },
                            leadingIcon = { if (h.id == hub?.id) Icon(Icons.Filled.Check, null) },
                            onClick = { open = false; vm.select(h) },
                        )
                    }
                }
            }
        }
        if (showsClose) CloseAppButton(vm)
        SettingsButton()
    }
}

/** "Play a link from the clipboard". */
@Composable
fun PasteLinkRow(
    vm: AppModel,
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    Surface(shape = RoundedCornerShape(16.dp), color = Pt.surface.copy(alpha = 0.6f), modifier = modifier.fillMaxWidth().heightIn(min = 52.dp)) {
        Row(Modifier.padding(start = 14.dp, end = 4.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Icon(Icons.Filled.Link, null, tint = Pt.accentText)
            Text("Play a link from the clipboard", Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium, color = Pt.textSecondary, maxLines = 1)
            TextButton({ pasteLink(context, vm) }, Modifier.testTag("paste-link")) { Text("Paste", color = Pt.accentText) }
        }
    }
}

/** An icon in a layout's bottom bar. */
@Composable
fun BarButton(
    icon: ImageVector,
    label: String,
    tag: String,
    action: () -> Unit,
) {
    val haptics = LocalHaptics.current
    Surface(
        onClick = {
            haptics.tap()
            action()
        },
        enabled = LocalControlsEnabled.current,
        shape = CircleShape,
        color = Color.Transparent,
        modifier = Modifier.size(52.dp).testTag(tag).semantics { contentDescription = label },
    ) { Box(contentAlignment = Alignment.Center) { Icon(icon, null) } }
}
