package tv.pitv.app

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import tv.pitv.core.PlaybackState
import tv.pitv.core.TrackMenu
import tv.pitv.core.TrackMenus

/** The video plays in a web page on the TV, not in the TV player. */
@Composable
fun InBrowserBadge() {
    Text(
        "In browser",
        style = MaterialTheme.typography.labelSmall,
        color = Pt.accentText,
        modifier = Modifier.clip(CircleShape).background(Pt.accentFill).padding(horizontal = 8.dp, vertical = 2.dp).testTag("in-browser"),
    )
}

/** Subtitles, audio and quality menus when the player has them, and "Fill screen" for a video in a web page (E13-S11). */
@Composable
fun PlayerExtras(
    vm: AppModel,
    p: PlaybackState,
) {
    val menus = TrackMenus.make(p)
    val page = p.page
    if (menus.isEmpty() && page == null) return
    val enabled = LocalControlsEnabled.current
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        if (menus.isNotEmpty()) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                menus.forEach { menu -> TrackButton(vm, menu, Modifier.weight(1f)) }
            }
        }
        if (page != null) {
            Row(
                Modifier.fillMaxWidth().heightIn(min = 48.dp).clip(RoundedCornerShape(16.dp)).background(Pt.surface)
                    .toggleable(page.fill, enabled = enabled, role = Role.Switch) { vm.setFill(it) }.testTag("fill-screen").padding(horizontal = 14.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text("Fill screen", Modifier.weight(1f), style = MaterialTheme.typography.titleSmall)
                Switch(page.fill, onCheckedChange = null, enabled = enabled)
            }
        }
    }
}

@Composable
private fun TrackButton(
    vm: AppModel,
    menu: TrackMenu,
    modifier: Modifier,
) {
    var open by remember { mutableStateOf(false) }
    Box(modifier) {
        OutlinedButton(
            onClick = { open = true },
            enabled = LocalControlsEnabled.current,
            modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp).testTag("track-menu-${menu.kind.wire}"),
        ) {
            Text(menu.kind.title, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        DropdownMenu(open, { open = false }) {
            menu.entries.forEach { entry ->
                DropdownMenuItem(
                    text = { Text(entry.label) },
                    leadingIcon = { if (entry.selected) Icon(Icons.Filled.Check, null) },
                    onClick = {
                        open = false
                        vm.selectTrack(menu.kind, entry.id)
                    },
                    modifier = Modifier.semantics { selected = entry.selected },
                )
            }
        }
    }
}
