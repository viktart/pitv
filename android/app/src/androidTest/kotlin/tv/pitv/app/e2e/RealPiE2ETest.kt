package tv.pitv.app.e2e

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.view.KeyEvent
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.test.assertTextContains
import androidx.compose.ui.test.click
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.longClick
import androidx.compose.ui.test.onAllNodesWithContentDescription
import androidx.compose.ui.test.onAllNodesWithTag
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onFirst
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performImeAction
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.test.performTextReplacement
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.swipe
import androidx.compose.ui.test.swipeDown
import androidx.compose.ui.test.swipeLeft
import androidx.compose.ui.test.swipeRight
import androidx.compose.ui.test.swipeUp
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import androidx.test.platform.app.InstrumentationRegistry
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Assume.assumeFalse
import org.junit.Assume.assumeTrue
import org.junit.Before
import org.junit.FixMethodOrder
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TestName
import org.junit.rules.TestWatcher
import org.junit.runner.Description
import org.junit.runners.MethodSorters
import tv.pitv.app.MainActivity
import tv.pitv.app.ShareActivity

/**
 * Real-device end-to-end tests (E17-S05): the real app on the owner's phone against the real Pi, checked on the TV.
 * Started by `tools/test-e2e.sh --android` (installDebug + `am instrument`, never `connectedAndroidTest`); skipped
 * without the witness arguments. Tests run in name order; the last one revokes this run's test device.
 */
@FixMethodOrder(MethodSorters.NAME_ASCENDING)
class RealPiE2ETest {
    @get:Rule val rule = createEmptyComposeRule()

    @get:Rule val testName = TestName()
    private val w = Witness()

    /** Reports each result to the witness, with a TV screenshot on failure. */
    @get:Rule val report =
        object : TestWatcher() {
            override fun succeeded(description: Description) {
                if (w.available) w.step(description.methodName, "pass")
            }

            override fun failed(
                e: Throwable,
                description: Description,
            ) {
                if (w.available) w.step(description.methodName, "fail", e.message?.take(300) ?: e.toString())
            }
        }
    private var scenario: ActivityScenario<MainActivity>? = null
    private val ctx get() = ApplicationProvider.getApplicationContext<Context>()

    @Before fun setUp() {
        assumeTrue("needs tools/test-e2e.sh (real Pi + witness)", w.available)
        w.step(testName.methodName, "start")
    }

    @After fun tearDown() {
        scenario?.close()
    }

    // ---- helpers

    private fun launch(fresh: Boolean = false) {
        val (host, port) = w.hubHost!!.split(":").let { it[0] to (it.getOrNull(1)?.toInt() ?: 8765) }
        val intent = Intent(ctx, MainActivity::class.java).putExtra(MainActivity.EXTRA_TEST_LAYOUT, "a")
        if (fresh) {
            intent.putExtra(MainActivity.EXTRA_TEST_FRESH, true)
        } else {
            intent.putExtra(MainActivity.EXTRA_TEST_HOST, host).putExtra(MainActivity.EXTRA_TEST_PORT, port)
                .putExtra(MainActivity.EXTRA_TEST_TOKEN, w.hubToken)
        }
        scenario = ActivityScenario.launch(intent)
    }

    private fun launchConnected() {
        launch()
        waitConnected(20_000)
    }

    private fun connected() = rule.onAllNodesWithContentDescription("Connection: Connected").fetchSemanticsNodes().isNotEmpty()

    private fun waitConnected(ms: Long) = rule.waitUntil(ms) { connected() }

    private fun waitTag(
        tag: String,
        ms: Long = 10_000,
    ) = rule.waitUntil(ms) { rule.onAllNodesWithTag(tag).fetchSemanticsNodes().isNotEmpty() }

    private fun waitText(
        text: String,
        ms: Long = 10_000,
    ) = rule.waitUntil(ms) { rule.onAllNodesWithText(text, substring = true).fetchSemanticsNodes().isNotEmpty() }

    private fun tap(tag: String) {
        waitTag(tag)
        rule.onAllNodesWithTag(tag).onFirst().performClick()
    }

    private fun probe(caption: String) = assertTrue("the probe window on the TV did not take focus", w.openProbe(caption))

