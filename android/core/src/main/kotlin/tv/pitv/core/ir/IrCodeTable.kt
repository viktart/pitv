package tv.pitv.core.ir

/** One infrared key: a protocol and its numbers. RC5 and RC6 also need the toggle bit, which flips between presses. */
data class IrKey(
    val protocol: String,
    val a: Int,
    val c: Int,
    val x: Int = 0,
) {
    fun encode(toggle: Boolean = false): IrPattern =
        when (protocol) {
            "nec" -> IrEncoders.nec(a, c)
            "necx" -> IrEncoders.nec(a, c, extended = true)
            "samsung" -> IrEncoders.samsung(a, c)
            "rc5" -> IrEncoders.rc5(a, c, toggle)
            "rc6" -> IrEncoders.rc6(a, c, toggle)
            "sirc12" -> IrEncoders.sirc(12, a, c)
            "sirc15" -> IrEncoders.sirc(15, a, c)
            "sirc20" -> IrEncoders.sirc(20, a, c, x)
            "kaseikyo" -> IrEncoders.kaseikyo(a, x shr 8, x and 0xFF, c)
            "sharp" -> IrEncoders.sharp(a, c)
            else -> throw IllegalArgumentException("unknown infrared protocol $protocol")
        }
}

/** A candidate set of keys for one brand. [power] toggles; [powerOn], [powerOff] and [input] exist only where the brand has them. */
data class IrCodeSet(
    val id: String,
    val brand: String,
    val power: IrKey,
    val powerOn: IrKey? = null,
    val powerOff: IrKey? = null,
    val input: IrKey? = null,
    /** `true` for sets checked against a published source; the rest are common candidates for the brand. */
    val verified: Boolean = false,
)

/** The infrared code sets bundled with the app, offline (NFR-PRIV-01). Bump [VERSION] whenever a set's meaning changes. */
object IrCodeTable {
    const val VERSION = 1

    /** EDID manufacturer IDs of TVs per brand, so setup can start on the right brand. */
    private val edid =
        mapOf(
            "PHL" to "Philips", "SAM" to "Samsung", "GSM" to "LG", "LGD" to "LG", "SNY" to "Sony", "MEI" to "Panasonic",
            "PAN" to "Panasonic", "SHP" to "Sharp", "TSB" to "Toshiba", "HEC" to "Hisense", "HSE" to "Hisense", "TCL" to "TCL",
            "XMI" to "Xiaomi", "VIZ" to "Vizio", "HIT" to "Hitachi", "JVC" to "JVC", "SKW" to "Skyworth", "SAN" to "Sanyo",
            "INS" to "Insignia", "GRU" to "Grundig", "WST" to "Westinghouse", "SCE" to "Sceptre",
        )

    fun brandForEdid(id: String?): String? = id?.let { edid[it.uppercase()] }

    private fun nec(
        a: Int,
        c: Int,
    ) = IrKey("nec", a, c)

    private fun generic(
        id: String,
        brand: String,
        address: Int,
        power: Int,
        protocol: String = "nec",
    ) = IrCodeSet("$id-$protocol-${"%02x".format(address)}-${"%02x".format(power)}", brand, IrKey(protocol, address, power))

    val sets: List<IrCodeSet> =
        listOf(
            IrCodeSet("philips-rc5", "Philips", IrKey("rc5", 0, 12), verified = true),
            IrCodeSet("philips-rc6", "Philips", IrKey("rc6", 0, 12), verified = true),
            IrCodeSet("samsung-32", "Samsung", IrKey("samsung", 7, 2), input = IrKey("samsung", 7, 1), verified = true),
            IrCodeSet("lg-nec", "LG", nec(4, 8), powerOn = nec(4, 0xC4), powerOff = nec(4, 0xC5), input = nec(4, 0x0B), verified = true),
            IrCodeSet(
                "sony-sirc12",
                "Sony",
                IrKey("sirc12", 1, 0x15),
                powerOn = IrKey("sirc12", 1, 0x2E),
                powerOff = IrKey("sirc12", 1, 0x2F),
                input = IrKey("sirc12", 1, 0x25),
                verified = true,
            ),
            IrCodeSet("sony-sirc15", "Sony", IrKey("sirc15", 1, 0x15), input = IrKey("sirc15", 1, 0x25)),
            IrCodeSet("sony-sirc20", "Sony", IrKey("sirc20", 1, 0x15, 0x3A), input = IrKey("sirc20", 1, 0x25, 0x3A)),
            IrCodeSet("panasonic-kaseikyo", "Panasonic", IrKey("kaseikyo", 0x4004, 0xBC, 0x0100), verified = true),
            IrCodeSet("sharp-aquos", "Sharp", IrKey("sharp", 1, 0x16)),
            IrCodeSet("toshiba-nec", "Toshiba", nec(0x40, 0x12), input = nec(0x40, 0x0F)),
            generic("hisense", "Hisense", 0x00, 0x1B),
            generic("hisense", "Hisense", 0x00, 0x08),
            generic("hisense", "Hisense", 0x08, 0x02),
            generic("tcl", "TCL", 0x57, 0xE0),
            generic("tcl", "TCL", 0x40, 0x0A),
            generic("tcl", "TCL", 0x00, 0x08),
            generic("xiaomi", "Xiaomi", 0x00, 0x1A),
            generic("xiaomi", "Xiaomi", 0x40, 0x1A),
            generic("xiaomi", "Xiaomi", 0x00, 0x08),
            generic("vizio", "Vizio", 0x04, 0x08),
            generic("vizio", "Vizio", 0x04, 0x1C),
            generic("hitachi", "Hitachi", 0x04, 0x08),
            generic("hitachi", "Hitachi", 0x50, 0x1C),
            generic("jvc", "JVC", 0x03, 0x0C),
            generic("jvc", "JVC", 0x00, 0x1C),
            generic("skyworth", "Skyworth", 0x00, 0x08),
            generic("skyworth", "Skyworth", 0x00, 0x1C),
            generic("sanyo", "Sanyo", 0x1C, 0x08),
            generic("sanyo", "Sanyo", 0x38, 0x08),
            generic("insignia", "Insignia", 0x80, 0x12),
            generic("insignia", "Insignia", 0x04, 0x08),
            generic("grundig", "Grundig", 0x00, 0x0C, "rc5"),
            generic("grundig", "Grundig", 0x00, 0x08),
            generic("westinghouse", "Westinghouse", 0x00, 0x0A),
            generic("westinghouse", "Westinghouse", 0x40, 0x12),
            generic("sceptre", "Sceptre", 0x00, 0x08),
            generic("sceptre", "Sceptre", 0x04, 0x08),
        )

