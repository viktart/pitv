package tv.pitv.core

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlinx.serialization.KSerializer
import okhttp3.Call
import okhttp3.Callback
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.IOException
import java.net.URLEncoder
import java.util.concurrent.TimeUnit
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

private val JSON_MEDIA = "application/json".toMediaType()

fun defaultOkHttp(): OkHttpClient =
    OkHttpClient.Builder()
        .connectTimeout(4, TimeUnit.SECONDS)
        .readTimeout(0, TimeUnit.MILLISECONDS) // websocket: pings keep it alive
        .build()

/** [HubTransport] over OkHttp WebSocket. Never logs the token. */
class OkHttpTransport(private val client: OkHttpClient = defaultOkHttp()) : HubTransport {
    override suspend fun connect(
        url: String,
        token: String,
    ): HubConnection {
        val conn = OkConn()
        val req = Request.Builder().url(url).header("Authorization", "Bearer $token").build()
        conn.socket = client.newWebSocket(req, conn)
        return conn
    }

    private class OkConn : WebSocketListener(), HubConnection {
        override val incoming = Channel<String>(Channel.UNLIMITED)

        @Volatile override var failureCode: Int? = null

        @Volatile lateinit var socket: WebSocket

        override fun send(text: String) = socket.send(text)

        override fun close() {
            socket.close(1000, null)
            incoming.close()
        }

        override fun onMessage(
            webSocket: WebSocket,
            text: String,
        ) {
            incoming.trySend(text)
        }

        override fun onClosing(
            webSocket: WebSocket,
            code: Int,
            reason: String,
        ) {
            webSocket.close(code, null)
            incoming.close()
        }

        override fun onClosed(
            webSocket: WebSocket,
            code: Int,
            reason: String,
        ) {
            incoming.close()
        }

        override fun onFailure(
            webSocket: WebSocket,
            t: Throwable,
            response: Response?,
        ) {
            failureCode = response?.code ?: -1
            incoming.close()
        }
    }
}

/** Whether `item.thumbnail` is a picture the hub itself serves (the YouTube app's, E13-S12) and not a web address. */
fun isHubPicture(thumbnail: String) = thumbnail.startsWith("/api/v1/artwork/")

/**
 * REST helpers (pairing, play, apps, actions, devices, status).
 *
 * [defaultOkHttp] has no read timeout because the WebSocket needs that, so every one-shot request here gets its own limit:
 * without it, a hub that accepts the connection but whose answer never arrives leaves the caller (the Connect button)
 * waiting forever. [requestTimeoutMs] bounds the whole call, including name lookup, which the connect timeout does not cover.
 */
class HubHttp(
    private val base: String,
    private val token: String? = null,
    client: OkHttpClient = defaultOkHttp(),
    requestTimeoutMs: Long = REQUEST_TIMEOUT_MS,
) {
    private val client: OkHttpClient =
        client.newBuilder()
            .readTimeout(requestTimeoutMs, TimeUnit.MILLISECONDS)
            .callTimeout(requestTimeoutMs, TimeUnit.MILLISECONDS)
            .build()

    private fun url(path: String) = base.trimEnd('/') + "/" + path.trimStart('/')

    /** A picture at a path on the hub, fetched with this phone's token. Only artwork paths: the token goes nowhere else. */
    suspend fun picture(path: String): ByteArray =
        withContext(Dispatchers.IO) {
            require(isHubPicture(path)) { "not an artwork path" }
            client.newCall(builder(path).get().build()).execute().use {
                if (!it.isSuccessful) throw IOException("HTTP ${it.code}")
                it.body?.bytes() ?: throw IOException("no picture")
            }
        }

    private suspend fun call(req: Request): String =
        withContext(Dispatchers.IO) {
            val response =
                suspendCancellableCoroutine<Response> { cont ->
                    val c = client.newCall(req)
                    cont.invokeOnCancellation { c.cancel() }
                    c.enqueue(
                        object : Callback {
                            override fun onFailure(
                                call: Call,
                                e: IOException,
                            ) {
                                cont.resumeWithException(e)
                            }

                            override fun onResponse(
                                call: Call,
                                response: Response,
                            ) {
                                cont.resume(response)
                            }
                        },
                    )
                }
            response.use {
                val text = it.body?.string().orEmpty()
                if (!it.isSuccessful) {
                    val body =
                        runCatching { PitvJson.decodeFromString(ApiErrorEnvelope.serializer(), text).error }.getOrNull()
                            ?: ApiErrorBody("http_${it.code}", "HTTP ${it.code}")
                    throw HubClientException(body)
                }
                text
            }
        }

    private fun builder(path: String) = Request.Builder().url(url(path)).apply { token?.let { header("Authorization", "Bearer $it") } }

    private suspend fun <T> get(
        path: String,
        s: KSerializer<T>,
    ): T = PitvJson.decodeFromString(s, call(builder(path).get().build()))

    private suspend fun <B, T> post(
        path: String,
        bs: KSerializer<B>,
        body: B,
        s: KSerializer<T>,
    ): T = PitvJson.decodeFromString(s, call(builder(path).post(PitvJson.encodeToString(bs, body).toRequestBody(JSON_MEDIA)).build()))

    suspend fun info() = get("api/v1/info", HubInfo.serializer())

    suspend fun pairStart(r: PairStartRequest) = post("api/v1/pair/start", PairStartRequest.serializer(), r, PairStartResponse.serializer())

    suspend fun pairConfirm(r: PairConfirmRequest) = post("api/v1/pair/confirm", PairConfirmRequest.serializer(), r, PairConfirmResponse.serializer())

    suspend fun play(r: PlayRequest) = post("api/v1/play", PlayRequest.serializer(), r, PlayResponse.serializer())

    /** The choices to offer for a link, in the order to show them (E13-S10). Callers fall back to [ShareChoices.classic] on any failure. */
    suspend fun playOptions(text: String) = get("api/v1/play/options?url=" + URLEncoder.encode(text, "UTF-8"), PlayOptions.serializer())

    suspend fun apps() = get("api/v1/apps", AppsResponse.serializer()).apps

    suspend fun actions() = get("api/v1/actions", ActionsResponse.serializer()).actions

    suspend fun devices() = get("api/v1/devices", DevicesResponse.serializer()).devices

    suspend fun systemStatus() = get("api/v1/system/status", SystemStatus.serializer())

    suspend fun revoke(deviceId: String) {
        call(builder("api/v1/devices/$deviceId").delete().build())
    }

    companion object {
        const val REQUEST_TIMEOUT_MS = 10_000L
    }
}
