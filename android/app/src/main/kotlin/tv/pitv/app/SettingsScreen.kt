package tv.pitv.app

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.provider.Settings
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material.icons.filled.ViewModule
import androidx.compose.material3.AlertDialog
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.mutableFloatStateOf
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import androidx.compose.material3.OutlinedTextField
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.ui.platform.testTag
import tv.pitv.core.TvControl
import tv.pitv.core.ir.IrCodeTable
import tv.pitv.core.ir.IrPlan
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Slider
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.LifecycleResumeEffect
import kotlinx.coroutines.launch
import tv.pitv.app.layout.LayoutShortcuts
import tv.pitv.app.layout.RemoteLayout

enum class SettingsPage(val title: String) {
    Main("Settings"),
    TvAudio("TV, audio & mirroring"),
    System("System & updates"),
}

/** Settings as a full screen over any layout (the Classic layout shows [SettingsContent] in its own tab instead). */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SettingsScreen(
    vm: AppModel,
    onClose: () -> Unit,
) {
    var page by rememberSaveable { mutableStateOf(SettingsPage.Main) }
    BackHandler { if (page != SettingsPage.Main) page = SettingsPage.Main else onClose() }
    Scaffold(
        containerColor = Pt.background,
        topBar = {
            TopAppBar(
                title = { Text(page.title) },
                navigationIcon = {
                    IconButton({ if (page != SettingsPage.Main) page = SettingsPage.Main else onClose() }, Modifier.testTag("settings-back")) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back")
                    }
                },
            )
        },
    ) { pad -> SettingsContent(vm, page, { page = it }, Modifier.padding(pad), onClose) }
}

@Composable
fun SettingsContent(
    vm: AppModel,
    page: SettingsPage,
    setPage: (SettingsPage) -> Unit,
    modifier: Modifier = Modifier,
    onClose: () -> Unit = {},
) {
    Column(modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(20.dp)) {
        when (page) {
            SettingsPage.Main -> MainSettings(vm, setPage, onClose)
            SettingsPage.TvAudio -> TvAudioSettings(vm)
            SettingsPage.System -> SystemSettings(vm)
        }
    }
}

@Composable
private fun Group(
    title: String,
    footer: String? = null,
    content: @Composable () -> Unit,
) {
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        SectionLabel(title)
        Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(18.dp)).background(Pt.surface).padding(horizontal = 16.dp, vertical = 8.dp)) { content() }
        footer?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = Pt.textTertiary, modifier = Modifier.padding(horizontal = 4.dp)) }
    }
}

@Composable
private fun Row2(
    label: String,
    value: String,
) {
    Row(Modifier.fillMaxWidth().heightIn(min = 48.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween) {
        Text(label)
        Text(value, color = Pt.textSecondary)
    }
}

@Composable
private fun SwitchRow(
    label: String,
    checked: Boolean,
    tag: String,
    onChange: (Boolean) -> Unit,
) {
    Row(Modifier.fillMaxWidth().heightIn(min = 52.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(label, Modifier.weight(1f))
        Switch(checked, onChange, Modifier.testTag(tag))
    }
}

/**
 * The playback notification needs Android 13's notification permission. Shown only while it is missing: the first tap asks,
 * later taps open the system settings, because Android stops showing its own dialog after a refusal.
 */
@Composable
private fun NotificationPermissionButton(prefs: UiPrefs) {
    if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) return
    val context = LocalContext.current
    fun allowed() = ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED
    var granted by remember { mutableStateOf(allowed()) }
    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted = it }
    LifecycleResumeEffect(Unit) {
        granted = allowed()
        onPauseOrDispose { }
    }
    if (granted) return
    TextButton(
        {
            if (prefs.askedNotificationPermission) {
                context.startActivity(
                    Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, context.packageName),
                )
            } else {
                prefs.askedNotificationPermission = true
                launcher.launch(Manifest.permission.POST_NOTIFICATIONS)
            }
        },
        Modifier.testTag("allow-notifications"),
    ) { Text("Allow notifications for the playback controls") }
}

@Composable
private fun NavRow(
    title: String,
    tag: String,
    onClick: () -> Unit,
) {
    Row(Modifier.fillMaxWidth().heightIn(min = 52.dp).clickable(onClick = onClick).testTag(tag), verticalAlignment = Alignment.CenterVertically) {
        Text(title, Modifier.weight(1f))
        Icon(Icons.Filled.ChevronRight, null, tint = Pt.textTertiary)
    }
}

