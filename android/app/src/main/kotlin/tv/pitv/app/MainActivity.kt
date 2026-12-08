package tv.pitv.app

import android.app.Application
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.compose.viewModel
import android.os.Build
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import tv.pitv.core.ConnectionState
import tv.pitv.core.HubClient
import tv.pitv.core.Pinning
import tv.pitv.core.defaultOkHttp
import tv.pitv.core.HubClientException
import tv.pitv.core.HubHttp
import tv.pitv.core.OkHttpTransport
import tv.pitv.core.PairConfirmRequest
import tv.pitv.core.PairStartRequest

class AppModel(app: Application) : AndroidViewModel(app) {
    private val store = SecureStore(app)
    val hub = MutableStateFlow(store.hub())
    val status = MutableStateFlow("")
    val error = MutableStateFlow<String?>(null)
    private val _pairingId = MutableStateFlow<String?>(null)
    val pairingId: StateFlow<String?> = _pairingId
    val apps = MutableStateFlow<List<tv.pitv.core.AppTile>>(emptyList())
    val actions = MutableStateFlow<List<tv.pitv.core.QuickAction>>(emptyList())
    val playback = MutableStateFlow<tv.pitv.core.PlaybackState?>(null)
    var playbackStampMs: Long = System.currentTimeMillis()
        private set

    fun seekTo(seconds: Double) { cmd("playback", buildJsonObject { put("op", "seek_to"); put("value", seconds) }) }

    private fun http(): HubHttp? = hub.value?.let { h -> store.token(h.id)?.let { HubHttp(h.httpBase, it, Pinning.pinnedClient(defaultOkHttp(), h.tlsFingerprint)) } }

    fun refreshLists() = viewModelScope.launch {
        val h = http() ?: return@launch
        runCatching { apps.value = h.apps(); actions.value = h.actions() }.onFailure { error.value = describe(it) }
    }

    fun movePointer(dx: Double, dy: Double) { client?.movePointer(dx, dy) }
    fun scrollPointer(dx: Double, dy: Double) { client?.scrollPointer(dx, dy) }
    fun click(b: tv.pitv.core.MouseButton = tv.pitv.core.MouseButton.Left) { client?.button(b, tv.pitv.core.ButtonAction.Click) }
    fun typeText(text: String) { if (text.isNotEmpty()) cmd("text", buildJsonObject { put("text", text) }) }

    val status2 = MutableStateFlow<tv.pitv.core.SystemStatus?>(null)
    val devices = MutableStateFlow<List<tv.pitv.core.PairedDevice>>(emptyList())

    fun loadSettings() = viewModelScope.launch {
        val h = http() ?: return@launch
        runCatching { status2.value = h.systemStatus(); devices.value = h.devices() }.onFailure { error.value = describe(it) }
    }

    fun revoke(id: String) = viewModelScope.launch {
        runCatching { http()?.revoke(id); devices.value = devices.value.filter { it.id != id } }.onFailure { error.value = describe(it) }
    }

    val mirroring = MutableStateFlow<tv.pitv.core.MirroringState?>(null)
    var mirrorStep by mutableStateOf(0)

    fun mirror(op: String, host: String? = null, port: Int? = null, code: String? = null) {
        cmd("mirror", buildJsonObject { put("op", op); host?.let { put("host", it) }; port?.let { put("port", it) }; code?.let { put("code", it) } })
    }

    fun queueRemove(id: String) { cmd("queue", buildJsonObject { put("op", "remove"); put("item_id", id) }) }
    fun queueClear() { cmd("queue", buildJsonObject { put("op", "clear") }) }

    fun launch(id: String) { cmd("launch", buildJsonObject { put("app", id) }) }
    fun runAction(a: tv.pitv.core.QuickAction) { cmd("action", buildJsonObject { put("id", a.id); if (a.confirm) put("confirm", true) }) }
    fun nav(to: String) { cmd("nav", buildJsonObject { put("to", to) }) }