    private fun expectTv(
        what: String,
        since: Int,
        vararg filters: Pair<String, String>,
        timeoutS: Double = 10.0,
    ): JSONObject? {
        val (hit, seen) = w.waitTv(filters.toMap(), since, timeoutS)
        if (hit == null) fail("$what: not seen on the TV within ${timeoutS.toInt()} s. Seen: $seen")
        return hit
    }

    private fun expectHub(
        what: String,
        path: String,
        vararg cond: Pair<String, String>,
        timeoutS: Double = 15.0,
    ) {
        val (ok, last) = w.waitHub(path, cond.toMap(), timeoutS)
        assertTrue("$what: hub $path is $last, wanted ${cond.toMap()}", ok)
    }

    private fun poll(
        ms: Long,
        cond: () -> Boolean,
    ): Boolean {
        val end = System.currentTimeMillis() + ms
        while (System.currentTimeMillis() < end) {
            if (cond()) return true
            Thread.sleep(300)
        }
        return cond()
    }

    private fun ensurePlaying() {
        if (w.hubValue("playback.status") == "playing") return
        w.hubCmd("play", JSONObject().put("url", w.videoUrl).put("mode", "now").put("source", "e2e"))
        w.markPlayed()
        expectHub("the test video plays", "playback.status", "equals" to "playing", timeoutS = 60.0)
    }

    private fun pass(
        name: String,
        detail: String,
        screenshot: Boolean = false,
    ) = w.step(name, "info", detail, screenshot)

    // ---- 0 discovery and pairing (only with --pairing)

    @Test fun t00_discoversAndPairsWithTheCodeFromTheTv() {
        assumeTrue("run with --pairing", w.pairing)
        launch(fresh = true)
        waitText("Pi TV ·", 10_000) // mDNS result "Pi TV · <address>"
        rule.onAllNodesWithText("Pi TV ·", substring = true).onFirst().performClick()
        waitText("Enter the code shown on the TV")
        rule.onNodeWithText("Code").performTextInput("000000")
        rule.onNodeWithText("Pair").performClick()
        waitText("Wrong code") // the app shows the hub's message; the attempts left are in the error details, not the text
        val code = w.pairingCode() ?: return fail("the hub shows no pairing code")
        rule.onNodeWithText("000000").performTextReplacement(code)
        rule.onNodeWithText("Pair").performClick()
        waitConnected(20_000)
        pass("pairing", "paired through the TV code flow", screenshot = true)
    }

    // ---- 1 connection

    @Test fun t01_connectsToTheRealHubAndListsThisDevice() {
        launchConnected()
        tap("settings-button")
        waitText("E2E Android")
    }

    // ---- 2–4 remote keys

    @Test fun t02_dpadKeysReachTheTv() {
        launchConnected()
        probe("Android: D-pad")
        for ((tag, code, gdk) in listOf(
            Triple("dpad-up", "KEY_UP", "Up"),
            Triple("dpad-down", "KEY_DOWN", "Down"),
            Triple("dpad-left", "KEY_LEFT", "Left"),
            Triple("dpad-right", "KEY_RIGHT", "Right"),
            Triple("dpad-ok", "KEY_ENTER", "Return"),
        )) {
            val c = w.cursor()
            tap(tag)
            expectTv("$tag key down", c, "kind" to "key", "code" to code, "value" to "1")
            expectTv("$tag key up", c, "kind" to "key", "code" to code, "value" to "0")
            expectTv("$tag reaches the focused window", c, "kind" to "win.key", "name" to gdk)
        }
        val c = w.cursor()
        tap("back")
        expectTv("Back is Esc", c, "kind" to "key", "code" to "KEY_ESC", "value" to "1")
    }

