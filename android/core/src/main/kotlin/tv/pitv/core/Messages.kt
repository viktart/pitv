package tv.pitv.core

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put

@Serializable
data class Hello(
    val hub: HubRef,
    val session: String,
    @SerialName("device_id") val deviceId: String,
    val state: HubState,
    val push: PushInfo? = null,
)

@Serializable data class Toast(val level: String, val message: String)

@Serializable
data class ActionFinished(
    @SerialName("run_id") val runId: String,
    val id: String,
    @SerialName("exit_code") val exitCode: Int,
    @SerialName("duration_ms") val durationMs: Int,
    @SerialName("output_tail") val outputTail: String? = null,
)

@Serializable
data class Ack(val id: Int, val ok: Boolean, val result: JsonElement? = null, val error: ApiErrorBody? = null)

@Serializable
data class Pong(
    val ts: Long,
    @SerialName("hub_ts") val hubTs: Long,
)

/** Server push events. Unknown names decode to [Unknown] so a newer hub never breaks an older app. */
sealed interface HubEvent {
    data class Playback(val state: PlaybackState) : HubEvent

    data class Volume(val state: VolumeState) : HubEvent

    data class ForegroundChanged(val state: Foreground) : HubEvent

    data class Tv(val state: TvState) : HubEvent

    data class Mirroring(val state: MirroringState) : HubEvent

    data class Bluetooth(val state: BluetoothState) : HubEvent

    data class AudioSettingsChanged(val state: AudioSettings) : HubEvent

    data class AppsChanged(val version: Int) : HubEvent

    data class ActionsChanged(val version: Int) : HubEvent

    data class ActionRunFinished(val value: ActionFinished) : HubEvent

    data class ToastShown(val value: Toast) : HubEvent

    data class DeviceRevoked(val deviceId: String) : HubEvent

    data class Unknown(val name: String, val data: JsonElement) : HubEvent
}

sealed interface ServerMessage {
    data class HelloMsg(val value: Hello) : ServerMessage

    data class Event(val event: HubEvent) : ServerMessage

    data class AckMsg(val value: Ack) : ServerMessage

    data class PongMsg(val value: Pong) : ServerMessage

    data class Unknown(val type: String) : ServerMessage

    companion object {
        fun parse(text: String): ServerMessage {
            val obj = PitvJson.parseToJsonElement(text).jsonObject
            return when (val type = obj["t"]?.jsonPrimitive?.content ?: error("missing t")) {
                "hello" -> HelloMsg(PitvJson.decodeFromJsonElement(Hello.serializer(), obj))
                "ack" -> AckMsg(PitvJson.decodeFromJsonElement(Ack.serializer(), obj))
                "pong" -> PongMsg(PitvJson.decodeFromJsonElement(Pong.serializer(), obj))
                "evt" -> Event(parseEvent(obj))
                else -> Unknown(type)
            }
        }

        private fun parseEvent(obj: JsonObject): HubEvent {
            val name = obj["evt"]?.jsonPrimitive?.content ?: error("missing evt")
            val data = obj["data"] ?: JsonNull

            fun <T> dec(s: kotlinx.serialization.KSerializer<T>) = PitvJson.decodeFromJsonElement(s, data)
            return when (name) {
                "playback" -> HubEvent.Playback(dec(PlaybackState.serializer()))
                "volume" -> HubEvent.Volume(dec(VolumeState.serializer()))
                "foreground" -> HubEvent.ForegroundChanged(dec(Foreground.serializer()))
                "tv" -> HubEvent.Tv(dec(TvState.serializer()))
                "mirroring" -> HubEvent.Mirroring(dec(MirroringState.serializer()))
                "bluetooth" -> HubEvent.Bluetooth(dec(BluetoothState.serializer()))
                "audio_settings" -> HubEvent.AudioSettingsChanged(dec(AudioSettings.serializer()))
                "apps_changed" -> HubEvent.AppsChanged(data.jsonObject["apps_version"]?.jsonPrimitive?.intOrNull ?: 0)
                "actions_changed" -> HubEvent.ActionsChanged(data.jsonObject["actions_version"]?.jsonPrimitive?.intOrNull ?: 0)
                "action_finished" -> HubEvent.ActionRunFinished(dec(ActionFinished.serializer()))
                "toast" -> HubEvent.ToastShown(dec(Toast.serializer()))
                "device_revoked" -> HubEvent.DeviceRevoked(data.jsonObject["device_id"]?.jsonPrimitive?.contentOrNull ?: "")
                else -> HubEvent.Unknown(name, data)
            }
        }
    }
}

enum class MouseButton(val wire: String) { Left("left"), Right("right"), Middle("middle") }

enum class ButtonAction(val wire: String) { Down("down"), Up("up"), Click("click"), Double("double") }

/** Client -> hub frames. [toJson] produces exactly what the fixtures contain. */
sealed interface ClientMessage {
    fun toJson(): String = PitvJson.encodeToString(JsonObject.serializer(), obj())

    fun obj(): JsonObject

    data class Ping(val ts: Long) : ClientMessage {
        override fun obj() =
            buildJsonObject {
                put("t", "ping")
                put("ts", ts)
            }
    }

    data class Cmd(val id: Int, val name: String, val args: JsonObject = JsonObject(emptyMap())) : ClientMessage {
        override fun obj() =
            buildJsonObject {
                put("t", "cmd")
                put("id", id)
                put("cmd", name)
                put("args", args)
            }
    }

    data class Move(val dx: Double, val dy: Double) : ClientMessage {
        override fun obj() =
            buildJsonObject {
                put("t", "m")
                put("dx", dx)
                put("dy", dy)
            }
    }

    data class Scroll(val dx: Double, val dy: Double) : ClientMessage {
        override fun obj() =
            buildJsonObject {
                put("t", "s")
                put("dx", dx)
                put("dy", dy)
            }
    }

    data class Button(val button: MouseButton, val action: ButtonAction) : ClientMessage {
        override fun obj() =
            buildJsonObject {
                put("t", "b")
                put("b", button.wire)
                put("a", action.wire)
            }
    }
}
