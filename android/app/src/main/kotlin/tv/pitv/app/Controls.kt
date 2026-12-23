package tv.pitv.app

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.waitForUpOrCancellation
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.KeyboardArrowLeft
import androidx.compose.material.icons.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.positionChange
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.CustomAccessibilityAction
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.customActions
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull
import tv.pitv.app.layout.DPadCaptions
import tv.pitv.app.layout.ScrollRepeat

@Composable
fun SectionLabel(text: String) {
    Text(
        text.uppercase(),
        style = MaterialTheme.typography.labelMedium,
        fontWeight = FontWeight.SemiBold,
        color = Pt.textTertiary,
        modifier = Modifier.semantics { role = Role.Button }.clearAndSetSemantics { contentDescription = text },
    )
}

/** Round icon button, optionally with its label underneath (Back, Home, Keyboard...). */
@Composable
fun RoundIconButton(
    icon: ImageVector,
    label: String,
    modifier: Modifier = Modifier,
    size: Dp = 60.dp,
    prominent: Boolean = false,
    showLabel: Boolean = true,
    tag: String = label,
    onClick: () -> Unit,
) {
    val haptics = LocalHaptics.current
    val enabled = LocalControlsEnabled.current
    Column(modifier, horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Surface(
            onClick = {
                haptics.tap(prominent)
                onClick()
            },
            enabled = enabled,
            shape = CircleShape,
            color = if (prominent) Pt.accent else Pt.surface,
            contentColor = if (prominent) Pt.onAccent else Color.White,
            modifier = Modifier.size(size).testTag(tag).semantics { contentDescription = label },
        ) {
            Box(contentAlignment = Alignment.Center) { Icon(icon, null, Modifier.size(size * 0.42f)) }
        }
        if (showLabel) {
            Text(label, style = MaterialTheme.typography.bodySmall, color = Pt.textSecondary, modifier = Modifier.clearAndSetSemantics { })
        }
    }
}

/** Play/pause that does the right thing for what is on the TV: the player when media is loaded, else the media key. */
@Composable
fun PlayPauseButton(
    vm: AppModel,
    size: Dp = 72.dp,
    showLabel: Boolean = true,
) {
    val pb by vm.playback.collectAsState()
    val label = if (pb.hasMedia) (if (pb.isPlaying) "Pause" else "Play") else "Play/Pause"
    RoundIconButton(
        icon = if (pb.isPlaying) Icons.Filled.Pause else Icons.Filled.PlayArrow,
        label = label,
        size = size,
        prominent = true,
        showLabel = showLabel,
        tag = "play-pause",
    ) { vm.togglePlayPause() }
}

@Composable
private fun ArrowKey(
    key: String,
    icon: ImageVector,
    caption: String?,
    arrow: Dp,
    x: Dp,
    y: Dp,
    onKey: (String) -> Unit,
) {
    val haptics = LocalHaptics.current
    val enabled = LocalControlsEnabled.current
    val spoken = key.replaceFirstChar { it.uppercase() } + if (caption.isNullOrEmpty()) "" else ", $caption"
    Box(Modifier.offset(x, y).size(arrow), contentAlignment = Alignment.Center) {
        Surface(
            onClick = {
                haptics.tap()
                onKey(key)
            },
            enabled = enabled,
            shape = CircleShape,
            color = Color.Transparent,
            contentColor = Color.White,
            modifier = Modifier.fillMaxSize().testTag("dpad-$key").semantics { contentDescription = spoken },
        ) {
            Box(contentAlignment = Alignment.Center) { Icon(icon, null, Modifier.size(arrow * 0.6f)) }
        }
        if (!caption.isNullOrEmpty()) {
            Text(
                caption,
                style = MaterialTheme.typography.labelSmall,
                fontWeight = FontWeight.SemiBold,
                color = Pt.accentText,
                modifier = Modifier.align(Alignment.BottomCenter).offset(y = 14.dp).clearAndSetSemantics { },
            )
        }
    }
}