    @Test fun t03_touchSurfaceSwipesAreArrowsAndTapIsOk() {
        launchConnected()
        probe("Android: touch surface")
        rule.onNodeWithText("Touch").performClick()
        waitTag("touch-surface")
        for ((dir, code) in listOf("right" to "KEY_RIGHT", "left" to "KEY_LEFT", "up" to "KEY_UP", "down" to "KEY_DOWN")) {
            val c = w.cursor()
            rule.onNodeWithTag("touch-surface").performTouchInput {
                when (dir) {
                    "right" -> swipeRight()
                    "left" -> swipeLeft()
                    "up" -> swipeUp()
                    else -> swipeDown()
                }
            }
            expectTv("swipe → $code", c, "kind" to "key", "code" to code, "value" to "1")
        }
        val c = w.cursor()
        rule.onNodeWithTag("touch-surface").performTouchInput { click() }
        expectTv("tap → OK", c, "kind" to "key", "code" to "KEY_ENTER", "value" to "1")
    }

    @Test fun t04_homeAndDesktopChangeWhatTheTvShows() {
        launchConnected()
        tap("home")
        expectHub("Home shows the launcher", "foreground.app", "equals" to "launcher")
        pass("home", "launcher", screenshot = true)
        tap("dock-apps")
        tap("app-desktop")
        expectHub("Desktop shows the desktop", "foreground.app", "equals" to "desktop")
        pass("desktop", "desktop", screenshot = true)
        scenario?.close()
        launchConnected()
        tap("home")
        expectHub("Home returns to the launcher", "foreground.app", "equals" to "launcher")
    }

    // ---- 5 volume (screen and hardware keys)

    @Test fun t05_volumeButtonsChangeTheRealSink() {
        launchConnected()
        val start = w.piVolume()?.first ?: return fail("wpctl reports no volume")
        val (first, second) = if (start > 90) "volume-down" to "volume-up" else "volume-up" to "volume-down"
        val expected = if (start > 90) start - 5 else start + 5
        tap(first)
        assertTrue("$first: PipeWire $start → $expected, is ${w.piVolume()}", poll(5_000) { w.piVolume()?.first == expected })
        tap(second)
        assertTrue("$second: back to $start", poll(5_000) { w.piVolume()?.first == start })
        // Mute is a toggle and the Pi may already be muted (the owner's TV often is), so assert on the flip, not on "muted".
        val startMuted = w.piVolume()?.second ?: return fail("wpctl reports no mute state")
        tap("volume-mute")
        assertTrue("mute toggles the real sink (was muted=$startMuted)", poll(5_000) { w.piVolume()?.second == !startMuted })
        tap("volume-mute")
        assertTrue("mute toggles back to muted=$startMuted", poll(5_000) { w.piVolume()?.second == startMuted })
    }

    @Test fun t06_phoneVolumeKeysStepTheTvVolume() {
        launchConnected()
        val start = w.piVolume()?.first ?: return fail("wpctl reports no volume")
        val inst = InstrumentationRegistry.getInstrumentation()
        val (up, down) = KeyEvent.KEYCODE_VOLUME_UP to KeyEvent.KEYCODE_VOLUME_DOWN
        inst.sendKeyDownUpSync(if (start > 90) down else up)
        val expected = if (start > 90) start - 5 else start + 5
        assertTrue("phone volume key: TV $start → $expected, is ${w.piVolume()}", poll(5_000) { w.piVolume()?.first == expected })
        inst.sendKeyDownUpSync(if (start > 90) up else down)
        assertTrue("and back to $start", poll(5_000) { w.piVolume()?.first == start })
    }

    // ---- 8–10 playback

