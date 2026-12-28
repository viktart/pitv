package tv.pitv.app

import android.app.Application
import android.os.Build
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonObjectBuilder
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import tv.pitv.app.layout.LayoutStore
import tv.pitv.app.layout.LiveTyping
import tv.pitv.app.media.MediaControlService
import tv.pitv.app.media.shouldShowMediaNotification
import tv.pitv.core.ActionFinished
import tv.pitv.core.AudioSettings
import tv.pitv.core.BluetoothState
import tv.pitv.core.ButtonAction
import tv.pitv.core.Compatibility
import tv.pitv.core.ConnectionState
import tv.pitv.core.HubClient
import tv.pitv.core.HubClientException
import tv.pitv.core.HubEvent
import tv.pitv.core.HubHttp
import tv.pitv.core.HubState
import tv.pitv.core.MissingTokenException
import tv.pitv.core.MouseButton
import tv.pitv.core.OkHttpTransport
import tv.pitv.core.PairConfirmRequest
import tv.pitv.core.PairStartRequest
import tv.pitv.core.Pinning
import tv.pitv.core.PitvJson
import tv.pitv.core.PlayMode
import tv.pitv.core.PlayRequest
import tv.pitv.core.PlaybackState
import tv.pitv.core.TrackMenu
import tv.pitv.core.TvControl
import tv.pitv.core.TvIrSet
import tv.pitv.core.TvState
import tv.pitv.core.defaultOkHttp
import tv.pitv.core.ir.IrCodeSet
import tv.pitv.core.ir.IrCodeTable
import tv.pitv.core.ir.IrPlan
import tv.pitv.core.ir.IrTransmitter
import tv.pitv.core.ir.send

/** How the phone is connected to the hub, for the UI. */
enum class Link(val pillText: String) {
    Offline("Offline"),
    Connecting("Reconnecting…"),
    Connected("Connected"),
    Reconnecting("Reconnecting…"),
    Revoked("Offline"),
}

/** An audio output the Pi can play through (`audio_output list`). */
data class AudioSink(val id: String, val name: String, val isDefault: Boolean)

/** Something is loaded in the player (loading, playing or paused), as opposed to idle or errored. */
val PlaybackState?.hasMedia get() = this?.status.let { it == "playing" || it == "paused" || it == "loading" }

val PlaybackState?.isPlaying get() = this != null && status == "playing" && !paused

class AppModel(app: Application) : AndroidViewModel(app) {
    private val store = SecureStore(app)
    val ui = UiPrefs(SharedPrefsKv(app))
    val layouts = LayoutStore.shared(app)
    val hub = MutableStateFlow(store.hub())
    val hubs = MutableStateFlow(store.hubs())
    val addingHub = MutableStateFlow(false)
    val revokedNotice = MutableStateFlow(false)

    /** Set when this app and the hub do not speak the same protocol: the app then shows what to update instead of the remote. */
    val incompatible = MutableStateFlow<Compatibility?>(null)
    val status = MutableStateFlow("")
    val error = MutableStateFlow<String?>(null)

    /** One-line messages for a snackbar (action results, failures). */
    val notice = MutableStateFlow<String?>(null)
    /** True while a pairing request (Connect, Pair) is on its way, so the screen can show progress and ignore a second tap. */
    val pairingBusy = MutableStateFlow(false)
    private val _pairingId = MutableStateFlow<String?>(null)
    val pairingId: StateFlow<String?> = _pairingId
    val apps = MutableStateFlow<List<tv.pitv.core.AppTile>>(emptyList())
    val actions = MutableStateFlow<List<tv.pitv.core.QuickAction>>(emptyList())
    val actionOutput = MutableStateFlow<ActionFinished?>(null)
    val runningActions = MutableStateFlow<Set<String>>(emptySet())
    val shareMode = MutableStateFlow(store.shareMode)

    /** hello snapshot plus the events applied since: foreground, playback, volume, TV and mirroring. */
    val hubState = MutableStateFlow<HubState?>(null)
    val playback: StateFlow<PlaybackState?> = hubState.map { it?.playback }.stateIn(viewModelScope, SharingStarted.Eagerly, null)
    val mirroring: StateFlow<tv.pitv.core.MirroringState?> = hubState.map { it?.mirroring }.stateIn(viewModelScope, SharingStarted.Eagerly, null)
    val link = MutableStateFlow(Link.Offline)

