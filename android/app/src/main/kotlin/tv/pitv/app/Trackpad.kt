package tv.pitv.app

import android.os.SystemClock
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.material.icons.filled.Mouse
import androidx.compose.material.icons.filled.TouchApp
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalViewConfiguration
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.CustomAccessibilityAction
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.customActions
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import tv.pitv.app.layout.ScrollRepeat
import tv.pitv.app.layout.TouchPoint
import tv.pitv.app.layout.TrackpadGestureMachine
import tv.pitv.app.layout.TrackpadMath
import tv.pitv.core.ButtonAction
import tv.pitv.core.MouseButton

/** What the trackpad reports. Distances are in dp so they feel the same on every screen density. */
interface TrackpadEvents {
    fun move(
        dxDp: Float,
        dyDp: Float,
    )

    fun scroll(
        dxDp: Float,
        dyDp: Float,
    )

    fun tap()

    fun twoFingerTap()

    fun dragBegan()

    fun dragEnded()
}

/**
 * The pointer surface: one finger moves, tap clicks, two fingers scroll, two-finger tap right-clicks, press-and-hold then
 * move drags (FR-INPUT-03). Stateless so it can be tested with a recording [TrackpadEvents].
 */
@Composable
fun TrackpadPad(
    events: TrackpadEvents,
    modifier: Modifier = Modifier,
    showHints: Boolean = true,
    onClick: () -> Unit = {},
    onRightClick: () -> Unit = {},
) {
    val current by rememberUpdatedState(events)
    val slop = LocalViewConfiguration.current.touchSlop
    val shape = RoundedCornerShape(28.dp)
    Box(
        modifier
            .clip(shape)
            .background(Pt.surface)
            .border(1.dp, Pt.border, shape)
            .testTag("trackpad")
            .semantics {
                contentDescription = "Trackpad. Drag to move the pointer, tap to click, two fingers to scroll"
                customActions =
                    listOf(
                        CustomAccessibilityAction("Click") { onClick(); true },
                        CustomAccessibilityAction("Right click") { onRightClick(); true },
                    )
            }
            .pointerInput(Unit) {
                val density = this.density
                val machine =
                    TrackpadGestureMachine(
                        touchSlop = slop,
                        out =
                            object : TrackpadGestureMachine.Output {
                                override fun move(dx: Float, dy: Float) = current.move(dx / density, dy / density)

                                override fun scroll(dx: Float, dy: Float) = current.scroll(dx / density, dy / density)

                                override fun tap() = current.tap()

                                override fun twoFingerTap() = current.twoFingerTap()

                                override fun dragBegan() = current.dragBegan()

                                override fun dragEnded() = current.dragEnded()
                            },
                    )
                awaitEachGesture {
                    val first = awaitFirstDown(requireUnconsumed = false)
                    machine.onTouches(SystemClock.uptimeMillis(), listOf(TouchPoint(first.position.x, first.position.y)))
                    first.consume()
                    while (true) {
                        val wait = machine.msUntilLongPress(SystemClock.uptimeMillis())
                        val event = if (wait != null) withTimeoutOrNull(wait) { awaitPointerEvent() } else awaitPointerEvent()
                        if (event == null) {
                            machine.onTick(SystemClock.uptimeMillis())
                            continue
                        }
                        val pressed = event.changes.filter { it.pressed }
                        machine.onTouches(SystemClock.uptimeMillis(), pressed.map { TouchPoint(it.position.x, it.position.y) })
                        event.changes.forEach { it.consume() }
                        if (pressed.isEmpty()) break
                    }
                }
            },
    ) {
        if (showHints) {
            Column(Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf("1" to "finger moves · tap clicks", "2" to "fingers scroll · tap right-clicks", "↧" to "hold, then move to drag").forEach { (glyph, text) ->
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text(glyph, style = MaterialTheme.typography.bodySmall, color = Pt.textSecondary)
                        Text(text, style = MaterialTheme.typography.bodySmall, color = Pt.textTertiary)
                    }
                }
            }
        }
    }
}

/** The trackpad wired to the hub, with sensitivity, scroll speed and natural scrolling from Settings. */
@Composable
fun TrackpadSurface(
    vm: AppModel,
    modifier: Modifier = Modifier,
    showHints: Boolean = true,
) {
    val sensitivity by vm.ui.sensitivity.collectAsState()
    val scrollSpeed by vm.ui.scrollSpeed.collectAsState()
    val natural by vm.ui.naturalScroll.collectAsState()
    val haptics = LocalHaptics.current
    val events =
        object : TrackpadEvents {
            override fun move(dxDp: Float, dyDp: Float) {
                val (dx, dy) = TrackpadMath.pointerDelta(dxDp.toDouble(), dyDp.toDouble(), sensitivity.toDouble())
                vm.movePointer(dx, dy)
            }

            override fun scroll(dxDp: Float, dyDp: Float) {
                vm.scrollPointer(0.0, TrackpadMath.scrollNotches(dyDp.toDouble(), natural, scrollSpeed.toDouble()))
            }

            override fun tap() {
                haptics.tap()
                vm.click()
            }

            override fun twoFingerTap() {
                haptics.tap(true)
                vm.click(MouseButton.Right)
            }

            override fun dragBegan() {
                haptics.tap(true)
                vm.button(MouseButton.Left, ButtonAction.Down)
            }

            override fun dragEnded() {
                vm.button(MouseButton.Left, ButtonAction.Up)
            }
        }
    TrackpadPad(events, modifier, showHints, onClick = { vm.click() }, onRightClick = { vm.click(MouseButton.Right) })
}

/** Click, right-click and scroll buttons for people who prefer buttons over two-finger gestures. */
@Composable
fun PointerButtons(vm: AppModel) {
    val scrollSpeed by vm.ui.scrollSpeed.collectAsState()
    val enabled = LocalControlsEnabled.current
    val haptics = LocalHaptics.current

    @Composable
    fun Btn(
        label: String,
        tag: String,
        modifier: Modifier,
        content: @Composable () -> Unit,
        action: () -> Unit,
    ) = Surface(
        onClick = {
            haptics.tap()
            action()
        },
        enabled = enabled,
        shape = RoundedCornerShape(14.dp),
        color = Pt.surfaceHigh,
        modifier = modifier.heightIn(min = 48.dp).testTag(tag).semantics { contentDescription = label },
    ) { Box(contentAlignment = Alignment.Center) { content() } }
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Btn("Click", "pointer-click", Modifier.weight(1f), { Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) { Icon(Icons.Filled.TouchApp, null); Text("Click") } }) { vm.click() }
        Btn("Right-click", "pointer-right-click", Modifier.weight(1f), { Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) { Icon(Icons.Filled.Mouse, null); Text("Right-click") } }) { vm.click(MouseButton.Right) }
        listOf(
            Triple("Scroll up", -1.0, Icons.Filled.KeyboardArrowUp),
            Triple("Scroll down", 1.0, Icons.Filled.KeyboardArrowDown),
        ).forEach { (label, direction, icon) ->
            val notch = direction * scrollSpeed.toDouble()
            HoldRepeatButton(
                step = {
                    haptics.tap()
                    vm.scrollPointer(0.0, notch)
                },
                repeatStep = { vm.scrollPointer(0.0, notch * ScrollRepeat.FRACTION) },
                modifier = Modifier.weight(0.5f).heightIn(min = 48.dp).testTag("pointer-${label.lowercase().replace(' ', '-')}")
                    .semantics { contentDescription = label },
            ) { Icon(icon, null) }
        }
    }
}