    @Test fun t07_pastedLinkPlaysOnTheTv() {
        launchConnected()
        w.hubCmd("playback", JSONObject().put("op", "stop"))
        InstrumentationRegistry.getInstrumentation().runOnMainSync {
            ctx.getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("link", "Watch this: ${w.videoUrl}"))
        }
        val t0 = System.currentTimeMillis()
        tap("paste-link")
        w.markPlayed()
        expectHub("yt-dlp + mpv play the pasted link", "playback.status", "equals" to "playing", timeoutS = 60.0)
        pass("handoff", "playing after ${(System.currentTimeMillis() - t0) / 100 / 10.0} s", screenshot = true)
        waitTag("mini-player")
        expectHub("mpv is in front on the TV", "foreground.app", "equals" to "mpv")
    }

    @Test fun t08_nowPlayingControlsRealMpv() {
        ensurePlaying()
        launchConnected()
        tap("mini-player")
        waitTag("seek-forward")
        rule.onAllNodesWithTag("play-pause").onFirst().performClick()
        expectHub("Pause pauses mpv", "playback.paused", "equals" to "true")
        rule.onAllNodesWithTag("play-pause").onFirst().performClick()
        expectHub("Play resumes mpv", "playback.paused", "equals" to "false")

        val before = (w.hubValue("playback.position") as? Number)?.toDouble() ?: 0.0
        rule.onNodeWithTag("seek-forward").performClick()
        expectHub("+10 s seeks mpv forward", "playback.position", "gt" to "${before + 7}")
        rule.onNodeWithTag("seek-back").performClick()
        expectHub("−10 s seeks back", "playback.position", "lt" to "${before + 7}")

        rule.onNodeWithTag("speed-1.25").performClick()
        expectHub("speed 1.25×", "playback.speed", "equals" to "1.25")
        rule.onNodeWithTag("speed-1.0").performClick()
        expectHub("speed back to 1×", "playback.speed", "equals" to "1.0")

        w.hubCmd("play", JSONObject().put("url", w.queueUrl).put("mode", "queue").put("source", "e2e"))
        waitText("1 in queue", 30_000)
        rule.onNodeWithTag("up-next").performScrollTo().performClick()
        waitText("Remove")
        rule.onAllNodesWithText("Remove").onFirst().performClick()
        expectHub("Remove empties the real queue", "playback.queue", "len" to "0")
        rule.waitUntil(5_000) { rule.onAllNodesWithText("Remove").fetchSemanticsNodes().isEmpty() }

        rule.onNodeWithText("Stop").performScrollTo().performClick()
        expectHub("Stop ends playback", "playback.status", "equals" to "idle")
        rule.waitUntil(10_000) { rule.onAllNodesWithTag("mini-player").fetchSemanticsNodes().isEmpty() }
    }

    @Test fun t09_sharedLinkPlaysThroughTheShareSheetTarget() {
        launchConnected() // the share target uses the hub the app is paired with
        scenario?.close()
        w.hubCmd("playback", JSONObject().put("op", "stop"))
        val share =
            Intent(ctx, ShareActivity::class.java).setAction(Intent.ACTION_SEND).setType("text/plain")
                .putExtra(Intent.EXTRA_TEXT, "Look at this ${w.videoUrl} !").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        ctx.startActivity(share)
        waitText("Play now")
        rule.onNodeWithText("Play now").performClick()
        w.markPlayed()
        expectHub("the shared link plays", "playback.status", "equals" to "playing", timeoutS = 60.0)
        expectHub("the hub records the share source", "playback.item.source", "contains" to "android")
        w.hubCmd("playback", JSONObject().put("op", "stop"))
    }

    /** E13-S10: "Open in YouTube" is the first choice for a YouTube link; it opens the app on the TV, and Home silences it. */
    @Test fun t09b_youTubeLinkOpensInTheYouTubeApp() {
        launchConnected()
        scenario?.close()
        w.hubCmd("playback", JSONObject().put("op", "stop"))
        val share =
            Intent(ctx, ShareActivity::class.java).setAction(Intent.ACTION_SEND).setType("text/plain")
                .putExtra(Intent.EXTRA_TEXT, "Look at this ${w.videoUrl} !").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        ctx.startActivity(share)
        waitTag("share-choice-0")
        rule.onNodeWithTag("share-choice-0").assertTextContains("Open in YouTube")
        rule.onNodeWithTag("share-choice-0").performClick()
        expectHub("the YouTube app is in front", "foreground.app", "equals" to "youtube", timeoutS = 40.0)
        assertTrue("the app plays", poll(40_000) { w.piMedia("vacuumtube") == "Playing" })
        w.step(testName.methodName, "info", "YouTube app in front, playing", screenshot = true)
        w.hubCmd("nav", JSONObject().put("to", "home"))
        expectHub("Home brings the launcher back", "foreground.app", "equals" to "launcher", timeoutS = 10.0)
        assertTrue("Home silenced the app", poll(5_000) { w.piMedia("vacuumtube") == "Paused" })
        w.hubCmd("close_app", JSONObject().put("app", "youtube"))
    }

    /**
     * E13-S12: the video of the YouTube app is in Now Playing: the phone's strip pauses and plays it, and a seek lands. An ad at
     * the start of the clip can make this fail; run it again.
     */
    @Test fun t09c_youTubeAppControls() {
        launchConnected()
        w.hubCmd("playback", JSONObject().put("op", "stop"))
        w.hubCmd("play", JSONObject().put("url", w.videoUrl).put("mode", "app").put("source", "e2e"))
        expectHub("the app's video is what plays", "playback.player", "equals" to "app", timeoutS = 60.0)
        expectHub("and it is playing", "playback.status", "equals" to "playing", timeoutS = 30.0)
        waitTag("app-strip-title")
        w.step(testName.methodName, "info", "the strip is up", screenshot = true)
        rule.onNodeWithTag("app-play").performClick()
        assertTrue("the strip paused the app", poll(5_000) { w.piMedia("vacuumtube") == "Paused" })
        w.hubCmd("playback", JSONObject().put("op", "seek_to").put("value", 120))
        expectHub("the position is at 2:00", "playback.position", "gt" to "115", timeoutS = 10.0)
        expectHub("and not past it", "playback.position", "lt" to "125", timeoutS = 5.0)
        rule.onNodeWithTag("app-play").performClick()
        assertTrue("and plays again", poll(5_000) { w.piMedia("vacuumtube") == "Playing" })
        w.hubCmd("nav", JSONObject().put("to", "home"))
        expectHub("Home brings the launcher back", "foreground.app", "equals" to "launcher", timeoutS = 10.0)
        w.hubCmd("close_app", JSONObject().put("app", "youtube"))
    }

    // ---- 11 trackpad

    @Test fun t10_trackpadMovesScrollsClicksAndRightClicks() {
        launchConnected()
        probe("Android: trackpad")
        rule.onNodeWithText("Trackpad").performClick()
        waitTag("trackpad")
        val pad = rule.onNodeWithTag("trackpad")
        for ((dir, axis, sign) in listOf(Triple("right", "dx", 1), Triple("left", "dx", -1), Triple("down", "dy", 1))) {
            val c = w.cursor()
            pad.performTouchInput {
                when (dir) {
                    "right" -> swipe(Offset(width * 0.2f, centerY), Offset(width * 0.8f, centerY), 400)
                    "left" -> swipe(Offset(width * 0.8f, centerY), Offset(width * 0.2f, centerY), 400)
                    else -> swipe(Offset(centerX, height * 0.2f), Offset(centerX, height * 0.8f), 400)
                }
            }
            Thread.sleep(600)
            val total = w.events(c, "motion").sumOf { it.optDouble(axis, 0.0) }
            assertTrue("the TV pointer moves with the finger ($axis total $total)", total * sign > 20)
        }
        var c = w.cursor()
        pad.performTouchInput {
            down(0, Offset(width * 0.4f, centerY + 200f))
            down(1, Offset(width * 0.6f, centerY + 200f))
            repeat(8) {
                moveBy(0, Offset(0f, -40f), 30)
                moveBy(1, Offset(0f, -40f), 30)
            }
            up(0)
            up(1)
        }
        expectTv("two-finger drag scrolls the window on the TV", c, "kind" to "win.scroll")
        c = w.cursor()
        pad.performTouchInput { click() }
        expectTv("tap → left button", c, "kind" to "key", "code" to "BTN_LEFT", "value" to "1")
        expectTv("the click lands in the TV window", c, "kind" to "win.click", "button" to "1")
        c = w.cursor()
        pad.performTouchInput {
            down(0, Offset(width * 0.4f, centerY))
            down(1, Offset(width * 0.6f, centerY))
            advanceEventTime(60)
            up(0)
            up(1)
        }
        expectTv("two-finger tap → right button", c, "kind" to "key", "code" to "BTN_RIGHT", "value" to "1")
        expectTv("the right click lands in the TV window", c, "kind" to "win.click", "button" to "3")
    }

    // ---- 12–13 keyboard

    @Test fun t11_liveKeyboardTypesExactlyOnTheTv() {
        launchConnected()
        probe("Android: keyboard (Live)")
        tap("keyboard")
        waitTag("live-typing-field")
        val field = rule.onNodeWithTag("live-typing-field")
        var c = w.cursor()
        field.performTextInput("zażółć gęślą jaźń")
        expectTv("Polish text arrives exactly", c, "kind" to "win.text", "text" to "zażółć gęślą jaźń", timeoutS = 20.0)
        c = w.cursor()
        field.performTextReplacement("zażółć gęślą jaź")
        expectTv("deleting a letter sends one Backspace", c, "kind" to "win.text", "text" to "zażółć gęślą jaź")
        c = w.cursor()
        field.performImeAction()
        expectTv("Send sends Enter", c, "kind" to "key", "code" to "KEY_ENTER", "value" to "1")
    }

    @Test fun t12_composeSendsTheWholeTextWithEmoji() {
        launchConnected()
        probe("Android: keyboard (Compose)")
        tap("keyboard")
        rule.onNodeWithText("Compose").performClick()
        waitTag("compose-field")
        rule.onNodeWithTag("compose-field").performTextInput("Pi TV ✓ żółw 👍")
        val c = w.cursor()
        tap("compose-send")
        expectTv("Compose text with emoji arrives exactly", c, "kind" to "win.text", "text" to "Pi TV ✓ żółw 👍", timeoutS = 20.0)
    }

    /**
     * Regression (2026-12-18): Brave swallowed the first key wtype sent when it was not an ASCII letter or digit. Live mode
     * sends one character per call, so spaces and Cyrillic were lost, and Compose lost its first character. The probe window
     * on the TV is not Chromium and could not see it, so this reads the text back from a real input in Brave.
     */
    @Test fun t12b_textArrivesInABraveInputInBothModes() {
        launchConnected()
        assertTrue("an input page opens in Brave on the TV", w.openBrowserInput())
        try {
            tap("keyboard")
            waitTag("live-typing-field")
            val live = rule.onNodeWithTag("live-typing-field")
            val liveText = " привет, мир. żółw 1"
            liveText.forEach { live.performTextInput(it.toString()) } // one `text` command per character, as the phone sends them
            val (liveOk, liveGot) = w.browserInputIs(liveText, 20.0)
            assertTrue("Live typing into Brave: wanted '$liveText', the input holds '$liveGot'", liveOk)
            assertTrue("the input page clears", w.clearBrowserInput())

            rule.onNodeWithText("Compose").performClick()
            waitTag("compose-field")
            val composeText = " я.ż привет"
            rule.onNodeWithTag("compose-field").performTextInput(composeText)
            tap("compose-send")
            val (composeOk, composeGot) = w.browserInputIs(composeText, 20.0)
            assertTrue("Compose into Brave: wanted '$composeText', the input holds '$composeGot'", composeOk)
            pass("keyboard in Brave", "Live and Compose arrive exactly", screenshot = true)
        } finally {
            w.closeBrowserInput()
        }
    }

    @Test fun t13_knownBugKb2_backspaceAfterAnEmojiDeletesOneCharacter() {
        // docs/known-bugs.md KB-2: Android counts code points, so 👍🏽 needs two Backspaces here and one on iOS/web.
        // Expected to fail until KB-2 is fixed; it records what the TV does.
        launchConnected()
        probe("Android: KB-2 emoji Backspace")
        tap("keyboard")
        waitTag("live-typing-field")
        val field = rule.onNodeWithTag("live-typing-field")
        var c = w.cursor()
        field.performTextInput("ab👍🏽")
        expectTv("text arrives", c, "kind" to "win.text", "text" to "ab👍🏽", timeoutS = 15.0)
        c = w.cursor()
        field.performTextReplacement("ab")
        Thread.sleep(1500)
        val last = w.events(c, "win.text").lastOrNull()?.optString("text")
        assertEquals("KB-2: deleting 👍🏽 should leave 'ab' on the TV", "ab", last)
    }

    // ---- 14–16 apps, actions, TV & audio

    @Test fun t14_browserLaunchesAndClosesOnThePi() {
        assumeFalse("Brave is already open on the TV; not closing the owner's browser", w.piProc("brave"))
        launchConnected()
        tap("dock-apps")
        tap("app-browser")
        assertTrue("Brave starts on the Pi", poll(30_000) { w.piProc("brave") })
        expectHub("the browser is in front", "foreground.app", "in" to "browser,brave", timeoutS = 30.0)
        pass("browser", "Brave in front", screenshot = true)
        scenario?.close()
        launchConnected()
        tap("dock-apps")
        waitTag("app-browser")
        rule.onAllNodesWithTag("app-browser").onFirst().performTouchInput { longClick() }
        waitText("Close Browser?")
        rule.onNodeWithText("Close").performClick()
        assertTrue("Close closes Brave on the Pi", poll(15_000) { !w.piProc("brave") })
    }

    // E13-S11: a video in a web page. The test page on the Pi plays by itself (muted); a subtitle picked here is on in the page.
    @Test fun t14b_pageVideoTrackMenus() {
        assumeTrue("Brave is already open on the TV; not adding a tab to the owner's browser", !w.piProc("brave"))
        launchConnected()
        try {
            assertTrue("the test page plays in Brave on the TV", w.openPageVideo())
            expectHub("the page video is what plays", "playback.player", "equals" to "page", timeoutS = 10.0)
            tap("mini-player")
            waitTag("track-menu-subtitles")
            rule.onNodeWithTag("track-menu-subtitles").performScrollTo().performClick()
            waitText("Polski")
            rule.onNodeWithText("Polski").performClick()
            assertTrue("the page switched its subtitles", poll(15_000) { w.pageSubtitle() == "Polski" })
            pass(testName.methodName, "Polish subtitles on in the page", screenshot = true)
        } finally {
            w.closePageVideo()
        }
    }

    @Test fun t15_confirmActionAsksFirstAndRunsOnThePi() {
        launchConnected()
        tap("dock-actions")
        // tools/test-e2e.sh adds it for the run, unless the Pi has an actions.yaml of its own.
        assumeTrue("the Pi has no e2e-confirm action", poll(5_000) { rule.onAllNodesWithTag("action-e2e-confirm").fetchSemanticsNodes().isNotEmpty() })
        rule.onNodeWithTag("action-e2e-confirm").performScrollTo().performClick()
        waitText("Run this on the TV?")
        var c = w.cursor()
        rule.onNodeWithText("Cancel").performClick()
        assertNull("Cancel runs nothing", w.waitTv(mapOf("kind" to "hub.action_finished"), c, 3.0).first)
        rule.onNodeWithTag("action-e2e-confirm").performClick()
        waitText("Run this on the TV?")
        c = w.cursor()
        rule.onNodeWithText("Run").performClick()
        expectTv("the action runs on the Pi", c, "kind" to "hub.action_finished", "data.id" to "e2e-confirm", timeoutS = 15.0)
    }

    @Test fun t16_airPlaySwitchStartsAndStopsTheReceiver() {
        launchConnected()
        val initially = w.hubValue("mirroring.airplay.enabled") == true
        tap("dock-tv")
        tap("tile-airplay")
        expectHub("the AirPlay tile toggles the receiver", "mirroring.airplay.enabled", "equals" to "${!initially}")
        assertTrue("uxplay process follows", poll(10_000) { w.piProc("uxplay") == !initially })
        tap("tile-airplay")
        expectHub("and back", "mirroring.airplay.enabled", "equals" to "$initially")
        assertTrue("uxplay process follows back", poll(10_000) { w.piProc("uxplay") == initially })
    }

    // ---- 17–18 resilience

    @Test fun t17_reconnectsAfterTheHubRestarts() {
        launchConnected()
        val r = w.restartHub()
        assertTrue("the hub comes back", r?.optBoolean("up") == true)
        val t0 = System.currentTimeMillis()
        waitConnected(20_000)
        pass("reconnect", "hub restart ${r?.optDouble("seconds")} s, app connected ${(System.currentTimeMillis() - t0) / 100 / 10.0} s after the hub was up")
        probe("Android: after reconnect")
        val c = w.cursor()
        tap("dpad-right")
        expectTv("keys work on the new session", c, "kind" to "key", "code" to "KEY_RIGHT", "value" to "1")
    }

    @Test fun t99_revokedDeviceLeavesTheRemote() {
        launchConnected()
        w.revokeSelf()
        waitText("Pairing removed", 15_000)
        rule.onNodeWithText("OK").performClick()
    }
}