    /** True once the hub has been unreachable long enough that the UI should say so (a normal connect at launch doesn't count). */
    val offlineNotice = MutableStateFlow(false)
    private var noticeJob: Job? = null
    private var typingTail: Job? = null

    var playbackStampMs: Long = System.currentTimeMillis()
        private set

    init {
        // The playback notification lives exactly while connected with something loaded (FR-APP-09). The service ends itself
        // when playback ends; here it is started when that becomes true and stopped when the user switches it off.
        viewModelScope.launch {
            combine(link, playback, ui.mediaNotification) { l, p, enabled -> shouldShowMediaNotification(enabled, l, p) to enabled }
                .distinctUntilChanged()
                .collect { (show, enabled) ->
                    val context = getApplication<Application>()
                    if (show) MediaControlService.start(context) else if (!enabled) MediaControlService.stop(context)
                }
        }
    }

    /** The target of a scrub from the touch surface (E10-S11): the scrubbers follow it. */
    val scrubTarget = MutableStateFlow<Double?>(null)

    /** True while the touch surface scrubs: mpv in front with a seekable video. */
    val touchScrubs: Boolean
        get() = tv.pitv.core.TouchRules.scrubs(hubState.value?.foreground?.app, hubState.value?.playback)

    fun scrub(
        phase: String,
        position: Double? = null,
    ) {
        scrubTarget.value = if (phase == "begin" || phase == "move") position else null
        cmd(
            "playback",
            buildJsonObject {
                put("op", "scrub")
                put(
                    "value",
                    buildJsonObject {
                        put("phase", phase)
                        if (position != null) put("position", position)
                    },
                )
            },
        )
    }

    fun seekTo(seconds: Double) {
        cmd("playback", buildJsonObject { put("op", "seek_to"); put("value", seconds) })
    }

    private fun http(): HubHttp? =
        hub.value?.let { h -> store.token(h.id)?.let { HubHttp(h.httpBase, it, Pinning.pinnedClient(defaultOkHttp(), h.tlsFingerprint)) } }

    /** The picture of the YouTube app's video, which only the hub has (E13-S12). Null when it cannot be had. */
    suspend fun picture(path: String): ByteArray? = runCatching { http()?.picture(path) }.getOrNull()

    fun refreshLists() =
        viewModelScope.launch {
            val h = http() ?: return@launch
            runCatching { apps.value = h.apps(); actions.value = h.actions() }.onFailure { error.value = describe(it) }
        }

    // ---- pointer

    fun movePointer(
        dx: Double,
        dy: Double,
    ) {
        client?.movePointer(dx, dy)
    }

    fun scrollPointer(
        dx: Double,
        dy: Double,
    ) {
        client?.scrollPointer(dx, dy)
    }

    fun click(b: MouseButton = MouseButton.Left) {
        client?.button(b, ButtonAction.Click)
    }

    fun button(
        b: MouseButton,
        a: ButtonAction,
    ) {
        client?.button(b, a)
    }

    // ---- text

    fun typeText(text: String) {
        if (text.isNotEmpty()) cmd("text", buildJsonObject { put("text", text) })
    }

    /** Live typing: Backspaces then text, strictly in order and paced under the hub's 50 commands/s limit. */
    fun typeEdit(edit: LiveTyping.Edit) {
        if (edit.isEmpty) return
        val previous = typingTail
        typingTail =
            viewModelScope.launch {
                previous?.join()
                repeat(edit.backspaces) { i ->
                    runCatching { client?.send("key", buildJsonObject { put("key", "backspace") }) }.getOrNull()
                    if (edit.backspaces > 5 && i < edit.backspaces - 1) delay(22)
                }
                LiveTyping.chunks(edit.text).forEach { part -> runCatching { client?.send("text", buildJsonObject { put("text", part) }) }.getOrNull() }
            }
    }

    // ---- settings data

