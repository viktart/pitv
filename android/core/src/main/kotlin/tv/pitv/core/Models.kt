package tv.pitv.core

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement

/** Shared JSON config: unknown fields are ignored (forward compatible), nulls are omitted. */
val PitvJson =
    Json {
        ignoreUnknownKeys = true
        explicitNulls = false
        encodeDefaults = true
    }

@Serializable
data class HubInfo(
    val id: String,
    val name: String,
    val api: Int,
    val version: String,
    @SerialName("min_client_api") val minClientApi: Int,
    val tls: Boolean,
    @SerialName("tls_fingerprint") val tlsFingerprint: String? = null,
    val push: PushInfo? = null,
)

/** Whether the hub sends Apple push for the iPhone lock-screen card (E10-S14). Android does not use it. */
@Serializable
data class PushInfo(val enabled: Boolean = false)

@Serializable
data class HubRef(val id: String, val name: String, val api: Int, val version: String? = null)

@Serializable
data class PairStartRequest(
    @SerialName("device_name") val deviceName: String,
    val platform: String,
    @SerialName("client_api") val clientApi: Int? = 1,
)

@Serializable
data class PairStartResponse(
    @SerialName("pairing_id") val pairingId: String,
    @SerialName("expires_in") val expiresIn: Int,
    @SerialName("code_length") val codeLength: Int,
)

@Serializable
data class PairConfirmRequest(
    @SerialName("pairing_id") val pairingId: String,
    val code: String,
    /** Browsers ask for "cookie" (the hub keeps the token in an HttpOnly cookie). The native apps leave it null. */
    val session: String? = null,
)

/** The hub answered a native pairing without a token (it handed out a cookie session instead). */
class MissingTokenException : Exception("The hub did not send a pairing token")

@Serializable
data class PairConfirmResponse(
    @SerialName("device_id") val deviceId: String,
    /** Absent when the hub put the token in a session cookie (web clients). A native app needs it: see [requireToken]. */
    val token: String? = null,
    val hub: HubRef,
) {
    /** The token a native app must store; a missing or empty one is an error. */
    fun requireToken(): String = token?.takeIf { it.isNotEmpty() } ?: throw MissingTokenException()
}

@Serializable
enum class PlayMode {
    @SerialName("auto")
    Auto,

    @SerialName("now")
    Now,

    @SerialName("queue")
    Queue,

    @SerialName("browser")
    Browser,

    /** Open the link in an app on the Pi, e.g. the YouTube app (ADR-022). Ask [HubHttp.playOptions] before offering it: older hubs refuse it. */
    @SerialName("app")
    App,
}

@Serializable
data class PlayRequest(
    val url: String,
    val mode: PlayMode? = null,
    val sponsorblock: Boolean? = null,
    val start: Double? = null,
    val source: String? = null,
    /** With [PlayMode.App]: an `apps.yaml` id. null = the first installed app that opens the link. */
    val app: String? = null,
)

@Serializable
data class PlayResponse(
    val result: String,
    @SerialName("item_id") val itemId: String? = null,
    @SerialName("normalized_url") val normalizedUrl: String? = null,
    /** The `apps.yaml` id that opened the link, with result `opened_in_app`. */
    val app: String? = null,
)

/** One choice from `GET /api/v1/play/options`. [mode] stays a string: a newer hub may name a mode this app does not know. */
@Serializable
data class PlayOption(val mode: String, val app: String? = null, val title: String? = null)

@Serializable
data class PlayOptions(
    @SerialName("normalized_url") val normalizedUrl: String,
    val kind: String,
    val options: List<PlayOption>,
)

@Serializable
data class AppTile(val id: String, val title: String, val icon: String, val kind: String, val running: Boolean)

@Serializable
data class AppsResponse(val apps: List<AppTile>)

@Serializable
data class QuickAction(
    val id: String,
    val title: String,
    val icon: String,
    val confirm: Boolean,
    val output: String,
    val group: String? = null,
)

@Serializable
data class ActionsResponse(val actions: List<QuickAction>)

@Serializable
data class PairedDevice(
    val id: String,
    val name: String,
    val platform: String,
    @SerialName("paired_at") val pairedAt: Long,
    @SerialName("last_seen") val lastSeen: Long? = null,
    @SerialName("is_self") val isSelf: Boolean,
)

@Serializable
data class BluetoothDevice(
    val address: String,
    val name: String,
    val audio: Boolean = true,
    val paired: Boolean = false,
    val connected: Boolean = false,
    val trusted: Boolean = false,
)

@Serializable
data class BluetoothState(
    val available: Boolean = false,
    val scanning: Boolean = false,
    val pairing: String? = null,
    val devices: List<BluetoothDevice> = emptyList(),
)

/** What phones can tune about the sound (E16-S03). Per-output values are keyed by the output's name. */
@Serializable
data class AudioSettings(
    @SerialName("start_volume") val startVolume: Int? = null,
    @SerialName("max_volume") val maxVolume: Int = 100,
    @SerialName("delay_ms") val delayMs: Map<String, Int> = emptyMap(),
    val volumes: Map<String, Int> = emptyMap(),
)

@Serializable
data class DevicesResponse(val devices: List<PairedDevice>)