@Composable
fun LabeledSlider(
    title: String,
    value: Float,
    tag: String,
    onChange: (Float) -> Unit,
) {
    Column(Modifier.padding(vertical = 6.dp)) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text(title)
            Text("%.1f×".format(value), color = Pt.textSecondary)
        }
        Slider(value, onChange, valueRange = 0.3f..3f, modifier = Modifier.testTag(tag))
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text("Slow", style = MaterialTheme.typography.bodySmall, color = Pt.textTertiary)
            Text("Fast", style = MaterialTheme.typography.bodySmall, color = Pt.textTertiary)
        }
    }
}

@Composable
private fun MainSettings(
    vm: AppModel,
    setPage: (SettingsPage) -> Unit,
    onClose: () -> Unit,
) {
    val hub by vm.hub.collectAsState()
    val devices by vm.devices.collectAsState()
    val dpad by vm.ui.dpadMode.collectAsState()
    val haptics by vm.ui.haptics.collectAsState()
    val hardwareVolume by vm.ui.hardwareVolume.collectAsState()
    val mediaNotification by vm.ui.mediaNotification.collectAsState()
    val sensitivity by vm.ui.sensitivity.collectAsState()
    val scrollSpeed by vm.ui.scrollSpeed.collectAsState()
    val natural by vm.ui.naturalScroll.collectAsState()
    val shareMode by vm.shareMode.collectAsState()
    val context = LocalContext.current
    var forgetting by remember { mutableStateOf(false) }
    var shareOpen by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) { vm.loadSettings() }

    Group("TV") {
        hub?.let {
            Row2("Name", it.name)
            Row2("Address", "${it.host}:${it.port}")
        }
        devices.forEach { d ->
            Row(Modifier.fillMaxWidth().heightIn(min = 48.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(d.name + if (d.isSelf) " (this phone)" else "")
                    Text(d.platform, style = MaterialTheme.typography.bodySmall, color = Pt.textSecondary)
                }
                if (!d.isSelf) TextButton({ vm.revoke(d.id) }) { Text("Revoke", color = Pt.dangerText) }
            }
        }
        TextButton(
            {
                vm.addingHub.value = true
                onClose()
            },
            Modifier.heightIn(min = 48.dp).testTag("add-hub"),
        ) {
            Icon(Icons.Filled.Add, null, Modifier.size(18.dp))
            Text("  Add another Pi TV")
        }
        TextButton({ forgetting = true }, Modifier.heightIn(min = 48.dp).testTag("forget-hub")) { Text("Forget this hub", color = Pt.dangerText) }
    }

    Group("Layout", "Try them in turn. Long-press the app icon on the home screen to switch without opening Settings.") { LayoutPicker(vm) }

    Group("Remote", "One remote has its own D-pad / Touch / Trackpad switch at the top of the screen.") {
        Column(Modifier.padding(vertical = 8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("D-pad style")
            SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth().testTag("dpad-style")) {
                listOf("buttons" to "Buttons", "swipe" to "Touch surface").forEachIndexed { i, (id, label) ->
                    SegmentedButton(dpad == id, { vm.ui.setDpadMode(id) }, SegmentedButtonDefaults.itemShape(i, 2)) { Text(label) }
                }
            }
        }
        SwitchRow("Haptic feedback", haptics, "haptics-switch") { vm.ui.setHaptics(it) }
        SwitchRow("Phone volume keys control the TV", hardwareVolume, "hardware-volume-switch") { vm.ui.setHardwareVolume(it) }
        SwitchRow("Playback notification", mediaNotification, "media-notification-switch") { vm.ui.setMediaNotification(it) }
        if (mediaNotification) NotificationPermissionButton(vm.ui)
    }

    Group("Trackpad", "Natural scrolling: two fingers moving up move the page up, like on a phone.") {
        LabeledSlider("Pointer speed", sensitivity, "sensitivity-slider") { vm.ui.setSensitivity(it) }
        LabeledSlider("Scroll speed", scrollSpeed, "scroll-speed-slider") { vm.ui.setScrollSpeed(it) }
        SwitchRow("Natural scrolling", natural, "natural-switch") { vm.ui.setNaturalScroll(it) }
    }

    Group("When you share a link") {
        Box {
            Row(Modifier.fillMaxWidth().heightIn(min = 52.dp).clickable { shareOpen = true }.testTag("share-default"), verticalAlignment = Alignment.CenterVertically) {
                Text("Default", Modifier.weight(1f))
                Text(shareLabel(shareMode), color = Pt.accentText)
            }
            DropdownMenu(shareOpen, { shareOpen = false }) {
                listOf<String?>(null, "now", "queue", "browser", "app").forEach { mode ->
                    DropdownMenuItem(text = { Text(shareLabel(mode)) }, onClick = { shareOpen = false; vm.setShareMode(mode) })
                }
            }
        }
    }

    Group("Home screen shortcuts", "Pins a one-tap icon that works without opening the app.") {
        TextButton(
            { if (!LayoutShortcuts.requestPin(context, ActionActivity.ACTION_PLAY_PAUSE)) vm.notice.value = "Your launcher can't pin shortcuts" },
            Modifier.heightIn(min = 48.dp).testTag("pin-playpause"),
        ) { Text("Add Play/Pause to the home screen") }
        TextButton(
            { if (!LayoutShortcuts.requestPin(context, ActionActivity.ACTION_HOME)) vm.notice.value = "Your launcher can't pin shortcuts" },
            Modifier.heightIn(min = 48.dp).testTag("pin-home"),
        ) { Text("Add Pi TV home to the home screen") }
    }

    Group("More") {
        NavRow("TV, audio & mirroring", "nav-tv-audio") { setPage(SettingsPage.TvAudio) }
        NavRow("System & updates", "nav-system") { setPage(SettingsPage.System) }
    }

    if (forgetting) {
        AlertDialog(
            onDismissRequest = { forgetting = false },
            title = { Text("Forget this TV?") },
            text = { Text("You will need to pair this phone again.") },
            confirmButton = {
                TextButton({
                    forgetting = false
                    vm.forget()
                    onClose()
                }) { Text("Forget", color = Pt.dangerText) }
            },
            dismissButton = { TextButton({ forgetting = false }) { Text("Cancel") } },
        )
    }
}

