package tv.pitv.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import tv.pitv.core.ir.FakeIrTransmitter
import tv.pitv.core.ir.IrCodeTable
import tv.pitv.core.ir.IrEncoders
import tv.pitv.core.ir.IrPlan
import tv.pitv.core.ir.MAX_PATTERN_MICROS
import tv.pitv.core.ir.Pronto
import tv.pitv.core.ir.send

class IrTest {
    private fun bitsOf(
        p: tv.pitv.core.ir.IrPattern,
        header: Int,
        zero: Int,
        one: Int,
    ): List<Int> {
        // skip the header mark+space and read (mark, space) pairs; the last mark is the stop bit
        val pairs = p.micros.drop(header).toList().chunked(2).filter { it.size == 2 }
        return pairs.map {
            if (it[1] == one) {
                1
            } else if (it[1] == zero) {
                0
            } else {
                -1
            }
        }
    }

    @Test fun necLgPowerIs0x20DF10EF() {
        // LG power = address 0x04, command 0x08, which goes out as the bytes 20 DF 10 EF (LSB first)
        val p = IrEncoders.nec(0x04, 0x08)
        assertEquals(38_000, p.frequencyHz)
        assertEquals(9000, p.micros[0])
        assertEquals(4500, p.micros[1])
        assertEquals(67, p.micros.size)
        assertEquals(560, p.micros.last())
        val bits = bitsOf(p, 2, 560, 1690)
        assertEquals(32, bits.size)
        val bytes = bits.chunked(8).map { chunk -> chunk.withIndex().sumOf { (i, b) -> b shl i } }
        assertEquals(listOf(0x04, 0xFB, 0x08, 0xF7), bytes)
    }

    @Test fun necxSendsSixteenAddressBits() {
        val p = IrEncoders.nec(0x1234, 0x08, extended = true)
        val bytes = bitsOf(p, 2, 560, 1690).chunked(8).map { c -> c.withIndex().sumOf { (i, b) -> b shl i } }
        assertEquals(listOf(0x34, 0x12, 0x08, 0xF7), bytes)
    }

    @Test fun samsungPowerIs0xE0E040BF() {
        val p = IrEncoders.samsung(0x07, 0x02)
        assertEquals(4500, p.micros[0])
        assertEquals(4500, p.micros[1])
        val bytes = bitsOf(p, 2, 560, 1690).chunked(8).map { c -> c.withIndex().sumOf { (i, b) -> b shl i } }
        assertEquals(listOf(0x07, 0x07, 0x02, 0xFD), bytes)
    }

    private fun manchester(
        p: tv.pitv.core.ir.IrPattern,
        half: Int,
    ): List<Int> {
        // expand to half-bit levels (mark = 1) and decode pairs: 10 = 0, 01 = 1 (RC5 convention)
        // the pattern starts with a mark, so the idle half-space before the first "1" start bit is put back
        val levels = (listOf(0) + p.micros.withIndex().flatMap { (i, d) -> List((d + half / 2) / half) { if (i % 2 == 0) 1 else 0 } }).toMutableList()
        if (levels.size % 2 == 1) levels += 0
        return levels.chunked(2).map { if (it[0] == 0 && it[1] == 1) 1 else 0 }
    }

    @Test fun rc5PhilipsStandbyAndToggleBitFlips() {
        val a = IrEncoders.rc5(0, 12, toggle = false)
        val b = IrEncoders.rc5(0, 12, toggle = true)
        assertEquals(36_000, a.frequencyHz)
        val bitsA = manchester(a, 889)
        val bitsB = manchester(b, 889)
        assertEquals(14, bitsA.size)
        assertEquals(listOf(1, 1, 0), bitsA.take(3)) // start, field (command < 64), toggle off
        assertEquals(listOf(1, 1, 1), bitsB.take(3))
        assertEquals(listOf(0, 0, 0, 0, 0), bitsA.subList(3, 8)) // system 0
        assertEquals(listOf(0, 0, 1, 1, 0, 0), bitsA.drop(8)) // command 12
        assertNotEquals(a, b)
    }

    @Test fun rc6HasLeaderDoubleWidthToggleAndStaysShort() {
        val a = IrEncoders.rc6(0, 12, toggle = false)
        val b = IrEncoders.rc6(0, 12, toggle = true)
        assertEquals(36_000, a.frequencyHz)
        assertEquals(2664, a.micros[0])
        assertEquals(888, a.micros[1])
        assertNotEquals(a, b)
        assertTrue(a.totalMicros < 30_000)
    }

    @Test fun sircSendsThreeFramesAndHasTheRightBitCounts() {
        for ((bits, ext) in listOf(12 to 0, 15 to 0, 20 to 0x3A)) {
            val p = IrEncoders.sirc(bits, 1, 0x15, ext)
            assertEquals(40_000, p.frequencyHz)
            // per frame: header (2) + bits * 2 marks/spaces; three frames; the last space is dropped by the builder
            assertTrue("$bits bit pattern too short", p.micros.size >= 3 * (2 + bits * 2) - 1)
            assertEquals(2400, p.micros[0])
            assertTrue(p.totalMicros < MAX_PATTERN_MICROS)
        }
        val first = IrEncoders.sirc(12, 1, 0x15).micros
        // power 0x15 = 1,0,1,0,1,0,0 LSB first: marks 1200,600,1200,600,1200,600,600
        assertEquals(listOf(1200, 600, 1200, 600, 1200, 600, 600), (0 until 7).map { first[2 + it * 2] })
        // frames start 45 ms apart
    }

