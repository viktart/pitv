package tv.pitv.core

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.serialization.json.JsonObject
import java.util.concurrent.ConcurrentHashMap

sealed interface ConnectionState {
    data object Disconnected : ConnectionState

    data object Connecting : ConnectionState

    data class Connected(val hello: Hello) : ConnectionState

    data object Unauthorized : ConnectionState
}

class HubClientException(val body: ApiErrorBody) : Exception(body.message)

class AckTimeoutException : Exception("The TV did not answer in time")

/** One open WebSocket. Frames arrive on [incoming]; the channel closes when the socket does. */
interface HubConnection {
    val incoming: Channel<String>

    /** Null while open; 401 = token rejected; other value = HTTP status or -1 for a network failure. */
    val failureCode: Int?

    fun send(text: String): Boolean

    fun close()
}

fun interface HubTransport {
    suspend fun connect(
        url: String,
        token: String,
    ): HubConnection
}

data class ClientTiming(
    val pingIntervalMs: Long = 5_000,
    val backoffStartMs: Long = 250,
    val backoffMaxMs: Long = 2_000,
    val ackTimeoutMs: Long = 10_000,
    val pointerFlushMs: Long = 8,
)

/** Connection to one hub: hello, typed events, commands with acks, pings, pointer coalescing and reconnect. */
class HubClient(
    private val scope: CoroutineScope,
    private val transport: HubTransport,
    private val wsUrl: String,
    private val token: String,
    private val timing: ClientTiming = ClientTiming(),
    private val nowMs: () -> Long = System::currentTimeMillis,
) {
    private val _state = MutableStateFlow<ConnectionState>(ConnectionState.Disconnected)
    val state: StateFlow<ConnectionState> = _state.asStateFlow()
    private val _events = MutableSharedFlow<HubEvent>(extraBufferCapacity = 64)
    val events: SharedFlow<HubEvent> = _events.asSharedFlow()

    private val pending = ConcurrentHashMap<Int, CompletableDeferred<Ack>>()

    @Volatile private var nextId = 1

    @Volatile private var conn: HubConnection? = null
    private var loop: Job? = null
    private var jobs = mutableListOf<Job>()
    private var pdx = 0.0
    private var pdy = 0.0
    private var sdx = 0.0
    private var sdy = 0.0
    private val lock = Any()
    private val pointerSignal = Channel<Unit>(Channel.CONFLATED)

    @Volatile var pointerFramesSent = 0
        private set

    @Volatile var pointerEventsReceived = 0
        private set

    fun start() {
        if (loop?.isActive == true) return
        loop = scope.launch { run() }
    }

    fun stop() {
        loop?.cancel()
        loop = null
        conn?.close()
        conn = null
        jobs.forEach { it.cancel() }
        jobs.clear()
        failPending(Exception("stopped"))
        _state.value = ConnectionState.Disconnected
    }

    private suspend fun run() {
        var wait = timing.backoffStartMs
        while (scope.isActive) {
            _state.value = ConnectionState.Connecting
            var sawHello = false
            val c = runCatching { transport.connect(wsUrl, token) }.getOrNull()
            if (c != null) {
                conn = c
                sawHello = read(c)
                jobs.forEach { it.cancel() }
                jobs.clear()
                conn = null
                failPending(Exception("connection lost"))
                if (c.failureCode == 401) {
                    _state.value = ConnectionState.Unauthorized
                    return
                }
            }
            _state.value = ConnectionState.Disconnected
            if (sawHello) wait = timing.backoffStartMs
            delay(wait)
            wait = minOf(wait * 2, timing.backoffMaxMs)
        }
    }

    private suspend fun read(c: HubConnection): Boolean {
        var hello = false
        for (frame in c.incoming) {
            val msg = runCatching { ServerMessage.parse(frame) }.getOrNull() ?: continue
            when (msg) {
                is ServerMessage.HelloMsg -> {
                    hello = true
                    _state.value = ConnectionState.Connected(msg.value)
                    startPing(c)
                    startPointer(c)
                }
                is ServerMessage.Event -> {
                    if (msg.event is HubEvent.DeviceRevoked) {
                        _events.emit(msg.event)
                        _state.value = ConnectionState.Unauthorized
                        c.close()
                        return hello
                    }
                    _events.emit(msg.event)
                }
                is ServerMessage.AckMsg -> pending.remove(msg.value.id)?.complete(msg.value)
                is ServerMessage.PongMsg, is ServerMessage.Unknown -> Unit
            }
        }
        return hello
    }

    private fun failPending(e: Exception) {
        pending.keys.toList().forEach { pending.remove(it)?.completeExceptionally(e) }
    }

    /** Sends a command and returns its ack. Throws [HubClientException] for an error ack, [AckTimeoutException] on timeout. */
    suspend fun send(
        name: String,
        args: JsonObject = JsonObject(emptyMap()),
        timeoutMs: Long? = null,
    ): Ack {
        val c = conn ?: throw Exception("Not connected")
        val id = nextId++
        val d = CompletableDeferred<Ack>()
        pending[id] = d
        if (!c.send(ClientMessage.Cmd(id, name, args).toJson())) {
            pending.remove(id)
            throw Exception("Not connected")
        }
        val ack = withTimeoutOrNull(timeoutMs ?: timing.ackTimeoutMs) { d.await() }
        if (ack == null) {
            pending.remove(id)
            throw AckTimeoutException()
        }
        if (!ack.ok) throw HubClientException(ack.error ?: ApiErrorBody("error", "Command failed"))
        return ack
    }

    // ---- pointer coalescing

    fun movePointer(
        dx: Double,
        dy: Double,
    ) {
        synchronized(lock) {
            pdx += dx
            pdy += dy
            pointerEventsReceived++
        }
        pointerSignal.trySend(Unit)
    }

    fun scrollPointer(
        dx: Double,
        dy: Double,
    ) {
        synchronized(lock) {
            sdx += dx
            sdy += dy
            pointerEventsReceived++
        }
        pointerSignal.trySend(Unit)
    }

    fun button(
        b: MouseButton,
        a: ButtonAction,
    ) {
        flushPointer()
        conn?.send(ClientMessage.Button(b, a).toJson())
    }

    private fun flushPointer() {
        val c = conn ?: return
        val (mx, my, sx, sy) =
            synchronized(lock) {
                val r = listOf(pdx, pdy, sdx, sdy)
                pdx = 0.0
                pdy = 0.0
                sdx = 0.0
                sdy = 0.0
                r
            }
        if (mx != 0.0 || my != 0.0) {
            c.send(ClientMessage.Move(mx, my).toJson())
            pointerFramesSent++
        }
        if (sx != 0.0 || sy != 0.0) {
            c.send(ClientMessage.Scroll(sx, sy).toJson())
            pointerFramesSent++
        }
    }

    /**
     * Event-driven: wakes on the first pending movement, waits one flush interval so more can pile up, then sends one frame.
     * While nothing moves it does nothing (a free-running 8 ms timer kept the main thread and the battery busy all the time).
     */
    private fun startPointer(c: HubConnection) {
        jobs +=
            scope.launch {
                while (isActive) {
                    pointerSignal.receive()
                    delay(timing.pointerFlushMs)
                    if (conn === c) flushPointer()
                }
            }
    }

    private fun startPing(c: HubConnection) {
        jobs +=
            scope.launch {
                while (isActive) {
                    delay(timing.pingIntervalMs)
                    c.send(ClientMessage.Ping(nowMs()).toJson())
                }
            }
    }
}
