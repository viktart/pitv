package tv.pitv.core

import org.junit.Assert.assertEquals
import org.junit.Test

/** The same cases as PiTVKit's (`HubClientTests`), so both apps draw the line in the same place (NFR-MAINT-03). */
class CompatibilityTest {
    private fun info(
        api: Int,
        min: Int,
    ) = HubInfo(id = "id", name = "Pi TV", api = api, version = "0.1.0", minClientApi = min, tls = false)

    @Test fun theAppAndTheHubAgree() {
        assertEquals(Compatibility.Ok, Compatibility.check(info(api = 1, min = 1)))
        assertEquals(Compatibility.Ok, Compatibility.check(info(api = 3, min = 1)))
    }

    @Test fun aHubThatNeedsANewerApp() = assertEquals(Compatibility.UpdateApp, Compatibility.check(info(api = 2, min = 2)))

    @Test fun aHubOlderThanThisApp() = assertEquals(Compatibility.UpdateHub, Compatibility.check(info(api = 0, min = 0)))
}