    val status2 = MutableStateFlow<tv.pitv.core.SystemStatus?>(null)
    val devices = MutableStateFlow<List<tv.pitv.core.PairedDevice>>(emptyList())

    fun loadSettings() =
        viewModelScope.launch {
            val h = http() ?: return@launch
            runCatching { status2.value = h.systemStatus(); devices.value = h.devices() }.onFailure { error.value = describe(it) }
        }

    fun revoke(id: String) =
        viewModelScope.launch {
            runCatching { http()?.revoke(id); devices.value = devices.value.filter { it.id != id } }.onFailure { error.value = describe(it) }
        }

    var mirrorStep by mutableStateOf(0)

    fun mirror(
        op: String,
        host: String? = null,
        port: Int? = null,
        code: String? = null,
    ) {
        cmd("mirror", buildJsonObject { put("op", op); host?.let { put("host", it) }; port?.let { put("port", it) }; code?.let { put("code", it) } })
    }

    fun setAirPlay(on: Boolean) = mirror(if (on) "airplay_enable" else "airplay_disable")

    fun queueRemove(id: String) {
        cmd("queue", buildJsonObject { put("op", "remove"); put("item_id", id) })
    }

    fun queueClear() {
        cmd("queue", buildJsonObject { put("op", "clear") })
    }

    // ---- apps, actions, navigation

    // The hub only sends apps_changed when apps.yaml changes, so the running indicators are refreshed after each launch or
    // close and whenever focus changes (see applyEvent).
    fun launch(id: String) {
        cmd("launch", buildJsonObject { put("app", id) }) { refreshLists() }
    }

    fun closeApp(id: String) {
        cmd("close_app", buildJsonObject { put("app", id) }) { refreshLists() }
    }

    /** Close whatever is in front on the TV. */
    fun closeFront() {
        cmd("close_app", buildJsonObject { }) { refreshLists() }
    }

    fun runAction(a: tv.pitv.core.QuickAction) {
        runningActions.value = runningActions.value + a.id
        cmd("action", buildJsonObject { put("id", a.id); if (a.confirm) put("confirm", true) }) { runningActions.value = runningActions.value - a.id }
    }

    fun nav(to: String) {
        cmd("nav", buildJsonObject { put("to", to) })
    }

    // ---- playback, volume, TV

    fun playback(op: String) {
        cmd("playback", buildJsonObject { put("op", op) })
    }

    fun playback(
        op: String,
        value: Double,
    ) {
        cmd("playback", buildJsonObject { put("op", op); put("value", value) })
    }

    /**
     * A control of the YouTube app's video (E13-S12): "next", "previous", "subtitles", or "speed_step" with "down" or "up".
     * The hub can refuse it: its answer shows.
     */
    fun appControl(
        op: String,
        value: String? = null,
    ) {
        cmd("playback", buildJsonObject { put("op", op); value?.let { put("value", it) } })
    }

    /** Play/pause: the player when media is loaded, else the media key (YouTube in a browser, etc.). */
    fun togglePlayPause() {
        if (playback.value.hasMedia) playback("toggle") else key("playpause", haptic = false)
    }

    fun next() = playback("next")

    fun speed(value: Double) = playback("speed", value)

    /** Choose a subtitle, audio or quality entry ([id] null turns subtitles off). The player may refuse: the hub's answer shows. */
    fun selectTrack(
        kind: TrackMenu.Kind,
        id: String?,
    ) {
        cmd("playback", buildJsonObject { put("op", "select_track"); put("value", buildJsonObject { put("kind", kind.wire); put("id", id) }) })
    }

    /** Full screen for a video in a web page: it covers the browser window, and the window covers the TV. */
    fun setFill(on: Boolean) {
        cmd("playback", buildJsonObject { put("op", "fill"); put("value", on) })
    }

    /** Change some of the subtitle settings (only the fields put in [change]). */
    fun setSubtitleStyle(change: JsonObjectBuilder.() -> Unit) {
        cmd("playback", buildJsonObject { put("op", "subtitle_style"); put("value", buildJsonObject(change)) })
    }

