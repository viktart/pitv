package tv.pitv.app

import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.unit.dp

/** The original tab layout, kept as "Classic" while the new layouts are compared. */
@Composable
fun RemoteScreen(vm: AppModel) {
    var tab by remember { mutableStateOf(0) }
    var settingsPage by remember { mutableStateOf(SettingsPage.Main) }
    val status by vm.status.collectAsState()
    val error by vm.error.collectAsState()
    androidx.compose.material3.Scaffold(
        bottomBar = {
            androidx.compose.material3.NavigationBar {
                listOf("Remote", "Trackpad", "Apps", "Actions", "Settings").forEachIndexed { i, label ->
                    NavigationBarItem(selected = tab == i, onClick = { tab = i }, icon = {}, label = { Text(label) })
                }
            }
        },
    ) { pad ->
        Column(Modifier.fillMaxSize().padding(pad).padding(16.dp).then(if (tab == 4) Modifier else Modifier.verticalScroll(rememberScrollState())), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text(status, style = MaterialTheme.typography.titleMedium)
            error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            when (tab) {
                0 -> DPad(vm)
                1 -> Trackpad(vm)
                2 -> AppsList(vm)
                3 -> ActionsList(vm)
                else -> SettingsContent(vm, settingsPage, { settingsPage = it }, Modifier.weight(1f))
            }
        }
    }
}

@Composable
fun DPad(vm: AppModel) {
    val pb by vm.playback.collectAsState()
    val state by vm.hubState.collectAsState()
    var url by remember { mutableStateOf("") }
    var player by remember { mutableStateOf(false) }
    val btn = Modifier.heightIn(min = 56.dp)
    if (state.showsAppStrip) {
        AppStripSlot(vm, { player = true })
        if (player) PlayerSheet(vm) { player = false }
    } else {
        pb?.item?.let { Text(it.title ?: it.url, style = MaterialTheme.typography.bodyLarge) }
        pb?.let { p ->
            if (p.isPage) InBrowserBadge()
            ScrubBar(vm, p)
            PlayerExtras(vm, p)
        }
    }
    pb?.queue?.takeIf { it.isNotEmpty() }?.let { q ->
        Text("Up next (${q.size})", style = MaterialTheme.typography.titleSmall)
        q.forEach { item ->
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(item.title ?: item.url, Modifier.weight(1f), maxLines = 1)
                TextButton({ vm.queueRemove(item.id) }) { Text("Remove") }
            }
        }
        TextButton({ vm.queueClear() }) { Text("Clear queue") }
    }
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Button({ vm.playback("toggle") }, btn) { Text(if (pb?.paused == true) "Play" else "Pause") }
        Button({ vm.volume("step", -5) }, btn) { Text("Vol -") }
        Button({ vm.volume("step", 5) }, btn) { Text("Vol +") }
        Button({ vm.volume("toggle_mute") }, btn) { Text("Mute") }
    }
    Button({ vm.key("up") }, btn) { Text("Up") }
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Button({ vm.key("left") }, btn) { Text("Left") }
        Button({ vm.key("enter") }, btn) { Text("OK") }
        Button({ vm.key("right") }, btn) { Text("Right") }
    }
    Button({ vm.key("down") }, btn) { Text("Down") }
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Button({ vm.key("back") }, btn) { Text("Back") }
        Button({ vm.nav("home") }, btn) { Text("Home") }
        Button({ vm.nav("desktop") }, btn) { Text("Desktop") }
    }
    OutlinedTextField(url, { url = it }, label = { Text("Play a link on the TV") }, singleLine = true)
    Button({ vm.playUrl(url.trim()); url = "" }, btn) { Text("Send") }
}

@Composable
fun AppsList(vm: AppModel) {
    val apps by vm.apps.collectAsState()
    apps.forEach { a -> Button({ vm.launch(a.id) }, Modifier.heightIn(min = 56.dp).fillMaxWidth()) { Text(a.title + if (a.running) " (running)" else "") } }
}