@Serializable
data class SystemStatus(
    @SerialName("hub_version") val hubVersion: String,
    @SerialName("uptime_s") val uptimeS: Long,
    val ips: List<String> = emptyList(),
    val wifi: Wifi? = null,
    @SerialName("cpu_temp_c") val cpuTempC: Double? = null,
    val load: List<Double> = emptyList(),
    val mem: Mem? = null,
    val disk: Disk? = null,
    val throttled: String? = null,
    val versions: Versions? = null,
    val display: Display? = null,
) {
    @Serializable data class Wifi(
        val ssid: String? = null,
        @SerialName("signal_dbm") val signalDbm: Int? = null,
    )

    @Serializable data class Mem(
        @SerialName("total_mb") val totalMb: Int,
        @SerialName("used_mb") val usedMb: Int,
    )

    @Serializable data class Disk(
        @SerialName("free_gb") val freeGb: Double,
    )

    @Serializable data class Versions(
        val mpv: String? = null,
        @SerialName("yt_dlp") val ytDlp: String? = null,
        val deno: String? = null,
    )

    @Serializable data class Display(val mode: String? = null)
}

@Serializable
data class ApiErrorBody(val code: String, val message: String, val details: JsonElement? = null)

@Serializable
data class ApiErrorEnvelope(val error: ApiErrorBody)

// ---- state (hello snapshot and events)

@Serializable
data class Foreground(
    val app: String,
    @SerialName("app_id") val appId: String,
)

@Serializable
data class PlaybackItem(
    val id: String,
    val url: String,
    val title: String? = null,
    val thumbnail: String? = null,
    val source: String? = null,
)

@Serializable
data class PlaybackError(val code: String, val message: String)

/** One entry of a Subtitles, Audio, Quality, Season or Episode menu (E13-S11, ADR-023). [id] is opaque: it goes back in `select_track`. */
@Serializable
data class Track(
    val id: String,
    val label: String,
    val lang: String? = null,
    val selected: Boolean = false,
)

/** Null for a kind: the player cannot tell or cannot switch it, and the menu is hidden. */
@Serializable
data class Tracks(
    val subtitles: List<Track>? = null,
    val audio: List<Track>? = null,
    val quality: List<Track>? = null,
    /** The menus of a series in a web page. */
    val season: List<Track>? = null,
    val episode: List<Track>? = null,
)

/** How subtitles look and when they show (E13-S11). Absent when the video has no subtitles. */
@Serializable
data class SubtitleStyle(
    val size: Int = 100,
    val lift: Int = 0,
    /** "default" (the player's own), "on" or "off". */
    val background: String = "default",
    val yellow: Boolean = false,
    val delay: Double = 0.0,
) {
    /** The next value of a step button, inside what the hub accepts. */
    fun steppedSize(steps: Int) = (size + 25 * steps).coerceIn(50, 250)

    fun steppedLift(steps: Int) = (lift + steps).coerceIn(0, 10)

    fun steppedDelay(steps: Int) = (kotlin.math.round((delay + 0.5 * steps) * 10) / 10).coerceIn(-60.0, 60.0)

    val delayText get() = if (delay == 0.0) "0 s" else String.format(java.util.Locale.ROOT, "%+.1f s", delay)
}

/** Where a page video lives (`player == "page"` only). */
@Serializable
data class PageInfo(
    val origin: String,
    @SerialName("top_host") val topHost: String,
    val fill: Boolean = false,
    val adapter: String? = null,
)

/** The video of an app such as the YouTube TV app (`player == "app"` only; E13-S12, ADR-024). */
@Serializable
data class AppPlayerInfo(
    /** An apps.yaml id. */
    val app: String,
    /** The channel. */
    val artist: String? = null,
    /** The controls that work ("seek", "next", "previous", "subtitles", "speed_step"); names not known are ignored. */
    val controls: List<String> = emptyList(),
) {
    fun offers(control: String) = control in controls
}

@Serializable
data class PlaybackState(
    val status: String,
    val item: PlaybackItem? = null,
    val position: Double? = null,
    val duration: Double? = null,
    val paused: Boolean = false,
    val speed: Double = 1.0,
    val live: Boolean = false,
    val queue: List<PlaybackItem> = emptyList(),
    val error: PlaybackError? = null,
    @SerialName("resume_from") val resumeFrom: Double? = null,
    /**
     * "mpv", "page" (a video in a web page, controlled through the browser extension) or "app" (the video of the YouTube app in
     * front); absent from an older hub means mpv.
     */
    val player: String? = null,
    val tracks: Tracks? = null,
    val page: PageInfo? = null,
    @SerialName("subtitle_style") val subtitleStyle: SubtitleStyle? = null,
    @SerialName("app_player") val appPlayer: AppPlayerInfo? = null,
) {
    val isPage get() = player == "page"
    val isApp get() = player == "app"
}

@Serializable
data class SinkRef(val id: String, val name: String)

@Serializable
data class VolumeState(val level: Int, val muted: Boolean, val sink: SinkRef? = null)

@Serializable
data class TvIrSet(
    @SerialName("set_id") val setId: String? = null,
    @SerialName("table_version") val tableVersion: Int? = null,
    val pronto: Map<String, String>? = null,
)

@Serializable
data class TvState(
    val power: String,
    @SerialName("active_source") val activeSource: Boolean,
    @SerialName("cec_available") val cecAvailable: Boolean,
    val brand: String? = null,
    val model: String? = null,
    val ir: TvIrSet? = null,
)

@Serializable
data class MirroringState(val airplay: Airplay, val android: Android) {
    @Serializable data class Airplay(val enabled: Boolean, val active: Boolean, val client: String? = null)

    @Serializable data class Android(val active: Boolean, val device: String? = null)
}

@Serializable
data class HubState(
    val foreground: Foreground,
    val playback: PlaybackState,
    val volume: VolumeState,
    val tv: TvState,
    val mirroring: MirroringState,
    @SerialName("apps_version") val appsVersion: Int,
    @SerialName("actions_version") val actionsVersion: Int,
)