    fun volume(
        op: String,
        value: Int? = null,
    ) {
        cmd("volume", buildJsonObject { put("op", op); value?.let { put("value", it) } })
    }

    fun setVolume(level: Int) = volume("set", level.coerceIn(0, 100))

    /** The TV's power button: HDMI-CEC knows whether it is on, infrared only toggles. */
    fun toggleTv() {
        val state = hubState.value?.tv
        if (tvMethod(state) == TvControl.Method.INFRARED) {
            notice.value = sendIr("power")
        } else {
            tv(if (state?.power == "on") "standby" else "wake")
        }
    }

    fun tv(op: String) {
        cmd("tv", buildJsonObject { put("op", op) })
    }

    // ---- TV by infrared (E10-S12): the choice lives on the hub; each phone caches it so Power works offline

    /** The phone's infrared emitter; replaced by a fake in tests. */
    var irTransmitter: IrTransmitter = ConsumerIrTransmitter(app)

    private var irPlanFor: Pair<TvIrSet, IrPlan>? = null

    private fun cachedIr(): TvIrSet? =
        hub.value?.id?.let { id -> store.irSet(id)?.let { runCatching { PitvJson.decodeFromString(TvIrSet.serializer(), it) }.getOrNull() } }

    private fun cacheIr(ir: TvIrSet?) {
        val id = hub.value?.id ?: return
        store.setIrSet(id, ir?.let { PitvJson.encodeToString(TvIrSet.serializer(), it) })
        irCached.value = ir
    }

    private val irCached = MutableStateFlow<TvIrSet?>(null)

    /** The code set to use: what the hub says, else this phone's copy (hub offline). */
    fun irSet(state: TvState?): TvIrSet? = state?.ir ?: if (state == null) (irCached.value ?: cachedIr()) else null

    fun tvMethod(state: TvState?): TvControl.Method = TvControl.method(state?.cecAvailable, irTransmitter.available, irSet(state) != null)

    /** What a state from the hub means for the cache: a code set is kept, a hub that says there is none clears it. */
    private fun syncIrCache(state: HubState?) {
        val reported = state?.tv ?: return
        if (reported.ir != irCached.value) cacheIr(reported.ir)
    }

    fun irHasInput(ir: TvIrSet?): Boolean =
        ir != null && (IrPlan.from(ir.setId, ir.tableVersion, ir.pronto) as? IrPlan.Companion.Result.Ready)?.plan?.hasInput == true

    /** Sends `power`, `power_on`, `power_off` or `input` by infrared. Returns what the user should be told. */
    fun sendIr(which: String): String {
        val ir = irSet(hubState.value?.tv) ?: return "No infrared setup yet"
        val plan =
            irPlanFor?.takeIf { it.first == ir }?.second
                ?: when (val r = IrPlan.from(ir.setId, ir.tableVersion, ir.pronto)) {
                    is IrPlan.Companion.Result.Ready -> r.plan.also { irPlanFor = ir to it }
                    IrPlan.Companion.Result.UpdateApp -> return "Update the app to use this infrared setup"
                    IrPlan.Companion.Result.Unknown -> return "This infrared setup is not known to this app"
                }
        val pattern = plan.pattern(which) ?: return "This TV's code set has no $which"
        return if (irTransmitter.send(pattern)) "Sent" else "This phone could not send infrared"
    }

    /** Sends one candidate's power key while setup is asking "did the TV react?". */
    fun trySetPower(set: IrCodeSet): Boolean = irTransmitter.send(set.power.encode())

    fun saveIrSet(setId: String) {
        val ir = TvIrSet(setId = setId, tableVersion = IrCodeTable.VERSION)
        cacheIr(ir)
        cmd("tv", buildJsonObject { put("op", "ir_set"); put("set_id", setId); put("table_version", ir.tableVersion!!) })
    }

    fun saveIrPronto(power: String) {
        cacheIr(TvIrSet(pronto = mapOf("power" to power)))
        cmd("tv", buildJsonObject { put("op", "ir_set"); put("pronto", buildJsonObject { put("power", power) }) })
    }

    fun clearIr() {
        cacheIr(null)
        cmd("tv", buildJsonObject { put("op", "ir_clear") })
    }

