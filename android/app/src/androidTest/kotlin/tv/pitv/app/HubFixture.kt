package tv.pitv.app

import androidx.test.platform.app.InstrumentationRegistry
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import okhttp3.Request
import tv.pitv.core.OkHttpTransport
import tv.pitv.core.PlayMode
import tv.pitv.core.ShareService
import tv.pitv.core.defaultOkHttp
import tv.pitv.core.oneShot

/** Drives the fake hub the instrumented tests run against (`pitvHost` / `pitvToken`), from outside the app under test. */
class HubFixture {
    private val args = InstrumentationRegistry.getArguments()
    val host: String? = args.getString("pitvHost")
    val token: String? = args.getString("pitvToken")
    val available get() = host != null && token != null
    val port get() = host!!.split(":").getOrNull(1)?.toIntOrNull() ?: 8765
    val name get() = host!!.split(":")[0]

    fun command(
        name: String,
        args: JsonObject,
    ) = runBlocking { oneShot(OkHttpTransport(defaultOkHttp()), "ws://$host/api/v1/ws", token, name, args) }

    fun playback(
        op: String,
        value: Double? = null,
    ) = command("playback", buildJsonObject { put("op", op); value?.let { put("value", it) } })

    /** Ends whatever is playing and empties the queue, so a test starts from a known state. */
    fun reset() {
        runCatching { command("playback", buildJsonObject { put("op", "stop") }) }
    }

    fun play(
        url: String = "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        mode: PlayMode = PlayMode.Now,
    ) = runBlocking { ShareService().send(url, mode, token, "http://$host") }

    /** The hub's `/state` JSON, as text. */
    fun state(): String {
        val request = Request.Builder().url("http://$host/api/v1/state").header("Authorization", "Bearer $token").build()
        return defaultOkHttp().newCall(request).execute().use { it.body!!.string() }
    }

    fun position() = Regex("\"position\":\\s*([0-9.]+)").find(state())?.groupValues?.get(1)?.toDouble() ?: 0.0

    fun duration() = Regex("\"duration\":\\s*([0-9.]+)").find(state())?.groupValues?.get(1)?.toDouble() ?: 0.0

    /** Whether the hub's `/apps` lists [id] as running. */
    fun appRunning(id: String): Boolean {
        val request = Request.Builder().url("http://$host/api/v1/apps").header("Authorization", "Bearer $token").build()
        val body = defaultOkHttp().newCall(request).execute().use { it.body!!.string() }
        return Regex("\"id\":\"$id\"[^}]*?\"running\":(true|false)").find(body)?.groupValues?.get(1) == "true"
    }

    fun closeApp(id: String) = command("close_app", buildJsonObject { put("app", id) })

    fun foregroundApp() = Regex("\"foreground\":\\{\"app\":\"([^\"]*)\"").find(state())?.groupValues?.get(1)

    fun queueLength() = Regex("\"queue\":\\[(.*?)\\]").find(state())?.groupValues?.get(1)?.let { if (it.isBlank()) 0 else Regex("\"id\"").findAll(it).count() } ?: 0
}
