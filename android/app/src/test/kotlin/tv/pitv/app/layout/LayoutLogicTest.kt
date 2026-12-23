package tv.pitv.app.layout

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import tv.pitv.app.KeyValue
import tv.pitv.core.AppTile
import tv.pitv.core.Foreground
import tv.pitv.core.QuickAction

class MemoryKv : KeyValue {
    private val map = mutableMapOf<String, Any?>()

    override fun getString(key: String) = map[key] as? String

    override fun putString(
        key: String,
        value: String?,
    ) {
        map[key] = value
    }

    override fun getBoolean(
        key: String,
        default: Boolean,
    ) = map[key] as? Boolean ?: default

    override fun putBoolean(
        key: String,
        value: Boolean,
    ) {
        map[key] = value
    }

    override fun getFloat(
        key: String,
        default: Float,
    ) = map[key] as? Float ?: default

    override fun putFloat(
        key: String,
        value: Float,
    ) {
        map[key] = value
    }
}

class RemoteLayoutTest {
    @Test fun argumentsParseNamesAndLetters() {
        assertEquals(RemoteLayout.OneRemote, RemoteLayout.parse("a"))
        assertEquals(RemoteLayout.OneRemote, RemoteLayout.parse("One-Remote"))
        assertEquals(RemoteLayout.Adaptive, RemoteLayout.parse("b"))
        assertEquals(RemoteLayout.ControlCenter, RemoteLayout.parse("Control Center"))
        assertEquals(RemoteLayout.AdaptiveCenter, RemoteLayout.parse("d"))
        assertEquals(RemoteLayout.AdaptiveCenter, RemoteLayout.parse("Adaptive Center"))
        assertEquals(RemoteLayout.Classic, RemoteLayout.parse("classic"))
        assertNull(RemoteLayout.parse("zzz"))
    }

    @Test fun defaultsToOneRemoteAndPersistsChanges() {
        val kv = MemoryKv()
        val store = LayoutStore(kv)
        assertEquals(RemoteLayout.OneRemote, store.layout.value)
        store.set(RemoteLayout.Adaptive)
        assertEquals(RemoteLayout.Adaptive, LayoutStore(kv).layout.value)
    }

    @Test fun launchOverrideIsNotSavedUntilTheUserChoosesOne() {
        val kv = MemoryKv()
        val store = LayoutStore(kv)
        store.useForThisLaunch(RemoteLayout.ControlCenter)
        assertEquals(RemoteLayout.ControlCenter, store.layout.value)
        assertNull(kv.getString(LayoutStore.KEY))
        store.set(RemoteLayout.Classic)
        assertEquals("classic", kv.getString(LayoutStore.KEY))
    }

    @Test fun changeCallbackFiresOnlyOnRealChanges() {
        val seen = mutableListOf<RemoteLayout>()
        val store = LayoutStore(MemoryKv()) { seen += it }
        store.set(RemoteLayout.OneRemote)
        store.set(RemoteLayout.Adaptive)
        store.set(RemoteLayout.Adaptive)
        assertEquals(listOf(RemoteLayout.Adaptive), seen)
    }
}

class TvContextTest {
    private fun fg(app: String) = Foreground(app, "x")

    private val apps =
        listOf(
            AppTile("youtube", "YouTube", "smart_display", "command", false),
            AppTile("web", "Web", "public", "browser", false),
        )

    @Test fun coreForegroundsMapToTheirLayouts() {
        assertEquals(TvContext.Launcher, TvContext.resolve(fg("launcher"), apps))
        assertEquals(TvContext.Player, TvContext.resolve(fg("mpv"), apps))
        assertEquals(TvContext.Browse, TvContext.resolve(fg("desktop"), apps))
        assertEquals(TvContext.Launcher, TvContext.resolve(fg("mirroring"), apps))
        assertEquals(TvContext.Launcher, TvContext.resolve(null, apps))
    }

    @Test fun browsersAndUnknownWindowsGetThePointer() {
        assertEquals(TvContext.Browse, TvContext.resolve(fg("brave"), emptyList()))
        assertEquals(TvContext.Browse, TvContext.resolve(fg("Firefox"), emptyList()))
        assertEquals(TvContext.Browse, TvContext.resolve(fg("unknown"), emptyList()))
        assertEquals(TvContext.Browse, TvContext.resolve(fg("web"), apps))
    }

    @Test fun otherAppsGetTheDpad() {
        assertEquals(TvContext.App, TvContext.resolve(fg("youtube"), apps))
        assertEquals(TvContext.App, TvContext.resolve(fg("something-new"), apps))
    }

    @Test fun headerTitles() {
        assertEquals("YouTube", TvContext.title(fg("youtube"), apps))
        assertEquals("Brave", TvContext.title(fg("brave"), apps))
        assertEquals("Player", TvContext.title(fg("mpv"), apps))
        assertEquals("Brave", TvContext.closableTitle(fg("brave"), apps))
        assertNull(TvContext.closableTitle(fg("launcher"), apps))
        assertNull(TvContext.closableTitle(Foreground("desktop", ""), apps))
        assertNull(TvContext.closableTitle(null, apps))
    }
}