    fun system(op: String) {
        cmd("system", buildJsonObject { put("op", op); put("confirm", true) })
    }

    suspend fun loadSinks(): List<AudioSink> {
        val ack = runCatching { client?.send("audio_output", buildJsonObject { put("op", "list") }) }.getOrNull() ?: return emptyList()
        val sinks = runCatching { ack.result?.jsonObject?.get("sinks")?.jsonArray }.getOrNull() ?: return emptyList()
        return sinks.mapNotNull { s ->
            val o = s.jsonObject
            val id = o["id"]?.jsonPrimitive?.contentOrNull ?: return@mapNotNull null
            AudioSink(id, o["name"]?.jsonPrimitive?.contentOrNull ?: id, o["default"]?.jsonPrimitive?.booleanOrNull == true)
        }
    }

    // ---- Bluetooth and sound settings (E16)

    /** The last Bluetooth list and sound settings the hub sent; null until this phone has asked. */
    val bluetooth = MutableStateFlow<BluetoothState?>(null)
    val audioSettings = MutableStateFlow<AudioSettings?>(null)

    /** Runs a Bluetooth command and keeps the answer (the new list). Returns a sentence for the user when it failed. */
    suspend fun bluetoothCall(
        op: String,
        address: String? = null,
    ): String? {
        val args =
            buildJsonObject {
                put("op", op)
                if (address != null) put("address", address)
            }
        // Pairing and connecting can take half a minute: the default acknowledgement timeout would cut them short.
        val slow = op == "pair" || op == "connect"
        return try {
            val ack = client?.send("bluetooth", args, if (slow) 60_000L else null) ?: return "Not connected to the TV"
            ack.result?.let { r -> runCatching { PitvJson.decodeFromJsonElement(BluetoothState.serializer(), r) }.getOrNull() }?.let { bluetooth.value = it }
            null
        } catch (e: Exception) {
            if (op != "list") bluetoothCall("list")
            describe(e)
        }
    }

    suspend fun audioSettingsCall(fields: JsonObject = buildJsonObject { put("op", "get") }): String? =
        try {
            val ack = client?.send("audio_settings", fields) ?: return "Not connected to the TV"
            ack.result?.let { r -> runCatching { PitvJson.decodeFromJsonElement(AudioSettings.serializer(), r) }.getOrNull() }?.let { audioSettings.value = it }
            null
        } catch (e: Exception) {
            describe(e)
        }

    suspend fun setSink(id: String) {
        runCatching { client?.send("audio_output", buildJsonObject { put("op", "set"); put("sink_id", id) }) }.getOrNull()
    }

    fun playUrl(
        url: String,
        mode: PlayMode = PlayMode.Auto,
    ) = viewModelScope.launch {
        runCatching { http()?.play(PlayRequest(url = url, mode = mode, source = "app-android")) }.onFailure { fail(it) }
    }

    // ---- plumbing

    private fun cmd(
        name: String,
        args: JsonObject,
        done: () -> Unit = {},
    ) {
        viewModelScope.launch {
            runCatching { client?.send(name, args) }.onFailure { fail(it) }
            done()
        }
    }

    private fun fail(e: Throwable) {
        val message = describe(e)
        error.value = message
        notice.value = message
    }

    val found = MutableStateFlow<List<FoundHub>>(emptyList())
    private var client: HubClient? = null

    private var scanJob: Job? = null

    /** Looks for hubs on the LAN until [stopScan] (the multicast lock is held only while this runs). */
    fun scan() {
        scanJob?.cancel()
        found.value = emptyList()
        scanJob =
            viewModelScope.launch {
                runCatching {
                    discoverHubs(getApplication()).collect { h -> found.value = (found.value.filter { it.id != h.id } + h) }
                }.getOrNull()
            }
    }

    fun stopScan() {
        scanJob?.cancel()
        scanJob = null
    }

    init {
        hub.value?.let { h -> store.token(h.id)?.let { connect(h, it) } }
    }

    private fun describe(e: Throwable) =
        when (e) {
            is HubClientException -> e.body.message
            is MissingTokenException -> "The hub did not send a pairing token. Update the app or the hub."
            else -> "Can't reach the TV. Is it on the same Wi-Fi?"
        }