    val brands: List<String> get() = sets.map { it.brand }.distinct().sorted()

    fun byId(id: String): IrCodeSet? = sets.firstOrNull { it.id == id }

    fun forBrand(brand: String): List<IrCodeSet> = sets.filter { it.brand.equals(brand, ignoreCase = true) }

    /** Every set, the given brand first (setup walks them in this order when the user picks "Other brand"). */
    fun walkOrder(brand: String?): List<IrCodeSet> {
        val first = brand?.let { forBrand(it) }.orEmpty()
        return first + (sets - first.toSet())
    }
}

/** What the phone sends for the TV once a code set is saved: bundled, or the owner's own Pronto codes. */
class IrPlan(
    private val keys: Map<String, IrKey?>,
    private val pronto: Map<String, IrPattern>,
) {
    val hasPower: Boolean get() = keys["power"] != null || pronto.containsKey("power")
    val hasInput: Boolean get() = keys["input"] != null || pronto.containsKey("input")
    private var toggle = false

    /** The pattern for [which] (`power`, `power_on`, `power_off`, `input`); RC5/RC6 toggle bits flip on every call. */
    fun pattern(which: String): IrPattern? {
        pronto[which]?.let { return it }
        val key = keys[which] ?: return null
        toggle = !toggle
        return key.encode(toggle)
    }

    companion object {
        /** Why a saved set cannot be used here: `update` (a newer table than this app knows) or `unknown` (no such id). */
        sealed interface Result {
            data class Ready(val plan: IrPlan) : Result

            data object UpdateApp : Result

            data object Unknown : Result
        }

        fun from(
            setId: String?,
            tableVersion: Int?,
            pronto: Map<String, String>?,
        ): Result {
            if (pronto != null) {
                val decoded = pronto.mapNotNull { (k, v) -> Pronto.decode(v)?.let { k to it } }.toMap()
                return if (decoded.isEmpty()) Result.Unknown else Result.Ready(IrPlan(emptyMap(), decoded))
            }
            if (tableVersion != null && tableVersion > IrCodeTable.VERSION) return Result.UpdateApp
            val set = setId?.let { IrCodeTable.byId(it) } ?: return Result.Unknown
            return Result.Ready(
                IrPlan(mapOf("power" to set.power, "power_on" to set.powerOn, "power_off" to set.powerOff, "input" to set.input), emptyMap()),
            )
        }
    }
}

/** The phone's infrared emitter. A fake records what was sent; the real one wraps `ConsumerIrManager`. */
interface IrTransmitter {
    val available: Boolean

    /** Carrier frequency ranges the emitter supports, in Hz (min to max). */
    val carrierRanges: List<Pair<Int, Int>>

    /** Returns false when the emitter cannot send this pattern (unsupported carrier, too long). */
    fun transmit(pattern: IrPattern): Boolean
}

/** Rejects patterns the emitter cannot send, then sends. Shared by the real transmitter and the tests. */
fun IrTransmitter.send(pattern: IrPattern): Boolean {
    if (!available || pattern.totalMicros > MAX_PATTERN_MICROS) return false
    val ranges = carrierRanges
    if (ranges.isNotEmpty() && ranges.none { pattern.frequencyHz in it.first..it.second }) return false
    return transmit(pattern)
}

class FakeIrTransmitter(
    override val available: Boolean = true,
    override val carrierRanges: List<Pair<Int, Int>> = listOf(30_000 to 60_000),
) : IrTransmitter {
    val sent = mutableListOf<IrPattern>()

    override fun transmit(pattern: IrPattern): Boolean {
        sent += pattern
        return true
    }
}