/** Adaptive center: what fills the middle, and which actions get a one-tap chip. */
class AdaptiveCenterTest {
    @Test fun theMiddleFollowsTheTv() {
        assertEquals(MainSurface.Pair(MainSurface.Dpad, MainSurface.Trackpad), MainSurface.pair(TvContext.Launcher, hasMedia = false))
        assertEquals(MainSurface.Pair(MainSurface.Dpad, MainSurface.Trackpad), MainSurface.pair(TvContext.App, hasMedia = false))
        assertEquals(MainSurface.Pair(MainSurface.Trackpad, MainSurface.Dpad), MainSurface.pair(TvContext.Browse, hasMedia = false))
        assertEquals(MainSurface.Pair(MainSurface.Player, MainSurface.Dpad), MainSurface.pair(TvContext.Player, hasMedia = true))
    }

    @Test fun thePlayerOnlyShowsWhenThereIsSomethingInIt() {
        assertEquals(MainSurface.Pair(MainSurface.Dpad, MainSurface.Trackpad), MainSurface.pair(TvContext.Player, hasMedia = false))
        // Playing behind the launcher or in a web page: the mini player shows it, the controls stay.
        assertEquals(MainSurface.Dpad, MainSurface.pair(TvContext.Launcher, hasMedia = true).main)
        assertEquals(MainSurface.Trackpad, MainSurface.pair(TvContext.Browse, hasMedia = true).main)
    }

    @Test fun actionsThatAskFirstGetNoChip() {
        val actions =
            listOf(
                QuickAction(id = "update", title = "Update", icon = "bolt", confirm = false, output = "none"),
                QuickAction(id = "wipe", title = "Wipe", icon = "bolt", confirm = true, output = "none"),
                QuickAction(id = "sys.reboot", title = "Reboot", icon = "bolt", confirm = true, output = "none"),
                QuickAction(id = "sys.airplay-toggle", title = "AirPlay", icon = "bolt", confirm = false, output = "none"),
            )
        assertEquals(listOf("update"), QuickActionList.shortcuts(actions).map { it.id })
        assertEquals(listOf("update", "wipe"), QuickActionList.visible(actions).map { it.id })
    }
}

class LiveTypingTest {
    @Test fun appendingSendsOnlyTheNewText() {
        assertEquals(LiveTyping.Edit(0, "l"), LiveTyping.edit("hel", "hell"))
        assertEquals(LiveTyping.Edit(0, "hi"), LiveTyping.edit("", "hi"))
    }

    @Test fun deletingSendsBackspaces() {
        assertEquals(LiveTyping.Edit(2, ""), LiveTyping.edit("hello", "hel"))
        assertEquals(LiveTyping.Edit(1, ""), LiveTyping.edit("x", ""))
    }

    @Test fun replacingInTheMiddleRewritesFromTheFirstDifference() {
        assertEquals(LiveTyping.Edit(3, "he "), LiveTyping.edit("teh ", "the "))
    }

    @Test fun unchangedIsEmpty() {
        assertTrue(LiveTyping.edit("same", "same").isEmpty)
        assertFalse(LiveTyping.edit("a", "b").isEmpty)
    }

    @Test fun polishLettersAndEmojiCountAsOneBackspace() {
        assertEquals(LiveTyping.Edit(1, ""), LiveTyping.edit("jaźń", "jaź"))
        assertEquals(LiveTyping.Edit(1, ""), LiveTyping.edit("ok 😀", "ok "))
        assertEquals(LiveTyping.Edit(0, "😀"), LiveTyping.edit("ok ", "ok 😀"))
    }

    @Test fun longTextIsChunkedUnderTheHubLimit() {
        val text = "ż".repeat(1200)
        val parts = LiveTyping.chunks(text)
        assertEquals(listOf(500, 500, 200), parts.map { it.length })
        assertTrue(parts.all { it.toByteArray().size <= 4096 })
        assertEquals(text, parts.joinToString(""))
    }
}

class TrackpadMathTest {
    @Test fun slowMovementIsBarelyAmplifiedAndFastIsCapped() {
        assertEquals(1.05, TrackpadMath.pointerDelta(1.0, 0.0, 1.0).first, 0.01)
        assertEquals(3.0, TrackpadMath.pointerDelta(40.0, 0.0, 1.0).first / 40, 0.01)
        assertEquals(
            2 * TrackpadMath.pointerDelta(10.0, 0.0, 1.0).first,
            TrackpadMath.pointerDelta(10.0, 0.0, 2.0).first,
            0.001,
        )
    }

