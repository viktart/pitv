package tv.pitv.app

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.material.icons.filled.Remove
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.serialization.json.put
import tv.pitv.core.PlaybackState
import tv.pitv.core.SubtitleStyle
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

/**
 * Season, episode, subtitles, audio and quality menus when the player has them, subtitle settings, and "Full screen" for a
 * video in a web page (E13-S11).
 */
@Composable
fun PlayerExtras(
    vm: AppModel,
    p: PlaybackState,
) {
    val menus = TrackMenus.make(p)
    val page = p.page
    val style = p.subtitleStyle
    if (menus.isEmpty() && page == null && style == null) return
    val enabled = LocalControlsEnabled.current
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        val series = menus.filter { it.kind == TrackMenu.Kind.Season || it.kind == TrackMenu.Kind.Episode }
        listOf(series, menus - series.toSet()).filter { it.isNotEmpty() }.forEach { row ->
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                row.forEach { menu -> TrackButton(vm, menu, Modifier.weight(1f)) }
            }
        }
        if (style != null) SubtitleSettings(vm, style)
        if (page != null) {
            Row(
                Modifier.fillMaxWidth().heightIn(min = 48.dp).clip(RoundedCornerShape(16.dp)).background(Pt.surface)
                    .toggleable(page.fill, enabled = enabled, role = Role.Switch) { vm.setFill(it) }.testTag("fill-screen").padding(horizontal = 14.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text("Full screen", Modifier.weight(1f), style = MaterialTheme.typography.titleSmall)
                Switch(page.fill, onCheckedChange = null, enabled = enabled)
            }
        }
    }
}

/** Size, height, delay and colors of the subtitles, folded away until asked for. */
@Composable
private fun SubtitleSettings(
    vm: AppModel,
    style: SubtitleStyle,
) {
    var open by rememberSaveable { mutableStateOf(false) }
    val enabled = LocalControlsEnabled.current
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(Pt.surface).padding(horizontal = 14.dp)) {
        Row(
            Modifier.fillMaxWidth().heightIn(min = 48.dp).clickable { open = !open }.testTag("subtitle-settings"),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text("Subtitle settings", Modifier.weight(1f), style = MaterialTheme.typography.titleSmall)
            Icon(if (open) Icons.Filled.KeyboardArrowUp else Icons.Filled.KeyboardArrowDown, null)
        }
        if (!open) return@Column
        Stepper("Size", "size", "${style.size} %") { vm.setSubtitleStyle { put("size", style.steppedSize(it)) } }
        Stepper("Height", "lift", "${style.lift}") { vm.setSubtitleStyle { put("lift", style.steppedLift(it)) } }
        Stepper("Delay", "delay", style.delayText) { vm.setSubtitleStyle { put("delay", style.steppedDelay(it)) } }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterHorizontally)) {
            listOf("default" to "Default", "on" to "Box", "off" to "No box").forEach { (value, label) ->
                FilterChip(
                    selected = style.background == value,
                    onClick = { vm.setSubtitleStyle { put("background", value) } },
                    label = { Text(label) },
                    enabled = enabled,
                    modifier = Modifier.testTag("subtitle-background-$value"),
                )
            }
        }
        Row(
            Modifier.fillMaxWidth().heightIn(min = 48.dp)
                .toggleable(style.yellow, enabled = enabled, role = Role.Switch) { on -> vm.setSubtitleStyle { put("yellow", on) } }
                .testTag("subtitle-yellow"),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text("Yellow text", Modifier.weight(1f))
            Switch(style.yellow, onCheckedChange = null, enabled = enabled)
        }
        TextButton(
            { vm.setSubtitleStyle { put("reset", true) } },
            Modifier.align(Alignment.CenterHorizontally).testTag("subtitle-reset"),
            enabled = enabled,
        ) { Text("Reset") }
    }
}

@Composable
private fun Stepper(
    title: String,
    field: String,
    value: String,
    change: (Int) -> Unit,
) {
    val enabled = LocalControlsEnabled.current
    Row(Modifier.fillMaxWidth().heightIn(min = 48.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(title, Modifier.weight(1f))
        IconButton({ change(-1) }, Modifier.testTag("subtitle-$field-down"), enabled = enabled) { Icon(Icons.Filled.Remove, "$title down") }
        Text(value, Modifier.widthIn(min = 64.dp).testTag("subtitle-$field-value"), textAlign = TextAlign.Center)
        IconButton({ change(1) }, Modifier.testTag("subtitle-$field-up"), enabled = enabled) { Icon(Icons.Filled.Add, "$title up") }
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
