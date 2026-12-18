package tv.pitv.core

/**
 * How a client reaches the TV (E10-S12, FR-CTRL-10). Same rule and test table (`protocol/tv-control-cases.json`) as `PiTVKit`
 * and the web client.
 */
object TvControl {
    enum class Method { CEC, INFRARED, SETUP, NONE }

    /** [cecAvailable] is null before the hub's state is known; [hasIrSet] is the hub's saved set or this phone's cached copy. */
    fun method(
        cecAvailable: Boolean?,
        hasEmitter: Boolean,
        hasIrSet: Boolean,
    ): Method {
        if (cecAvailable == true) return Method.CEC
        if (!hasEmitter) return Method.NONE
        if (hasIrSet) return Method.INFRARED
        return if (cecAvailable == false) Method.SETUP else Method.NONE
    }

    const val UNAVAILABLE_REASON = "TV control isn't available: the TV doesn't answer HDMI-CEC and this phone has no infrared."
}