@Composable
fun DPadControl(
    size: Dp,
    captions: DPadCaptions?,
    onKey: (String) -> Unit,
) {
    val haptics = LocalHaptics.current
    val enabled = LocalControlsEnabled.current
    val arrow = if (size >= 240.dp) 56.dp else 48.dp
    val reach = size / 2 - arrow / 2 - 10.dp
    val ok = size * 0.36f
    Box(
        Modifier.size(size).clip(CircleShape).background(Pt.surface).border(1.dp, Pt.border, CircleShape),
        contentAlignment = Alignment.Center,
    ) {
        ArrowKey("up", Icons.Filled.KeyboardArrowUp, captions?.up, arrow, 0.dp, -reach, onKey)
        ArrowKey("down", Icons.Filled.KeyboardArrowDown, captions?.down, arrow, 0.dp, reach, onKey)
        ArrowKey("left", Icons.Filled.KeyboardArrowLeft, captions?.left, arrow, -reach, 0.dp, onKey)
        ArrowKey("right", Icons.Filled.KeyboardArrowRight, captions?.right, arrow, reach, 0.dp, onKey)
        val okLabel = if (captions?.ok.isNullOrEmpty()) "OK" else "OK, ${captions?.ok}"
        Surface(
            onClick = {
                haptics.tap(true)
                onKey("ok")
            },
            enabled = enabled,
            shape = CircleShape,
            color = Pt.accentFill,
            contentColor = Color.White,
            modifier = Modifier.size(ok).testTag("dpad-ok").semantics { contentDescription = okLabel },
        ) {
            Column(Modifier.fillMaxSize(), verticalArrangement = Arrangement.Center, horizontalAlignment = Alignment.CenterHorizontally) {
                Text("OK", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
                if (!captions?.ok.isNullOrEmpty()) Text(captions?.ok.orEmpty(), style = MaterialTheme.typography.labelSmall, color = Pt.accentText)
            }
        }
    }
}

/**
 * Siri Remote style. Outside the player: swipe = arrow, tap = OK. While a seekable video plays in mpv: slide to scrub,
 * tap the left or right quarter to skip 10 s, tap the middle for OK (E10-S11). The rules live in `TouchRules` (:core).
 */
@Composable
fun TouchSurface(
    modifier: Modifier = Modifier,
    vm: AppModel,
) {
    val haptics = LocalHaptics.current
    val enabled = LocalControlsEnabled.current
    val shape = RoundedCornerShape(28.dp)
    val hub by vm.hubState.collectAsState()
    val scrubsNow = tv.pitv.core.TouchRules.scrubs(hub?.foreground?.app, hub?.playback)
    val target by vm.scrubTarget.collectAsState()
    var delta by remember { mutableStateOf<Double?>(null) }
    var skipLabel by remember { mutableStateOf<Pair<String, Boolean>?>(null) }
    val skips = remember { tv.pitv.core.TouchRules.SkipAccumulator() }
    val currentVm by rememberUpdatedState(vm)
    LaunchedEffect(skipLabel) {
        if (skipLabel != null) {
            kotlinx.coroutines.delay(900)
            skipLabel = null
        }
    }
    Box(
        modifier
            .clip(shape)
            .background(Pt.surface)
            .border(1.dp, Pt.border, shape)
            .testTag("touch-surface")
            .semantics {
                contentDescription = "Touch surface"
                customActions =
                    listOf("OK" to "ok", "Up" to "up", "Down" to "down", "Left" to "left", "Right" to "right").map { (name, key) ->
                        CustomAccessibilityAction(name) {
                            vm.key(key, haptic = false)
                            true
                        }
                    } +
                    if (scrubsNow) {
                        listOf(
                            CustomAccessibilityAction("Forward 10 seconds") {
                                vm.playback("seek", 10.0)
                                true
                            },
                            CustomAccessibilityAction("Back 10 seconds") {
                                vm.playback("seek", -10.0)
                                true
                            },
                        )
                    } else {
                        emptyList()
                    }
            }
            .pointerInput(enabled) {
                if (!enabled) return@pointerInput
                awaitEachGesture {
                    val down = awaitFirstDown()
                    val m = currentVm
                    val state = m.hubState.value
                    val pb = state?.playback
                    val g =
                        tv.pitv.core.TouchRules.Gesture(
                            startX = down.position.x.toDouble() / density,
                            width = size.width.toDouble() / density,
                            scrubbing = tv.pitv.core.TouchRules.scrubs(state?.foreground?.app, pb),
                            startPosition = pb?.position ?: 0.0,
                            duration = pb?.duration ?: 0.0,
                        )
                    val t0 = down.uptimeMillis
                    var lastTick = 0
                    fun apply(a: tv.pitv.core.TouchRules.Action) {
                        when (a) {
                            is tv.pitv.core.TouchRules.Action.ScrubBegin -> {
                                haptics.tap()
                                delta = 0.0
                                m.scrub("begin", a.position)
                            }
                            is tv.pitv.core.TouchRules.Action.ScrubMove -> {
                                delta = a.delta
                                m.scrub("move", a.position)
                            }
                            is tv.pitv.core.TouchRules.Action.ScrubEnd -> {
                                haptics.tap()
                                m.scrub("end", a.position)
                            }
                            tv.pitv.core.TouchRules.Action.ScrubCancel -> m.scrub("cancel")
                            is tv.pitv.core.TouchRules.Action.Seek -> {
                                haptics.tap()
                                m.playback("seek", a.seconds)
                                val sum = skips.add(a.seconds, System.currentTimeMillis() / 1000.0)
                                skipLabel = tv.pitv.core.TouchRules.SkipAccumulator.label(sum) to (sum > 0)
                            }
                            is tv.pitv.core.TouchRules.Action.Key -> {
                                haptics.tap()
                                m.key(a.key, haptic = false)
                            }
                        }
                    }
                    while (true) {
                        val change = awaitPointerEvent().changes.firstOrNull { it.id == down.id } ?: break
                        val total = fingerTravel(down.position, change.position, density)
                        change.consume()
                        val t = (change.uptimeMillis - t0) / 1000.0
                        if (!change.pressed) {
                            g.end(t).forEach(::apply)
                            break
                        }
                        g.update(total.first, total.second, t).forEach(::apply)
                        if (g.isScrubbing) {
                            val n = kotlin.math.floor(g.target / 10).toInt()
                            if (n != lastTick) {
                                lastTick = n
                                haptics.tap(strong = g.target <= 0 || g.target >= (pb?.duration ?: 0.0) - 1)
                            }
                        }
                    }
                    delta = null
                }
            },
        contentAlignment = Alignment.Center,
    ) {
        val live = target
        val d = delta
        if (live != null && d != null) {
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                Text(
                    tv.pitv.core.TouchRules.clockText(live),
                    style = MaterialTheme.typography.displayMedium,
                    fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.testTag("scrub-time"),
                )
                Text(tv.pitv.core.TouchRules.deltaText(d), style = MaterialTheme.typography.titleLarge, color = Pt.textSecondary)
            }
        } else {
            Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text(if (scrubsNow) "Slide to scrub" else "Swipe to move", style = MaterialTheme.typography.titleMedium, color = Pt.textTertiary)
                Text(
                    if (scrubsNow) "Tap the edges to skip 10 s" else "Tap to select",
                    style = MaterialTheme.typography.bodyMedium,
                    color = Pt.textTertiary,
                    textAlign = TextAlign.Center,
                )
            }
        }
        skipLabel?.let { (text, right) ->
            Box(Modifier.fillMaxSize().padding(horizontal = 28.dp), contentAlignment = if (right) Alignment.CenterEnd else Alignment.CenterStart) {
                Text(text, style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.SemiBold, modifier = Modifier.testTag("skip-label"))
            }
        }
    }
}