    fun startPairing(
        host: String,
        port: Int = 8765,
    ) = viewModelScope.launch {
        if (pairingBusy.value) return@launch
        pairingBusy.value = true
        error.value = null
        runCatching {
            var http = HubHttp("http://$host:$port")
            var fingerprint: String? = null
            val info =
                try {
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
            Compatibility.check(info).takeIf { it != Compatibility.Ok }?.let {
                incompatible.value = it
                pairingBusy.value = false
                return@launch
            }
            pendingHub = SavedHub(info.id, info.name, host, port, fingerprint)
            _pairingId.value = http.pairStart(PairStartRequest(Build.MODEL ?: "Android", "android")).pairingId
        }.onFailure { error.value = describe(it) }
        pairingBusy.value = false
    }

    private var pendingHub: SavedHub? = null

    fun confirm(code: String) =
        viewModelScope.launch {
            val h = pendingHub ?: return@launch
            val pid = _pairingId.value ?: return@launch
            if (pairingBusy.value) return@launch
            pairingBusy.value = true
            runCatching {
                val r = HubHttp(h.httpBase, client = Pinning.pinnedClient(defaultOkHttp(), h.tlsFingerprint)).pairConfirm(PairConfirmRequest(pid, code))
                val token = r.requireToken()
                store.saveToken(h.id, token)
                store.saveHub(h)
                hub.value = h
                hubs.value = store.hubs()
                _pairingId.value = null
                addingHub.value = false
                connect(h, token)
            }.onFailure { error.value = describe(it) }
            pairingBusy.value = false
        }

    /** The hub may have been updated since pairing, so it is asked again on every connection. */
    private fun checkCompatibility(h: SavedHub) =
        viewModelScope.launch {
            val info =
                runCatching { HubHttp(h.httpBase, client = Pinning.pinnedClient(defaultOkHttp(), h.tlsFingerprint)).info() }.getOrNull()
                    ?: return@launch // unreachable: the connection state already says so
            val verdict = Compatibility.check(info)
            if (verdict == Compatibility.Ok || hub.value?.id != h.id) return@launch
            client?.stop()
            client = null
            MediaControlService.stop(getApplication())
            linkChanged(Link.Offline)
            incompatible.value = verdict
        }

    /** "Try again" on the update screen. */
    fun retryCompatibility() {
        incompatible.value = null
        reconnect()
    }

    /** "Retry now": drop the connection attempt in progress and start over. */
    fun reconnect() {
        val h = hub.value ?: return
        val token = store.token(h.id) ?: return
        connect(h, token)
    }

    /** Makes another paired hub current and reconnects to it. */
    fun select(h: SavedHub) {
        if (h.id == hub.value?.id) return
        val token = store.token(h.id) ?: return
        incompatible.value = null
        MediaControlService.stop(getApplication())
        store.saveHub(h)
        hub.value = h
        hubState.value = null
        apps.value = emptyList()
        actions.value = emptyList()
        connect(h, token)
    }

    /** Debug builds only (see MainActivity): start paired with a fake hub, with no pairing step. */
    fun useTestHub(
        host: String,
        port: Int,
        token: String,
    ) {
        val h = SavedHub("uitest-hub", "UITest Hub", host, port)
        store.saveToken(h.id, token)
        store.saveHub(h)
        hub.value = h
        hubs.value = store.hubs()
        connect(h, token)
    }

    private fun linkChanged(l: Link) {
        link.value = l
        if (l == Link.Connected || l == Link.Revoked || l == Link.Offline) {
            noticeJob?.cancel()
            noticeJob = null
            offlineNotice.value = false
        } else if (noticeJob == null && !offlineNotice.value) {
            // The client flips between connecting and reconnecting every few hundred ms while the hub is down, so the
            // notice is timed from the first non-connected state, not restarted by each flip.
            noticeJob =
                viewModelScope.launch {
                    delay(1_200)
                    offlineNotice.value = true
                    noticeJob = null
                }
        }
    }

    private fun applyEvent(e: HubEvent) {
        val s = hubState.value
        when (e) {
            is HubEvent.Playback -> {
                playbackStampMs = System.currentTimeMillis()
                hubState.value = s?.copy(playback = e.state)
            }
            is HubEvent.Volume -> hubState.value = s?.copy(volume = e.state)
            is HubEvent.ForegroundChanged -> {
                hubState.value = s?.copy(foreground = e.state)
                refreshLists()
            }
            is HubEvent.Tv -> {
                hubState.value = s?.copy(tv = e.state)
                syncIrCache(hubState.value)
            }
            is HubEvent.Mirroring -> hubState.value = s?.copy(mirroring = e.state)
            is HubEvent.Bluetooth -> bluetooth.value = e.state
            is HubEvent.AudioSettingsChanged -> audioSettings.value = e.state
            is HubEvent.AppsChanged, is HubEvent.ActionsChanged -> refreshLists()
            is HubEvent.ToastShown -> notice.value = e.value.message
            is HubEvent.ActionRunFinished -> {
                val f = e.value
                runningActions.value = runningActions.value - f.id
                val a = actions.value.firstOrNull { it.id == f.id }
                if (a?.output == "sheet") {
                    actionOutput.value = f
                } else if (a?.output == "toast") {
                    notice.value = a.title + if (f.exitCode == 0) ": done" else ": failed"
                }
            }
            else -> Unit
        }
    }

    private fun connect(
        h: SavedHub,
        token: String,
    ) {
        client?.stop()
        linkChanged(Link.Connecting)
        checkCompatibility(h)
        client =
            HubClient(viewModelScope, OkHttpTransport(Pinning.pinnedClient(defaultOkHttp(), h.tlsFingerprint)), h.wsUrl, token).also { c ->
                c.start()
                viewModelScope.launch { c.events.collect { applyEvent(it) } }
                viewModelScope.launch {
                    c.state.collect {
                        if (it is ConnectionState.Connected) {
                            checkCompatibility(h)
                            playbackStampMs = System.currentTimeMillis()
                            hubState.value = it.hello.state
                            syncIrCache(it.hello.state)
                            refreshLists()
                        }
                        status.value =
                            when (it) {
                                is ConnectionState.Connected -> "Connected to ${it.hello.hub.name}"
                                ConnectionState.Connecting -> "Connecting…"
                                ConnectionState.Disconnected -> "Reconnecting…"
                                ConnectionState.Unauthorized -> "Re-pair needed"
                            }
                        linkChanged(
                            when (it) {
                                is ConnectionState.Connected -> Link.Connected
                                ConnectionState.Connecting -> Link.Connecting
                                ConnectionState.Disconnected -> Link.Reconnecting
                                ConnectionState.Unauthorized -> Link.Revoked
                            },
                        )
                        if (it == ConnectionState.Unauthorized) {
                            store.forget()
                            hub.value = null
                            hubs.value = store.hubs()
                            hubState.value = null
                            revokedNotice.value = true
                        }
                    }
                }
            }
    }

    fun resetShareMode() = setShareMode(null)

    fun setShareMode(mode: String?) {
        store.shareMode = mode
        shareMode.value = mode
    }

    /** Sends a key by its hub name (`up`, `ok`, `back`, `backspace`, `playpause`, ...). */
    fun key(
        name: String,
        haptic: Boolean = true,
    ) {
        if (haptic && ui.haptics.value) {
            getApplication<Application>().getSystemService(android.os.Vibrator::class.java)
                ?.vibrate(android.os.VibrationEffect.createPredefined(android.os.VibrationEffect.EFFECT_CLICK))
        }
        cmd("key", buildJsonObject { put("key", name) })
    }

    /** Sends a shortcut such as `ctrl+l`. */
    fun combo(combo: String) {
        cmd("key", buildJsonObject { put("combo", combo) })
    }

    fun forget() {
        incompatible.value = null
        MediaControlService.stop(getApplication())
        client?.stop()
        store.forget()
        hub.value = null
        hubs.value = store.hubs()
        hubState.value = null
        status.value = ""
        linkChanged(Link.Offline)
    }

    override fun onCleared() {
        client?.stop()
    }
}
