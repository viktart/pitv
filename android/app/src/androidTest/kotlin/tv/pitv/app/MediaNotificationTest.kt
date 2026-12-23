package tv.pitv.app

import android.app.Notification
import android.app.NotificationManager
import android.content.Context
import android.content.Intent
import android.os.Build
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Before
import org.junit.Test
import tv.pitv.app.media.MediaControlService

/**
 * The playback notification (E10-S10) against a fake hub: it appears while something plays, its buttons reach the hub
 * through the same PendingIntents the system fires, and it disappears when playback ends or it is swiped away.
 * Needs the same hub arguments as [LayoutsUiTest]; skipped without them.
 */
class MediaNotificationTest {
    private val ctx = ApplicationProvider.getApplicationContext<Context>()
    private val nm = ctx.getSystemService(NotificationManager::class.java)
    private val hub = HubFixture()
    private var scenario: ActivityScenario<MainActivity>? = null

    @Before fun setUp() {
        assumeTrue("needs pitvHost / pitvToken", hub.available)
        // POST_NOTIFICATIONS exists from API 33; granting it on older Android throws "Unknown permission".
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            InstrumentationRegistry.getInstrumentation().uiAutomation.grantRuntimePermission(ctx.packageName, "android.permission.POST_NOTIFICATIONS")
        }
        hub.reset()
        MediaControlService.stop(ctx)
    }

    @After fun tearDown() {
        scenario?.close()
        if (hub.available) {
            hub.reset()
            MediaControlService.stop(ctx)
        }
    }

    private fun launchApp() {
        scenario =
            ActivityScenario.launch(
                Intent(ctx, MainActivity::class.java)
                    .putExtra(MainActivity.EXTRA_TEST_HOST, hub.name)
                    .putExtra(MainActivity.EXTRA_TEST_PORT, hub.port)
                    .putExtra(MainActivity.EXTRA_TEST_TOKEN, hub.token),
            )
    }

    private fun notification(): Notification? = nm.activeNotifications.firstOrNull { it.id == MediaControlService.NOTIFICATION_ID }?.notification

    private fun eventually(
        what: String,
        timeoutMs: Long = 20_000,
        check: () -> Boolean,
    ) {
        val end = System.currentTimeMillis() + timeoutMs
        while (System.currentTimeMillis() < end) {
            if (runCatching(check).getOrDefault(false)) return
            Thread.sleep(150)
        }
        throw AssertionError("Timed out waiting for: $what")
    }

    private fun titles() = notification()?.actions?.map { it.title.toString() }

    private fun press(index: Int) = notification()!!.actions[index].actionIntent.send()

    @Test fun notificationControlsThePlayerAndGoesAwayWhenPlaybackEnds() {
        hub.play()
        launchApp()
        eventually("the media notification") { notification() != null && titles()?.size == 5 }
        // While the hub is still loading the item the middle button rightly says Play; wait for playback to start.
        eventually("the button to say Pause once playing") { titles()?.get(2) == "Pause" }

        val n = notification()!!
        assertEquals("android.app.Notification\$MediaStyle", n.extras.getString(Notification.EXTRA_TEMPLATE))
        assertTrue("shows the title", n.extras.getCharSequence(Notification.EXTRA_TITLE).toString().isNotBlank())
        assertEquals("On UITest Hub", n.extras.getCharSequence(Notification.EXTRA_TEXT).toString())
        assertEquals(listOf("Volume down", "Back 10 seconds", "Pause", "Forward 10 seconds", "Volume up"), titles())
        assertNotNull(n.contentIntent)

        // Play/pause: the hub pauses, its event flips the button to Play, and back.
        press(2)
        eventually("the button to say Play") { titles()?.get(2) == "Play" }
        press(2)
        eventually("the button to say Pause again") { titles()?.get(2) == "Pause" }

        // Forward 10 s moves the hub's position ahead of where it would be by playing alone.
        val before = hub.position()
        press(3)
        eventually("the hub position to jump forward", 10_000) { hub.position() > before + 6 }

        // Ending playback removes the notification and stops the service.
        hub.reset()
        eventually("the notification to disappear") { notification() == null }
    }

    @Test fun swipingTheNotificationAwayStopsTheService() {
        hub.play()
        launchApp()
        eventually("the media notification") { notification() != null }
        notification()!!.deleteIntent.send()
        eventually("the notification to disappear") { notification() == null }
    }
}