private fun shareLabel(mode: String?) =
    when (mode) {
        "now" -> "Play now"
        "queue" -> "Add to queue"
        "browser" -> "Open in browser"
        "app" -> "YouTube app (YouTube links)"
        else -> "Ask every time"
    }

/** The four layouts as radio cards, each with the same little icon its launcher shortcut uses. */
@Composable
fun LayoutPicker(vm: AppModel) {
    val current by vm.layouts.layout.collectAsState()
    Column(Modifier.padding(vertical = 8.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        RemoteLayout.entries.forEach { layout ->
            val selected = layout == current
            val shape = RoundedCornerShape(16.dp)
            Row(
                Modifier.fillMaxWidth().clip(shape)
                    .background(if (selected) Pt.accentFill.copy(alpha = 0.5f) else Pt.surface)
                    .border(if (selected) 2.dp else 1.dp, if (selected) Pt.accent else Pt.border, shape)
                    .selectable(selected = selected, role = Role.RadioButton, onClick = { vm.layouts.set(layout) })
                    .padding(12.dp)
                    .testTag("layout-${layout.id}"),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(14.dp),
            ) {
                if (layout == RemoteLayout.Classic) {
                    Icon(Icons.Filled.ViewModule, null, Modifier.size(40.dp), tint = Pt.textSecondary)
                } else {
                    Image(painterResource(LayoutShortcuts.iconFor(layout)), null, Modifier.size(40.dp))
                }
                Column(Modifier.weight(1f)) {
                    Text(layout.title, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                    Text(layout.summary, style = MaterialTheme.typography.bodySmall, color = Pt.textSecondary)
                }
                RadioButton(selected, null)
            }
        }
    }
}

@Composable
private fun TvAudioSettings(vm: AppModel) {
    var sinks by remember { mutableStateOf<List<AudioSink>>(emptyList()) }
    val scope = rememberCoroutineScope()
    val link by vm.link.collectAsState()
    LaunchedEffect(link) { if (link == Link.Connected) sinks = vm.loadSinks() }
    Group("Audio output") {
        if (sinks.isEmpty()) Row2("No outputs found", "")
        sinks.forEach { s ->
            Row(
                Modifier.fillMaxWidth().heightIn(min = 52.dp).clickable {
                    scope.launch {
                        vm.setSink(s.id)
                        sinks = vm.loadSinks()
                    }
                },
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(s.name, Modifier.weight(1f))
                if (s.isDefault) Text("✓", color = Pt.accentText)
            }
        }
    }
    BluetoothGroup(vm)
    SoundGroup(vm, sinks)
    TvControlGroup(vm)
    Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(18.dp)).background(Pt.surface).padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        MirroringSection(vm)
    }
}