/** A destructive action that needs a deliberate press-and-hold (power buttons). Accessibility services get an explicit action. */
@Composable
fun HoldToConfirmButton(
    title: String,
    modifier: Modifier = Modifier,
    holdMs: Int = 900,
    onConfirm: () -> Unit,
) {
    val progress = remember { Animatable(0f) }
    val scope = rememberCoroutineScope()
    val haptics = LocalHaptics.current
    val enabled = LocalControlsEnabled.current
    val shape = RoundedCornerShape(14.dp)
    Box(
        modifier
            .clip(shape)
            .background(Pt.dangerFill)
            .testTag("hold-$title")
            .semantics {
                contentDescription = "$title. Press and hold to confirm"
                role = Role.Button
                customActions = listOf(CustomAccessibilityAction("Confirm $title") { onConfirm(); true })
            }
            .pointerInput(enabled) {
                if (!enabled) return@pointerInput
                awaitEachGesture {
                    awaitFirstDown()
                    haptics.tap()
                    val job =
                        scope.launch {
                            progress.animateTo(1f, tween(holdMs, easing = LinearEasing))
                            haptics.tap(true)
                            onConfirm()
                            progress.snapTo(0f)
                        }
                    waitForUpOrCancellation()
                    if (job.isActive) {
                        job.cancel()
                        scope.launch { progress.animateTo(0f, tween(150)) }
                    }
                }
            },
        contentAlignment = Alignment.Center,
    ) {
        Box(Modifier.fillMaxHeight().fillMaxWidth(progress.value).background(Pt.danger.copy(alpha = 0.35f)).align(Alignment.CenterStart))
        Text(
            title,
            style = MaterialTheme.typography.titleSmall,
            fontWeight = FontWeight.SemiBold,
            color = Pt.dangerText,
            textAlign = TextAlign.Center,
            modifier = Modifier.padding(horizontal = 8.dp, vertical = 14.dp).clearAndSetSemantics { },
        )
    }
}

