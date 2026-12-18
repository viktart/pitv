package tv.pitv.core.ir

/**
 * A transmit-ready infrared pattern: the carrier frequency in Hz and alternating mark/space durations in microseconds,
 * starting with a mark. This is what `ConsumerIrManager.transmit(frequency, pattern)` takes.
 */
class IrPattern(val frequencyHz: Int, val micros: IntArray) {
    val totalMicros: Long get() = micros.fold(0L) { a, b -> a + b }

    override fun equals(other: Any?) = other is IrPattern && frequencyHz == other.frequencyHz && micros.contentEquals(other.micros)

    override fun hashCode() = 31 * frequencyHz + micros.contentHashCode()

    override fun toString() = "IrPattern(${frequencyHz}Hz, ${micros.joinToString(",")})"
}

/** `ConsumerIrManager` refuses patterns longer than 2 s; every encoder here stays well under it. */
const val MAX_PATTERN_MICROS = 2_000_000L

/** Builds a mark/space list, merging neighbours of the same kind so Manchester codes come out as plain durations. */
internal class Burst {
    private val out = ArrayList<Int>()
    private var lastMark: Boolean? = null

    fun mark(us: Int) = add(true, us)

    fun space(us: Int) = add(false, us)

    private fun add(
        isMark: Boolean,
        us: Int,
    ) {
        if (us <= 0) return
        if (lastMark == null && !isMark) return // a pattern starts with a mark
        if (lastMark == isMark) out[out.size - 1] = out.last() + us else out.add(us)
        lastMark = isMark
    }

    fun toArray(): IntArray {
        val a = out.toIntArray()
        return if (a.size % 2 == 0) a.copyOf(a.size - 1) else a // ends on a mark: a trailing space adds nothing
    }
}

object IrEncoders {
    private fun lsbBits(
        value: Long,
        bits: Int,
    ): List<Int> = (0 until bits).map { ((value shr it) and 1L).toInt() }

    private fun msbBits(
        value: Long,
        bits: Int,
    ): List<Int> = (bits - 1 downTo 0).map { ((value shr it) and 1L).toInt() }

    /**
     * NEC (38 kHz). With an 8-bit [address] the address byte is followed by its complement; with [extended] (NECx) or an
     * address above 0xFF all 16 address bits are sent. The command is always followed by its complement. LSB first.
     */
    fun nec(
        address: Int,
        command: Int,
        extended: Boolean = false,
    ): IrPattern {
        val b = Burst()
        b.mark(9000)
        b.space(4500)
        val addr =
            if (extended || address > 0xFF) {
                lsbBits(address.toLong(), 16)
            } else {
                lsbBits(address.toLong(), 8) + lsbBits(address.inv().toLong() and 0xFF, 8)
            }
        val cmd = lsbBits(command.toLong() and 0xFF, 8) + lsbBits(command.inv().toLong() and 0xFF, 8)
        for (bit in addr + cmd) {
            b.mark(560)
            b.space(if (bit == 1) 1690 else 560)
        }
        b.mark(560)
        return IrPattern(38_000, b.toArray())
    }

    /** Samsung32 (38 kHz): NEC timing with a 4.5 ms + 4.5 ms header and the address byte sent twice. */
    fun samsung(
        address: Int,
        command: Int,
    ): IrPattern {
        val b = Burst()
        b.mark(4500)
        b.space(4500)
        val bits =
            lsbBits(address.toLong() and 0xFF, 8) + lsbBits(address.toLong() and 0xFF, 8) +
                lsbBits(command.toLong() and 0xFF, 8) + lsbBits(command.inv().toLong() and 0xFF, 8)
        for (bit in bits) {
            b.mark(560)
            b.space(if (bit == 1) 1690 else 560)
        }
        b.mark(560)
        return IrPattern(38_000, b.toArray())
    }

    /**
     * Philips RC5 (36 kHz, Manchester, 889 µs per half bit): two start bits, the toggle bit, 5 address bits and 6 command
     * bits, MSB first. The toggle bit must flip between presses, or a TV treats the second press as a repeat.
     */
    fun rc5(
        address: Int,
        command: Int,
        toggle: Boolean,
    ): IrPattern {
        val field = if (command and 0x40 != 0) 0 else 1 // the second start bit is the inverted 7th command bit (extended RC5)
        val bits = listOf(1, field, if (toggle) 1 else 0) + msbBits(address.toLong() and 0x1F, 5) + msbBits(command.toLong() and 0x3F, 6)
        val b = Burst()
        for (bit in bits) {
            if (bit == 1) {
                b.space(889)
                b.mark(889)
            } else {
                b.mark(889)
                b.space(889)
            }
        }
        return IrPattern(36_000, b.toArray())
    }