@Composable
private fun SystemSettings(vm: AppModel) {
    Group("Hub") { SystemStatusRows(vm) }
    Group("Power", "These restart or turn off the Pi, so they need a press and hold.") {
        Column(Modifier.padding(vertical = 8.dp)) { PowerSection(vm) }
    }
    val context = LocalContext.current
    val version = runCatching { context.packageManager.getPackageInfo(context.packageName, 0).versionName }.getOrNull() ?: "?"
    Group("App") { Row2("App version", version) }
}

/** TV control in Settings: HDMI-CEC buttons, or infrared (Android only), or one line saying why there is nothing (FR-CTRL-10). */
@Composable
private fun TvControlGroup(vm: AppModel) {
    val state by vm.hubState.collectAsState()
    val tv = state?.tv
    var setupOpen by remember { mutableStateOf(false) }
    Group("TV") {
        when (vm.tvMethod(tv)) {
            TvControl.Method.CEC -> {
                TextButton({ vm.tv("wake") }, Modifier.heightIn(min = 48.dp)) { Text("TV on") }
                TextButton({ vm.tv("standby") }, Modifier.heightIn(min = 48.dp)) { Text("TV standby") }
                TextButton({ vm.tv("activate_input") }, Modifier.heightIn(min = 48.dp)) { Text("Switch TV to Pi") }
            }
            TvControl.Method.INFRARED -> {
                Text(
                    "This phone controls the TV by infrared. The hub remembers the code set, so other Android phones with an emitter use it too.",
                    style = MaterialTheme.typography.bodySmall,
                    color = Pt.textSecondary,
                )
                TextButton({ setupOpen = true }, Modifier.heightIn(min = 48.dp).testTag("ir-setup")) { Text("Set up infrared control again") }
                TextButton({ vm.clearIr() }, Modifier.heightIn(min = 48.dp).testTag("ir-forget")) { Text("Forget infrared setup", color = Pt.dangerText) }
            }
            TvControl.Method.SETUP ->
                TextButton({ setupOpen = true }, Modifier.heightIn(min = 48.dp).testTag("ir-setup")) { Text("Set up infrared control") }
            TvControl.Method.NONE ->
                if (tv != null) {
                    Text(TvControl.UNAVAILABLE_REASON, style = MaterialTheme.typography.bodySmall, color = Pt.textSecondary, modifier = Modifier.testTag("tv-unavailable"))
                }
        }
    }
    if (setupOpen) IrSetupDialog(vm) { setupOpen = false }
}

/**
 * Infrared setup: starts on the TV's brand, sends the candidate's power key and asks whether the TV reacted. The first "Yes"
 * is saved on the hub; "No" tries the next set. A Pronto hex code can be entered for a TV the table does not cover.
 */
