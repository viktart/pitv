package tv.pitv.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Test
import java.io.File

/** E15-S03: a cookie pairing carries no token, and a native app must treat that as an error. */
class PairingTest {
    private val dir = File("../../protocol/fixtures").canonicalFile

    private fun fixture(name: String) = File(dir, name).readText()

    @Test fun nativePairingNeedsAToken() {
        val native = PitvJson.decodeFromString(PairConfirmResponse.serializer(), fixture("pair_confirm_response.json"))
        assertEquals(native.token, native.requireToken())
    }

    @Test fun aCookieResponseHasNoTokenAndIsAnErrorForNativeApps() {
        val cookie = PitvJson.decodeFromString(PairConfirmResponse.serializer(), fixture("pair_confirm_cookie_response.json"))
        assertNull(cookie.token)
        assertThrows(MissingTokenException::class.java) { cookie.requireToken() }
        assertThrows(MissingTokenException::class.java) { cookie.copy(token = "").requireToken() }
    }

    @Test fun nativeRequestsNeverAskForACookie() {
        val native = PitvJson.encodeToString(PairConfirmRequest.serializer(), PairConfirmRequest("p_1", "123456"))
        assertFalse(native, native.contains("session"))
        val web = PitvJson.decodeFromString(PairConfirmRequest.serializer(), fixture("pair_confirm_cookie_request.json"))
        assertEquals("cookie", web.session)
        assertEquals("web", PitvJson.decodeFromString(PairStartRequest.serializer(), fixture("pair_start_web.json")).platform)
    }
}
