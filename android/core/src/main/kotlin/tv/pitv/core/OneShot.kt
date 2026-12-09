package tv.pitv.core

import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.serialization.json.JsonObject

/** Why a one-shot command failed. [message] is written to be shown (or spoken) to the user as is. */
sealed class OneShotException(message: String) : Exception(message) {
    /** No token for this hub: the phone has to be paired in the app first. */
    class NotPaired : OneShotException("Pair this phone with your Pi TV in the app first.")

    /** The hub revoked this phone. */
    class Revoked : OneShotException("This phone was removed from the hub. Pair it again in the app.")

    /** The hub did not answer in time (TV unplugged, other Wi-Fi, ...). */
    class Unreachable : OneShotException("Can't reach the TV. Is it on the same Wi-Fi?")

    /** The hub answered with an error. */
    class Hub(message: String) : OneShotException(message)
}

/**
 * Sends a single command over a short-lived connection (connect, hello, command, ack, close). Used by launcher and
 * Assistant shortcuts and anything else that runs without the app's long-lived [HubClient].
 */
suspend fun oneShot(
    transport: HubTransport,
    wsUrl: String,
    token: String?,
    name: String,
    args: JsonObject = JsonObject(emptyMap()),
    timeoutMs: Long = 6_000,
): Ack {
    if (token == null) throw OneShotException.NotPaired()
    return coroutineScope {
        val client = HubClient(this, transport, wsUrl, token)
        client.start()
        try {
            val settled = withTimeoutOrNull(timeoutMs) { client.state.first { it is ConnectionState.Connected || it is ConnectionState.Unauthorized } }
            when (settled) {
                null -> throw OneShotException.Unreachable()
                is ConnectionState.Unauthorized -> throw OneShotException.Revoked()
                else -> Unit
            }
            try {
                client.send(name, args)
            } catch (e: HubClientException) {
                throw if (e.body.code == "unauthorized") OneShotException.Revoked() else OneShotException.Hub(e.body.message)
            } catch (_: AckTimeoutException) {
                throw OneShotException.Unreachable()
            }
        } finally {
            client.stop()
        }
    }
}