    @Test fun kaseikyoPanasonicPowerIs40040100BCBD() {
        val p = IrEncoders.kaseikyo(0x4004, 0x01, 0x00, 0xBC)
        assertEquals(37_000, p.frequencyHz)
        assertEquals(3456, p.micros[0])
        val bytes = bitsOf(p, 2, 432, 1296).chunked(8).map { c -> c.fold(0) { acc, b -> acc * 2 + b } }
        assertEquals(listOf(0x40, 0x04, 0x01, 0x00, 0xBC, 0xBD), bytes)
    }

    @Test fun sharpSendsTheFrameThenItsInverse() {
        val p = IrEncoders.sharp(1, 0x16)
        assertEquals(38_000, p.frequencyHz)
        assertTrue(p.totalMicros < MAX_PATTERN_MICROS)
        assertEquals(2 * (15 * 2 + 1) + 1, p.micros.size) // two frames of 15 bits plus a stop mark, and the 40 ms space between
    }

    @Test fun prontoDecodesToMicroseconds() {
        // 0000 006D = 38.0 kHz; one burst of two pairs
        val p = Pronto.decode("0000 006D 0002 0000 0155 00AA 0015 0015")!!
        assertEquals(38_000, p.frequencyHz / 1000 * 1000)
        assertEquals(4, p.micros.size)
        assertEquals(341 * 0.241246 * 109, p.micros[0].toDouble(), 109.0)
        assertTrue(p.micros[0] in 8_900..9_100)
    }

    @Test fun prontoRejectsGarbageAndOversizeCodes() {
        assertNull(Pronto.decode("hello"))
        assertNull(Pronto.decode("0000 006D 0002 0000 0155")) // length does not match the counts
        assertNull(Pronto.decode("0100 006D 0001 0000 0155 00AA")) // not a learned code
        assertNull(Pronto.decode("0000 006D 0001 0000 FFFF FFFF")) // a 34 s pattern: over the transmit limit
    }

    @Test fun everyBundledSetEncodesUnderTheLimitAndThereAreEnoughBrands() {
        assertTrue(IrCodeTable.brands.size >= 15)
        for (set in IrCodeTable.sets) {
            for (key in listOfNotNull(set.power, set.powerOn, set.powerOff, set.input)) {
                val p = key.encode(true)
                assertTrue(set.id, p.totalMicros <= MAX_PATTERN_MICROS && p.micros.size >= 3)
                assertEquals(set.id, p.micros.size % 2, 1) // mark first and last
            }
        }
        assertEquals(IrCodeTable.sets.size, IrCodeTable.sets.map { it.id }.distinct().size)
        assertTrue(IrCodeTable.forBrand("Philips").size >= 2)
    }

    @Test fun edidIdsMapToBrands() {
        assertEquals("Philips", IrCodeTable.brandForEdid("PHL"))
        assertEquals("LG", IrCodeTable.brandForEdid("GSM"))
        assertNull(IrCodeTable.brandForEdid("ZZZ"))
        assertNull(IrCodeTable.brandForEdid(null))
        assertEquals("Philips", IrCodeTable.walkOrder("Philips").first().brand)
        assertEquals(IrCodeTable.sets.size, IrCodeTable.walkOrder("Philips").size)
    }

    @Test fun aPlanFlipsTheRc5ToggleBetweenPresses() {
        val plan = (IrPlan.from("philips-rc5", 1, null) as IrPlan.Companion.Result.Ready).plan
        val one = plan.pattern("power")!!
        val two = plan.pattern("power")!!
        assertNotEquals(one, two)
        assertEquals(one, plan.pattern("power")) // and back
        assertNull(plan.pattern("input"))
        assertFalse(plan.hasInput)
    }

    @Test fun aNewerTableIsReportedNotSentAndUnknownIdsAreUnknown() {
        assertTrue(IrPlan.from("lg-nec", IrCodeTable.VERSION + 1, null) is IrPlan.Companion.Result.UpdateApp)
        assertTrue(IrPlan.from("nope", 1, null) is IrPlan.Companion.Result.Unknown)
        val pronto = IrPlan.from(null, null, mapOf("power" to "0000 006D 0002 0000 0155 00AA 0015 0015"))
        assertNotNull((pronto as IrPlan.Companion.Result.Ready).plan.pattern("power"))
    }

    @Test fun theTransmitterRefusesWhatItCannotSend() {
        val tx = FakeIrTransmitter(carrierRanges = listOf(30_000 to 40_000))
        assertTrue(tx.send(IrEncoders.nec(4, 8)))
        assertFalse("37 kHz is fine, 56 kHz is not", tx.send(tv.pitv.core.ir.IrPattern(56_000, intArrayOf(500, 500, 500))))
        assertFalse(tx.send(tv.pitv.core.ir.IrPattern(38_000, intArrayOf(1_500_000, 600_000, 500))))
        assertFalse(FakeIrTransmitter(available = false).send(IrEncoders.nec(4, 8)))
        assertEquals(1, tx.sent.size)
    }
}