/** How far the finger is from where it touched down, in dp (the rules in `TouchRules` work in dp). It is a distance from the start, never a running sum. */
fun fingerTravel(
    down: Offset,
    now: Offset,
    density: Float,
): Pair<Double, Double> = ((now.x - down.x) / density).toDouble() to ((now.y - down.y) / density).toDouble()

/**
 * A button that acts when pressed and keeps acting while held (scrolling). A tap or a TalkBack activation is one [step];
 * a press that is held does one [step] and then [repeatStep] until it lifts.
 */
@Composable
fun HoldRepeatButton(
    step: () -> Unit,
    repeatStep: () -> Unit,
    modifier: Modifier = Modifier,
    content: @Composable () -> Unit,
) {
    val source = remember { MutableInteractionSource() }
    val pressed by source.collectIsPressedAsState()
    var stepped by remember { mutableStateOf(false) } // this press already did its first step
    val currentStep by rememberUpdatedState(step)
    val currentRepeat by rememberUpdatedState(repeatStep)
    LaunchedEffect(pressed) {
        if (!pressed) return@LaunchedEffect
        delay(ScrollRepeat.DELAY_MS)
        stepped = true
        currentStep()
        withTimeoutOrNull(ScrollRepeat.MAX_MS) {
            while (true) {
                delay(ScrollRepeat.EVERY_MS)
                currentRepeat()
            }
        }
    }
    Surface(
        onClick = {
            if (!stepped) currentStep()
            stepped = false
        },
        enabled = LocalControlsEnabled.current,
        interactionSource = source,
        shape = RoundedCornerShape(14.dp),
        color = Pt.surfaceHigh,
        modifier = modifier,
    ) { Box(contentAlignment = Alignment.Center) { content() } }
}