    @Test fun naturalScrollFollowsTheFingers() {
        assertTrue(TrackpadMath.scrollNotches(-48.0, natural = true, speed = 1.0) > 0)
        assertTrue(TrackpadMath.scrollNotches(-48.0, natural = false, speed = 1.0) < 0)
        assertEquals(2.0, TrackpadMath.scrollNotches(-48.0, natural = true, speed = 1.0), 0.001)
        assertEquals(4.0, TrackpadMath.scrollNotches(-48.0, natural = true, speed = 2.0), 0.001)
    }

    @Test fun swipeKeyPicksTheDominantAxisAndTapsAreOk() {
        assertEquals("right", SwipeKey.key(80f, 10f))
        assertEquals("left", SwipeKey.key(-80f, 10f))
        assertEquals("down", SwipeKey.key(5f, 90f))
        assertEquals("up", SwipeKey.key(5f, -90f))
        assertEquals("ok", SwipeKey.key(3f, -4f))
    }
}

class TrackpadGestureMachineTest {
    private class Recorder : TrackpadGestureMachine.Output {
        val events = mutableListOf<String>()
        var moveX = 0f
        var scrollY = 0f

        override fun move(
            dx: Float,
            dy: Float,
        ) {
            moveX += dx
            events += "move"
        }

        override fun scroll(
            dx: Float,
            dy: Float,
        ) {
            scrollY += dy
            events += "scroll"
        }

        override fun tap() {
            events += "tap"
        }

        override fun twoFingerTap() {
            events += "twoFingerTap"
        }

        override fun dragBegan() {
            events += "dragBegan"
        }

        override fun dragEnded() {
            events += "dragEnded"
        }
    }

    private val rec = Recorder()
    private val m = TrackpadGestureMachine(touchSlop = 8f, out = rec)

    @Test fun quickTouchIsATap() {
        m.onTouches(0, listOf(TouchPoint(50f, 50f)))
        m.onTouches(80, emptyList())
        assertEquals(listOf("tap"), rec.events.filter { it != "move" })
        assertEquals(listOf("tap"), rec.events)
    }

    @Test fun oneFingerDragMovesTheWholeDistanceIncludingTheSlop() {
        m.onTouches(0, listOf(TouchPoint(0f, 50f)))
        for (i in 1..10) m.onTouches(i * 10L, listOf(TouchPoint(i * 10f, 50f)))
        m.onTouches(120, emptyList())
        assertTrue(rec.events.all { it == "move" })
        assertEquals(100f, rec.moveX, 0.01f)
    }

    @Test fun twoFingerDragScrollsAndNeverMoves() {
        m.onTouches(0, listOf(TouchPoint(40f, 100f), TouchPoint(80f, 100f)))
        for (i in 1..6) m.onTouches(i * 40L, listOf(TouchPoint(40f, 100f - i * 30f), TouchPoint(80f, 100f - i * 30f)))
        m.onTouches(300, emptyList())
        assertTrue(rec.events.isNotEmpty() && rec.events.all { it == "scroll" })
        assertEquals(-180f, rec.scrollY, 0.01f)
    }

    @Test fun quickTwoFingerTapRightClicks() {
        m.onTouches(0, listOf(TouchPoint(40f, 100f)))
        m.onTouches(30, listOf(TouchPoint(40f, 100f), TouchPoint(80f, 100f)))
        m.onTouches(100, emptyList())
        assertEquals(listOf("twoFingerTap"), rec.events)
    }

    @Test fun holdThenMoveDrags() {
        m.onTouches(0, listOf(TouchPoint(10f, 50f)))
        assertEquals(350L, m.msUntilLongPress(0))
        m.onTick(350)
        for (i in 1..4) m.onTouches(350 + i * 50L, listOf(TouchPoint(10f + i * 20f, 50f)))
        m.onTouches(600, emptyList())
        assertEquals("dragBegan", rec.events.first())
        assertEquals("dragEnded", rec.events.last())
        assertEquals(80f, rec.moveX, 0.01f)
    }

    @Test fun slowTapBecomesAClickViaDrag() {
        m.onTouches(0, listOf(TouchPoint(10f, 50f)))
        m.onTick(400)
        m.onTouches(450, emptyList())
        assertEquals(listOf("dragBegan", "dragEnded"), rec.events)
    }

    @Test fun noLongPressOnceTheFingerMoved() {
        m.onTouches(0, listOf(TouchPoint(10f, 50f)))
        m.onTouches(20, listOf(TouchPoint(30f, 50f)))
        assertNull(m.msUntilLongPress(30))
    }

    @Test fun aSecondFingerLandingDoesNotJumpTheCursor() {
        m.onTouches(0, listOf(TouchPoint(0f, 50f)))
        for (i in 1..3) m.onTouches(i * 10L, listOf(TouchPoint(i * 10f, 50f)))
        val before = rec.moveX
        m.onTouches(40, listOf(TouchPoint(30f, 50f), TouchPoint(200f, 50f)))
        assertEquals(before, rec.moveX, 0.01f)
    }
}
