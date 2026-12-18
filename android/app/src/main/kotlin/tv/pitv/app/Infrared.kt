package tv.pitv.app

import android.content.Context
import android.hardware.ConsumerIrManager
import tv.pitv.core.ir.IrPattern
import tv.pitv.core.ir.IrTransmitter

/** The phone's own infrared emitter (E10-S12). Phones without one report `available = false`. */
class ConsumerIrTransmitter(context: Context) : IrTransmitter {
    private val manager: ConsumerIrManager? = context.getSystemService(Context.CONSUMER_IR_SERVICE) as? ConsumerIrManager

    override val available: Boolean get() = runCatching { manager?.hasIrEmitter() == true }.getOrDefault(false)

    override val carrierRanges: List<Pair<Int, Int>>
        get() = runCatching { manager?.carrierFrequencies?.map { it.minFrequency to it.maxFrequency }.orEmpty() }.getOrDefault(emptyList())

    override fun transmit(pattern: IrPattern): Boolean =
        runCatching {
            manager!!.transmit(pattern.frequencyHz, pattern.micros)
            true
        }.getOrDefault(false)
}

/** A transmitter UI tests put in place of the phone's emitter (debug builds only, see `MainActivity.applyTestExtras`). */
object TestIr {
    val transmitter = tv.pitv.core.ir.FakeIrTransmitter()
}