@Composable
fun ActionsList(vm: AppModel) {
    val actions by vm.actions.collectAsState()
    var pending by remember { mutableStateOf<tv.pitv.core.QuickAction?>(null) }
    actions.forEach { a ->
        Button({ if (a.confirm) pending = a else vm.runAction(a) }, Modifier.heightIn(min = 56.dp).fillMaxWidth()) { Text(a.title) }
    }
    pending?.let { a ->
        androidx.compose.material3.AlertDialog(
            onDismissRequest = { pending = null },
            title = { Text(a.title) },
            text = { Text("Run this on the TV?") },
            confirmButton = { TextButton({ vm.runAction(a); pending = null }) { Text("Run") } },
            dismissButton = { TextButton({ pending = null }) { Text("Cancel") } },
        )
    }
}

@Composable
fun Trackpad(vm: AppModel) {
    var text by remember { mutableStateOf("") }
    androidx.compose.foundation.layout.Box(
        Modifier.fillMaxWidth().heightIn(min = 260.dp)
            .background(MaterialTheme.colorScheme.surfaceVariant, MaterialTheme.shapes.large)
            .pointerInput(Unit) {
                detectTapGestures(onTap = { vm.click() }, onLongPress = { vm.click(tv.pitv.core.MouseButton.Right) })
            }
            .pointerInput(Unit) {
                // One finger moves the pointer; two fingers scroll (natural direction).
                awaitEachGesture {
                    awaitFirstDown()
                    do {
                        val event = awaitPointerEvent()
                        val down = event.changes.filter { it.pressed }
                        if (down.size >= 2) {
                            val dy = down.map { it.position.y - it.previousPosition.y }.average()
                            val dx = down.map { it.position.x - it.previousPosition.x }.average()
                            vm.scrollPointer(-dx / 8.0, -dy / 8.0)
                        } else if (down.size == 1) {
                            val d = down[0].position - down[0].previousPosition
                            vm.movePointer(d.x.toDouble(), d.y.toDouble())
                        }
                        event.changes.forEach { it.consume() }
                    } while (event.changes.any { it.pressed })
                }
            },
    ) { Text("Trackpad", Modifier.padding(16.dp)) }
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        listOf("Scroll up" to -3.0, "Scroll down" to 3.0).forEach { (label, notches) ->
            HoldRepeatButton(
                step = { vm.scrollPointer(0.0, notches) },
                repeatStep = { vm.scrollPointer(0.0, notches * tv.pitv.app.layout.ScrollRepeat.FRACTION / 3) },
                modifier = Modifier.heightIn(min = 48.dp),
            ) { Text(label, Modifier.padding(horizontal = 14.dp)) }
        }
        Button({ vm.click(tv.pitv.core.MouseButton.Right) }, Modifier.heightIn(min = 48.dp)) { Text("Right click") }
    }
    OutlinedTextField(text, { text = it }, label = { Text("Type on the TV") }, singleLine = true)
    Button({ vm.typeText(text); text = "" }, Modifier.heightIn(min = 48.dp)) { Text("Send text") }
}

/** Position bar that advances between the hub's 1 Hz events (reported + elapsed x speed while playing). */
@Composable
fun ScrubBar(vm: AppModel, pb: tv.pitv.core.PlaybackState) {
    val duration = pb.duration ?: return
    if (pb.live || duration <= 0) return
    var now by remember { mutableStateOf(System.currentTimeMillis()) }
    var scrub by remember { mutableStateOf<Float?>(null) }
    LaunchedEffect(pb) { while (true) { now = System.currentTimeMillis(); kotlinx.coroutines.delay(250) } }
    val playing = pb.status == "playing" && !pb.paused
    val shown = estimatePosition(pb.position, vm.playbackStampMs, now, pb.speed, playing, duration)
    val followed = vm.scrubTarget.collectAsState().value?.toFloat()
    androidx.compose.material3.Slider(
        value = scrub ?: followed ?: shown.toFloat(),
        onValueChange = { scrub = it },
        onValueChangeFinished = { scrub?.let { vm.seekTo(it.toDouble()) }; scrub = null },
        valueRange = 0f..duration.toFloat(),
    )
    Text(formatTime(scrub?.toDouble() ?: followed?.toDouble() ?: shown) + " / " + formatTime(duration), style = MaterialTheme.typography.bodySmall)
}