    fun playback(op: String) { cmd("playback", buildJsonObject { put("op", op) }) }
    fun volume(op: String, value: Int? = null) { cmd("volume", buildJsonObject { put("op", op); value?.let { put("value", it) } }) }
    fun playUrl(url: String) = viewModelScope.launch {
        runCatching { http()?.play(tv.pitv.core.PlayRequest(url = url, mode = tv.pitv.core.PlayMode.Auto, source = "app-android")) }.onFailure { error.value = describe(it) }
    }

    private fun cmd(name: String, args: kotlinx.serialization.json.JsonObject) {
        viewModelScope.launch { runCatching { client?.send(name, args) }.onFailure { error.value = describe(it) } }
    }

    val found = MutableStateFlow<List<FoundHub>>(emptyList())
    private var client: HubClient? = null

    fun scan() = viewModelScope.launch {
        found.value = emptyList()
        runCatching {
            discoverHubs(getApplication()).collect { h -> found.value = (found.value.filter { it.id != h.id } + h) }
        }
    }

    init { hub.value?.let { h -> store.token(h.id)?.let { connect(h, it) } } }

    private fun describe(e: Throwable) = if (e is HubClientException) e.body.message else "Can't reach the TV. Is it on the same Wi-Fi?"

    fun startPairing(host: String, port: Int = 8765) = viewModelScope.launch {
        error.value = null
        runCatching {
            var http = HubHttp("http://$host:$port")
            var fingerprint: String? = null
            val info = try {
                http.info()
            } catch (e: HubClientException) {
                throw e
            } catch (_: Exception) {
                // A hub with hub.tls enabled does not answer plain http: probe it with trust-on-first-use and pin what it presents.
                val (probed, presented) = Pinning.probe(host, port)
                fingerprint = presented
                http = HubHttp("https://$host:$port", client = Pinning.pinnedClient(defaultOkHttp(), presented))
                probed
            }
            pendingHub = SavedHub(info.id, info.name, host, port, fingerprint)
            _pairingId.value = http.pairStart(PairStartRequest(Build.MODEL ?: "Android", "android")).pairingId
        }.onFailure { error.value = describe(it) }
    }

    private var pendingHub: SavedHub? = null

    fun confirm(code: String) = viewModelScope.launch {
        val h = pendingHub ?: return@launch
        val pid = _pairingId.value ?: return@launch
        runCatching {
            val r = HubHttp(h.httpBase, client = Pinning.pinnedClient(defaultOkHttp(), h.tlsFingerprint)).pairConfirm(PairConfirmRequest(pid, code))
            store.saveToken(h.id, r.token); store.saveHub(h)
            hub.value = h; _pairingId.value = null
            connect(h, r.token)
        }.onFailure { error.value = describe(it) }
    }

    private fun connect(h: SavedHub, token: String) {
        client?.stop()
        client = HubClient(viewModelScope, OkHttpTransport(Pinning.pinnedClient(defaultOkHttp(), h.tlsFingerprint)), h.wsUrl, token).also { c ->
            c.start()
            viewModelScope.launch {
                c.events.collect { e ->
                    when (e) {
                        is tv.pitv.core.HubEvent.Playback -> { playbackStampMs = System.currentTimeMillis(); playback.value = e.state }
                        is tv.pitv.core.HubEvent.Mirroring -> mirroring.value = e.state
                        is tv.pitv.core.HubEvent.AppsChanged, is tv.pitv.core.HubEvent.ActionsChanged -> refreshLists()
                        else -> Unit
                    }
                }
            }
            viewModelScope.launch {
                c.state.collect {
                    if (it is ConnectionState.Connected) { playback.value = it.hello.state.playback; mirroring.value = it.hello.state.mirroring; refreshLists() }
                    status.value = when (it) {
                        is ConnectionState.Connected -> "Connected to ${it.hello.hub.name}"
                        ConnectionState.Connecting -> "Connecting…"
                        ConnectionState.Disconnected -> "Reconnecting…"
                        ConnectionState.Unauthorized -> "Re-pair needed"
                    }
                    if (it == ConnectionState.Unauthorized) { store.forget(); hub.value = null }
                }
            }
        }
    }

