package tv.pitv.core

import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.File

class TvControlTest {
    @Test fun methodFollowsTheSharedTable() {
        val cases = PitvJson.parseToJsonElement(File("../../protocol/tv-control-cases.json").readText()).jsonObject
        for (c in cases["methods"]!!.jsonArray.map { it.jsonObject }) {
            val cec = c["cec"].let { if (it == null || it is JsonNull) null else it.jsonPrimitive.boolean }
            val got = TvControl.method(cec, c["emitter"]!!.jsonPrimitive.boolean, c["ir"]!!.jsonPrimitive.boolean)
            assertEquals(c["name"]!!.jsonPrimitive.content, c["method"]!!.jsonPrimitive.content.uppercase(), got.name)
        }
        assertEquals(cases["reasons"]!!.jsonObject["none"]!!.jsonPrimitive.content, TvControl.UNAVAILABLE_REASON)
    }
}
