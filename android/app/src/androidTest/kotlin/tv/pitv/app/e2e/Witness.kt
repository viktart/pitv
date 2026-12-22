package tv.pitv.app.e2e

import androidx.test.platform.app.InstrumentationRegistry
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.TimeUnit

/**
 * Client for the witness on the Mac (tools/e2e/run.py, E17): asks what the TV, the hub and the Pi really did.
 * Configured by `am instrument -e pitvWitness … -e pitvWitnessToken …`; [available] is false otherwise.
 */
class Witness {
    private val args = InstrumentationRegistry.getArguments()
    private val base: String? = args.getString("pitvWitness")
    private val token: String? = args.getString("pitvWitnessToken")
    val hubHost: String? = args.getString("pitvHost")
    val hubToken: String? = args.getString("pitvToken")
    val pairing = args.getString("pitvPairing") == "1"
    val available get() = base != null && token != null && hubHost != null && hubToken != null
    private val http = OkHttpClient.Builder().readTimeout(120, TimeUnit.SECONDS).build()
    private val hello by lazy { get("/v1/hello").second }
    val videoUrl get() = hello?.optString("url") ?: "https://www.youtube.com/watch?v=aqz-KE-bpKQ"
    val queueUrl get() = hello?.optString("queue_url") ?: "https://www.youtube.com/watch?v=eRsGyueVLvQ"

    fun get(
        path: String,
        query: Map<String, String> = emptyMap(),
    ): Pair<Int, JSONObject?> {
        val url = (base!! + path).toHttpUrl().newBuilder().apply { query.forEach { (k, v) -> addQueryParameter(k, v) } }.build()
        return exec(Request.Builder().url(url).header("Authorization", "Bearer $token").build())
    }

    fun post(
        path: String,
        body: JSONObject = JSONObject(),
    ): Pair<Int, JSONObject?> {
        val req =
            Request.Builder().url(base!! + path).header("Authorization", "Bearer $token")
                .post(body.toString().toRequestBody("application/json".toMediaType())).build()
        return exec(req)
    }

    private fun exec(req: Request): Pair<Int, JSONObject?> =
        runCatching {
            http.newCall(req).execute().use { r -> r.code to r.body?.string()?.let { runCatching { JSONObject(it) }.getOrNull() } }
        }.getOrElse { 0 to null }

    fun step(
        name: String,
        status: String,
        detail: String = "",
        screenshot: Boolean = false,
    ) {
        post(
            "/v1/step",
            JSONObject().put("platform", "Android").put("name", name).put("status", status).put("detail", detail).put("screenshot", screenshot),
        )
    }

    fun cursor() = get("/v1/cursor").second?.optInt("seq") ?: 0

    fun openProbe(caption: String) = post("/v1/probe", JSONObject().put("op", "open").put("caption", caption)).second?.optBoolean("focused") == true

    /** The matching TV event, or null and a short list of what the TV did see. */
    fun waitTv(
        filters: Map<String, String>,
        since: Int,
        timeoutS: Double = 10.0,
    ): Pair<JSONObject?, String> {
        val (code, body) = get("/v1/wait", filters + mapOf("since" to "$since", "timeout" to "$timeoutS"))
        if (code == 200) return body?.optJSONObject("event") to ""
        val seen = body?.optJSONArray("seen") ?: JSONArray()
        val text =
            (0 until seen.length()).joinToString("; ") { i ->
                val e = seen.getJSONObject(i)
                listOf("kind", "code", "value", "name", "text", "button").mapNotNull { k -> e.opt(k)?.toString() }.joinToString(" ")
            }
        return null to "[$text]"
    }

    fun events(
        since: Int,
        kind: String,
    ): List<JSONObject> {
        val arr = get("/v1/events", mapOf("since" to "$since", "kind" to kind)).second?.optJSONArray("events") ?: return emptyList()
        return (0 until arr.length()).map { arr.getJSONObject(it) }
    }

    fun waitHub(
        path: String,
        cond: Map<String, String>,
        timeoutS: Double = 15.0,
    ): Pair<Boolean, Any?> {
        val (code, body) = get("/v1/hub/wait", cond + mapOf("path" to path, "timeout" to "$timeoutS"))
        return (code == 200) to (body?.opt("value") ?: body?.opt("last"))
    }

    fun hubValue(path: String): Any? = path.split(".").fold(get("/v1/hub/state").second as Any?) { acc, k -> (acc as? JSONObject)?.opt(k) }

    fun hubCmd(
        cmd: String,
        args: JSONObject,
    ) = post("/v1/hub/cmd", JSONObject().put("cmd", cmd).put("args", args)).second

    fun markPlayed() = post("/v1/played")

    /** PipeWire's own view of the default sink: (percent, muted). */
    fun piVolume(): Pair<Int?, Boolean>? = get("/v1/pi/volume").second?.let { (if (it.isNull("percent")) null else it.optInt("percent")) to it.optBoolean("muted") }

    /** The MPRIS PlaybackStatus of a program's media session on the Pi: "Playing", "Paused", "Stopped" or "none". */
    fun piMedia(name: String): String = get("/v1/pi/media", mapOf("name" to name)).second?.optString("status") ?: "none"

    fun piProc(name: String) = get("/v1/pi/proc", mapOf("name" to name)).second?.optBoolean("running") == true

    /** Plays the page-video test page (E13-S11) in Brave on the TV; true once the hub sees its video. */
    fun openPageVideo() = post("/v1/pi/page-video/open").second?.optBoolean("ready") == true

    fun closePageVideo() {
        post("/v1/pi/page-video/close")
    }

    /** The subtitle track the page itself has switched on, as the extension reports it to the hub. */
    fun pageSubtitle(): String? {
        val video = get("/v1/pi/page-video").second?.optJSONObject("video")
        val subtitles = video?.optJSONObject("tracks")?.optJSONArray("subtitles") ?: return null
        return (0 until subtitles.length()).map { subtitles.getJSONObject(it) }.firstOrNull { it.optBoolean("selected") }?.optString("label")
    }

    fun pairingCode() = get("/v1/pi/pairing-code", mapOf("timeout" to "15")).second?.optString("code")?.takeIf { it.length == 6 }

    /** Shows a page with one focused text input in Brave on the TV; true once the page has reported in. */
    fun openBrowserInput() = post("/v1/pi/browser-input/open").second?.optBoolean("ready") == true

    /** True when the input in Brave holds exactly [text] within [timeoutS]; otherwise false and what it held. */
    fun browserInputIs(
        text: String,
        timeoutS: Double = 10.0,
    ): Pair<Boolean, String> {
        val (code, body) = get("/v1/pi/browser-input", mapOf("expect" to text, "timeout" to "$timeoutS"))
        return (code == 200) to (body?.optString("value") ?: "")
    }

    fun clearBrowserInput() = post("/v1/pi/browser-input/clear").second?.optBoolean("cleared") == true

    fun closeBrowserInput() = post("/v1/pi/browser-input/close")

    fun restartHub() = post("/v1/pi/restart-hub").second

    fun revokeSelf() = post("/v1/pi/revoke", JSONObject().put("role", "android"))
}