    fun resetShareMode() { store.shareMode = null }

    fun key(name: String) {
        if (store.haptics) getApplication<Application>().getSystemService(android.os.Vibrator::class.java)?.vibrate(android.os.VibrationEffect.createPredefined(android.os.VibrationEffect.EFFECT_CLICK))
 viewModelScope.launch { runCatching { client?.send("key", buildJsonObject { put("name", name) }) }.onFailure { error.value = describe(it) } } }

    fun forget() { client?.stop(); store.forget(); hub.value = null; status.value = "" }

    override fun onCleared() { client?.stop() }
}

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { MaterialTheme(colorScheme = darkColorScheme()) { Root() } }
    }
}

@Composable
fun Root(vm: AppModel = viewModel()) {
    val hub by vm.hub.collectAsState()
    if (hub == null) PairScreen(vm) else RemoteScreen(vm)
}

@Composable
fun PairScreen(vm: AppModel) {
    val pairing by vm.pairingId.collectAsState()
    val found by vm.found.collectAsState()
    val error by vm.error.collectAsState()
    var host by remember { mutableStateOf("pitv.local") }
    var code by remember { mutableStateOf("") }
    Column(Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Pair with your Pi TV", style = MaterialTheme.typography.headlineSmall)
        if (pairing == null) {
            OutlinedTextField(host, { host = it }, label = { Text("Hub address") }, singleLine = true)
            Button({ vm.startPairing(host.trim()) }, Modifier.heightIn(min = 48.dp)) { Text("Connect") }
        } else {
            Text("Enter the code shown on the TV")
            OutlinedTextField(code, { code = it.filter(Char::isDigit).take(8) }, label = { Text("Code") }, singleLine = true)
            Button({ vm.confirm(code) }, Modifier.heightIn(min = 48.dp)) { Text("Pair") }
        }
        error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
    }
}

@Composable
fun RemoteScreen(vm: AppModel) {
    var tab by remember { mutableStateOf(0) }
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
        Column(Modifier.fillMaxSize().padding(pad).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text(status, style = MaterialTheme.typography.titleMedium)
            error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            when (tab) {
                0 -> DPad(vm)
                1 -> Trackpad(vm)
                2 -> AppsList(vm)
                3 -> ActionsList(vm)
                else -> SettingsTab(vm)
            }
        }
    }
}

@Composable
fun DPad(vm: AppModel) {
    val pb by vm.playback.collectAsState()
    var url by remember { mutableStateOf("") }
    val btn = Modifier.heightIn(min = 56.dp)
    pb?.item?.let { Text(it.title ?: it.url, style = MaterialTheme.typography.bodyLarge) }
    pb?.let { p -> ScrubBar(vm, p) }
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
        Button({ vm.scrollPointer(0.0, -3.0) }, Modifier.heightIn(min = 48.dp)) { Text("Scroll up") }
        Button({ vm.scrollPointer(0.0, 3.0) }, Modifier.heightIn(min = 48.dp)) { Text("Scroll down") }
        Button({ vm.click(tv.pitv.core.MouseButton.Right) }, Modifier.heightIn(min = 48.dp)) { Text("Right click") }
    }
    OutlinedTextField(text, { text = it }, label = { Text("Type on the TV") }, singleLine = true)
    Button({ vm.typeText(text); text = "" }, Modifier.heightIn(min = 48.dp)) { Text("Send text") }
}