@Composable
private fun IrSetupDialog(
    vm: AppModel,
    onDone: () -> Unit,
) {
    val state by vm.hubState.collectAsState()
    val edid = state?.tv?.brand
    val brand = IrCodeTable.brandForEdid(edid)
    val order = remember(brand) { IrCodeTable.walkOrder(brand) }
    var index by remember { mutableIntStateOf(0) }
    var sent by remember { mutableStateOf(false) }
    var entering by remember { mutableStateOf(false) }
    var code by remember { mutableStateOf("") }
    var message by remember { mutableStateOf<String?>(null) }
    val current = order.getOrNull(index)
    AlertDialog(
        onDismissRequest = onDone,
        title = { Text("Infrared setup") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                if (entering) {
                    Text("Paste the Pronto hex code for the TV's power key.")
                    OutlinedTextField(code, { code = it }, label = { Text("Pronto code") }, modifier = Modifier.testTag("ir-pronto"))
                } else if (current == null) {
                    Text("None of the bundled codes worked. You can enter a Pronto code, or use the TV's own remote.")
                } else {
                    val named = brand ?: edid
                    Text(if (named != null) "The TV says it is a ${state?.tv?.model ?: named}." else "The TV did not say what it is.")
                    Text("Point the phone at the TV and tap Send power. Code ${index + 1} of ${order.size} (${current.brand}).")
                    if (sent) Text("Did the TV turn off?", fontWeight = FontWeight.SemiBold)
                }
                message?.let { Text(it, color = Pt.textSecondary) }
            }
        },
        confirmButton = {
            if (entering) {
                TextButton(
                    {
                        if (IrPlan.from(null, null, mapOf("power" to code)) is IrPlan.Companion.Result.Ready) {
                            vm.saveIrPronto(code.trim())
                            onDone()
                        } else {
                            message = "That is not a valid Pronto code."
                        }
                    },
                    Modifier.testTag("ir-save-pronto"),
                ) { Text("Save") }
            } else if (current != null) {
                if (!sent) {
                    TextButton(
                        {
                            message = if (vm.trySetPower(current)) null else "This phone could not send infrared."
                            sent = message == null
                        },
                        Modifier.testTag("ir-send"),
                    ) { Text("Send power") }
                } else {
                    TextButton(
                        {
                            vm.saveIrSet(current.id)
                            vm.notice.value = "Infrared control is set up"
                            onDone()
                        },
                        Modifier.testTag("ir-yes"),
                    ) { Text("Yes") }
                }
            }
        },
        dismissButton = {
            Row {
                if (!entering && current != null && sent) {
                    TextButton(
                        {
                            sent = false
                            index++
                            message = null
                        },
                        Modifier.testTag("ir-no"),
                    ) { Text("No") }
                }
                TextButton({ entering = !entering; message = null }, Modifier.testTag("ir-enter")) { Text(if (entering) "Back" else "Enter a code") }
                TextButton(onDone) { Text("Cancel") }
            }
        },
    )
}

/** Pairing speakers and headphones from the phone (E16-S05): scan, pair, connect, disconnect, forget. */
@Composable
private fun BluetoothGroup(vm: AppModel) {
    val state by vm.bluetooth.collectAsState()
    val link by vm.link.collectAsState()
    val scope = rememberCoroutineScope()
    var message by remember { mutableStateOf<String?>(null) }
    var forgetting by remember { mutableStateOf<tv.pitv.core.BluetoothDevice?>(null) }
    LaunchedEffect(link) { if (link == Link.Connected) message = vm.bluetoothCall("list") }
    DisposableEffect(Unit) {
        onDispose { if (vm.bluetooth.value?.scanning == true) scope.launch { vm.bluetoothCall("stop_scan") } } // a scan ends with the screen
    }
    Group("Bluetooth", "Put the speaker or headphones in pairing mode, then scan. Some devices need a PIN, which Pi TV cannot enter.") {
        val s = state
        if (s != null && !s.available) {
            Text("No Bluetooth adapter is ready on the Pi.", color = Pt.textSecondary, modifier = Modifier.testTag("bt-unavailable"))
        } else {
            TextButton(
                { scope.launch { message = vm.bluetoothCall(if (s?.scanning == true) "stop_scan" else "scan") } },
                Modifier.heightIn(min = 48.dp).testTag("bt-scan"),
            ) { Text(if (s?.scanning == true) "Stop scanning" else "Scan for speakers") }
            s?.devices?.forEach { d ->
                val working = s.pairing == d.address
                var menu by remember { mutableStateOf(false) }
                Row(Modifier.fillMaxWidth().heightIn(min = 56.dp).testTag("bt-device-${d.address}"), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text(d.name)
                        Text(
                            if (working) "Pairing…" else if (d.connected) "Connected" else if (d.paired) "Paired" else "Not paired",
                            style = MaterialTheme.typography.bodySmall,
                            color = Pt.textSecondary,
                        )
                    }
                    if (working) {
                        androidx.compose.material3.CircularProgressIndicator(Modifier.size(24.dp))
                    } else if (!d.paired) {
                        TextButton({ scope.launch { message = vm.bluetoothCall("pair", d.address) } }, Modifier.testTag("bt-pair-${d.address}")) { Text("Pair") }
                    } else {
                        Box {
                            TextButton({ menu = true }, Modifier.testTag("bt-more-${d.address}")) { Text("Options") }
                            DropdownMenu(menu, { menu = false }) {
                                DropdownMenuItem(
                                    text = { Text(if (d.connected) "Disconnect" else "Connect") },
                                    onClick = {
                                        menu = false
                                        scope.launch { message = vm.bluetoothCall(if (d.connected) "disconnect" else "connect", d.address) }
                                    },
                                )
                                DropdownMenuItem(text = { Text("Forget", color = Pt.dangerText) }, onClick = { menu = false; forgetting = d })
                            }
                        }
                    }
                }
            }
            if (s?.devices.isNullOrEmpty()) Text(if (s?.scanning == true) "Looking… put the speaker in pairing mode." else "No audio devices yet.", color = Pt.textSecondary)
        }
        message?.let { Text(it, color = Pt.dangerText, modifier = Modifier.testTag("bt-message")) }
    }
    forgetting?.let { d ->
        AlertDialog(
            onDismissRequest = { forgetting = null },
            title = { Text("Forget ${d.name}?") },
            text = { Text("It will have to be paired again.") },
            confirmButton = { TextButton({ forgetting = null; scope.launch { message = vm.bluetoothCall("forget", d.address) } }) { Text("Forget", color = Pt.dangerText) } },
            dismissButton = { TextButton({ forgetting = null }) { Text("Cancel") } },
        )
    }
}

