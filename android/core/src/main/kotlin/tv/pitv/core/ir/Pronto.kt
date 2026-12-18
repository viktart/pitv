package tv.pitv.core.ir

/** Decodes Pronto hex codes (the format printed in many TV manuals and code lists) into a transmit pattern. */
object Pronto {
    /** A Pronto code, or `null` when it is not a valid learned (0000) code. */
    fun decode(text: String): IrPattern? {
        val words = text.trim().split(Regex("\\s+")).map { it.toIntOrNull(16) ?: return null }
        if (words.size < 6 || words[0] != 0) return null // 0000 = learned code; others (modulated variants) are not supported
        val carrier = words[1]
        val once = words[2]
        val repeat = words[3]
        if (carrier == 0 || words.size != 4 + 2 * (once + repeat) || once + repeat == 0) return null
        val frequency = (1_000_000.0 / (carrier * 0.241246)).toInt() // Pronto's clock: 4.145146 MHz / carrier word
        val unit = carrier * 0.241246
        // The one-time burst is what a TV needs for one press; the repeat section is for holding the key down.
        val sequence = if (once > 0) words.subList(4, 4 + 2 * once) else words.subList(4, 4 + 2 * repeat)
        val micros = sequence.map { (it * unit).toInt().coerceAtLeast(1) }.toIntArray()
        val pattern = IrPattern(frequency, micros)
        return if (micros.size >= 2 && pattern.totalMicros <= MAX_PATTERN_MICROS) pattern else null
    }
}