@Composable
fun SettingsTab(vm: AppModel) {
    val st by vm.status2.collectAsState()
    val devices by vm.devices.collectAsState()
    LaunchedEffect(Unit) { vm.loadSettings() }
    st?.let {
        Text("Hub ${it.hubVersion}, up ${it.uptimeS / 3600} h")
        it.cpuTempC?.let { t -> Text("CPU ${t.toInt()} °C") }
        it.mem?.let { m -> Text("Memory ${m.usedMb} / ${m.totalMb} MB") }
        it.versions?.ytDlp?.let { v -> Text("yt-dlp $v") }
    }
    Text("Paired devices", style = MaterialTheme.typography.titleSmall)
    devices.forEach { d ->
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(d.name + if (d.isSelf) " (this phone)" else "", Modifier.weight(1f))
            if (!d.isSelf) TextButton({ vm.revoke(d.id) }) { Text("Revoke") }
        }
    }
    MirroringSection(vm)
    TextButton({ vm.resetShareMode() }) { Text("Ask every time when sharing") }
    TextButton({ vm.forget() }) { Text("Forget this hub") }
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
    androidx.compose.material3.Slider(
        value = scrub ?: shown.toFloat(),
        onValueChange = { scrub = it },
        onValueChangeFinished = { scrub?.let { vm.seekTo(it.toDouble()) }; scrub = null },
        valueRange = 0f..duration.toFloat(),
    )
    Text(formatTime(scrub?.toDouble() ?: shown) + " / " + formatTime(duration), style = MaterialTheme.typography.bodySmall)
}

fun estimatePosition(reported: Double?, stampMs: Long, nowMs: Long, speed: Double, playing: Boolean, duration: Double?): Double {
    val base = reported ?: 0.0
    if (!playing) return base
    val p = base + maxOf(0L, nowMs - stampMs) / 1000.0 * speed
    return if (duration != null) minOf(p, duration) else p
}

fun formatTime(seconds: Double): String {
    val t = maxOf(0, seconds.toInt())
    return if (t >= 3600) "%d:%02d:%02d".format(t / 3600, t % 3600 / 60, t % 60) else "%d:%02d".format(t / 60, t % 60)
}

@Composable
fun MirroringSection(vm: AppModel) {
    val mir by vm.mirroring.collectAsState()
    MirroringContent(mir, vm.mirrorStep, { vm.mirrorStep = it }) { op, port, code -> vm.mirror(op, port = port, code = code) }
}

/** Stateless so it can be tested without a ViewModel. */
@Composable
fun MirroringContent(mir: tv.pitv.core.MirroringState?, step: Int, setStep: (Int) -> Unit, mirror: (op: String, port: Int?, code: String?) -> Unit) {
    var port by remember { mutableStateOf("") }
    var code by remember { mutableStateOf("") }
    Text("Mirroring", style = MaterialTheme.typography.titleSmall)
    Row(verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
        Text("AirPlay receiver", Modifier.weight(1f))
        androidx.compose.material3.Switch(mir?.airplay?.enabled == true, { mirror(if (it) "airplay_enable" else "airplay_disable", null, null) })
    }
    Text("Apps with copy protection (Netflix and similar) show black when mirrored.", style = MaterialTheme.typography.bodySmall)
    Text("Mirror this phone (Android 11+)", style = MaterialTheme.typography.titleSmall)
    when (step) {
        0 -> {
            Text("1. Settings → About phone → tap Build number 7 times to enable Developer options.\n2. Developer options → turn on Wireless debugging.")
            Button({ setStep(1) }) { Text("Next") }
        }
        1 -> {
            Text("Wireless debugging → Pair device with pairing code. Enter the port and code it shows.")
            OutlinedTextField(port, { port = it.filter(Char::isDigit) }, label = { Text("Pairing port") }, singleLine = true)
            OutlinedTextField(code, { code = it.filter(Char::isDigit) }, label = { Text("Pairing code") }, singleLine = true)
            Button({ mirror("android_pair", port.toIntOrNull(), code); setStep(2) }) { Text("Pair") }
        }
        else -> {
            Text(if (mir?.android?.active == true) "Mirroring to the TV." else "Paired. Start mirroring (the TV connects over Wi-Fi).")
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button({ mirror("android_start", null, null) }) { Text("Start") }
                Button({ mirror("android_stop", null, null) }) { Text("Stop") }
                TextButton({ setStep(0) }) { Text("Start over") }
            }
        }
    }
}