    /**
     * Philips RC6 mode 0 (36 kHz, unit 444 µs): leader, start bit, three mode bits (0), the toggle ("trailer") bit at double
     * width, then 8 address and 8 command bits, MSB first. A 1 is mark then space, a 0 is space then mark.
     */
    fun rc6(
        address: Int,
        command: Int,
        toggle: Boolean,
    ): IrPattern {
        val unit = 444
        val b = Burst()
        b.mark(6 * unit)
        b.space(2 * unit)

        fun bit(
            one: Boolean,
            width: Int = 1,
        ) {
            if (one) {
                b.mark(unit * width)
                b.space(unit * width)
            } else {
                b.space(unit * width)
                b.mark(unit * width)
            }
        }
        bit(true) // start bit
        repeat(3) { bit(false) } // mode 0
        bit(toggle, 2)
        for (v in msbBits(address.toLong() and 0xFF, 8) + msbBits(command.toLong() and 0xFF, 8)) bit(v == 1)
        return IrPattern(36_000, b.toArray())
    }

    /**
     * Sony SIRC (40 kHz) with 12, 15 or 20 bits: 7 command bits, then 5 (12-bit), 8 (15-bit) or 5 + 8 extended (20-bit) device
     * bits, LSB first. The frame goes out three times, 45 ms apart, as Sony TVs expect.
     */
    fun sirc(
        bits: Int,
        device: Int,
        command: Int,
        extended: Int = 0,
    ): IrPattern {
        require(bits == 12 || bits == 15 || bits == 20) { "SIRC has 12, 15 or 20 bits" }
        val deviceBits = if (bits == 15) 8 else 5
        val data =
            lsbBits(command.toLong() and 0x7F, 7) + lsbBits(device.toLong(), deviceBits) +
                (if (bits == 20) lsbBits(extended.toLong() and 0xFF, 8) else emptyList())
        val b = Burst()
        repeat(3) { n ->
            var frame = 2400 + 600
            b.mark(2400)
            b.space(600)
            for (bit in data) {
                val mark = if (bit == 1) 1200 else 600
                b.mark(mark)
                b.space(600)
                frame += mark + 600
            }
            if (n < 2) b.space(45_000 - frame)
        }
        return IrPattern(40_000, b.toArray())
    }

    /**
     * Panasonic / Kaseikyo family (37 kHz): six bytes sent MSB first, the last being the XOR of the three before it.
     * `vendor` 0x4004 is Panasonic; [d1] and [d2] are the sub-device bytes, [function] the key.
     */
    fun kaseikyo(
        vendor: Int,
        d1: Int,
        d2: Int,
        function: Int,
    ): IrPattern {
        val bytes = listOf(vendor shr 8, vendor and 0xFF, d1, d2, function, d1 xor d2 xor function).map { it and 0xFF }
        val b = Burst()
        b.mark(3456)
        b.space(1728)
        for (byte in bytes) {
            for (bit in msbBits(byte.toLong(), 8)) {
                b.mark(432)
                b.space(if (bit == 1) 1296 else 432)
            }
        }
        b.mark(432)
        return IrPattern(37_000, b.toArray())
    }

    /**
     * Sharp (38 kHz): 5 address and 8 command bits, an expansion bit and a check bit, LSB first, then the same frame with the
     * command and check bit inverted 40 ms later.
     */
    fun sharp(
        address: Int,
        command: Int,
    ): IrPattern {
        val b = Burst()

        fun frame(
            cmd: Int,
            check: Int,
        ) {
            val bits = lsbBits(address.toLong() and 0x1F, 5) + lsbBits(cmd.toLong() and 0xFF, 8) + listOf(1, check)
            for (bit in bits) {
                b.mark(320)
                b.space(if (bit == 1) 1680 else 680)
            }
            b.mark(320)
        }
        frame(command, 0)
        b.space(40_000)
        frame(command.inv() and 0xFF, 1)
        return IrPattern(38_000, b.toArray())
    }
}