/** Volume ceiling, start volume and the audio delay of the current output (E16-S03/S05). */
@Composable
private fun SoundGroup(
    vm: AppModel,
    sinks: List<AudioSink>,
) {
    val settings by vm.audioSettings.collectAsState()
    val hub by vm.hubState.collectAsState()
    val link by vm.link.collectAsState()
    val scope = rememberCoroutineScope()
    val output = sinks.firstOrNull { it.isDefault }?.name ?: hub?.volume?.sink?.name ?: ""
    var ceiling by remember { mutableFloatStateOf(100f) }
    var startOn by remember { mutableStateOf(false) }
    var start by remember { mutableFloatStateOf(30f) }
    var delay by remember { mutableFloatStateOf(0f) }
    LaunchedEffect(link) { if (link == Link.Connected) vm.audioSettingsCall() }
    LaunchedEffect(settings, output) {
        settings?.let {
            ceiling = it.maxVolume.toFloat()
            startOn = it.startVolume != null
            start = (it.startVolume ?: 30).toFloat()
            delay = (it.delayMs[output] ?: 0).toFloat()
        }
    }

    fun set(vararg fields: Pair<String, Any>) {
        scope.launch {
            vm.audioSettingsCall(
                buildJsonObject {
                    put("op", "set")
                    fields.forEach { (k, v) -> if (v is Boolean) put(k, v) else if (v is String) put(k, v) else put(k, (v as Number).toDouble()) }
                },
            )
        }
    }
    Group("Sound", "Bluetooth speakers play a little late. Move the delay until lips and sound match, using the test sound.") {
        Text("Volume ceiling: ${ceiling.toInt()}%")
        Slider(ceiling, { ceiling = it }, Modifier.testTag("sound-ceiling"), valueRange = 30f..150f, steps = 23, onValueChangeFinished = { set("max_volume" to ceiling) })
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Start volume", Modifier.weight(1f))
            androidx.compose.material3.Switch(startOn, { startOn = it; if (it) set("start_volume" to start) else set("clear_start_volume" to true) })
        }
        if (startOn) Slider(start, { start = it }, valueRange = 0f..100f, steps = 19, onValueChangeFinished = { set("start_volume" to start) })
        Text("Audio delay: ${if (delay > 0) "+" else ""}${delay.toInt()} ms")
        Slider(
            delay,
            { delay = it },
            Modifier.testTag("sound-delay"),
            valueRange = -500f..1000f,
            steps = 149,
            onValueChangeFinished = { if (output.isNotEmpty()) set("output" to output, "delay_ms" to delay) },
        )
        TextButton({ scope.launch { vm.audioSettingsCall(buildJsonObject { put("op", "test") }) } }, Modifier.heightIn(min = 48.dp).testTag("sound-test")) { Text("Play a test sound") }
    }
}
