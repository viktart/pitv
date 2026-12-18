package tv.pitv.app

import androidx.compose.foundation.border
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.dp
import tv.pitv.app.layout.LiveTyping

private class Shortcut(val title: String, val spoken: String, val key: String, val combo: Boolean = false)

private val shortcutKeys =
    listOf(
        Shortcut("Esc", "Escape", "esc"),
        Shortcut("Tab", "Tab", "tab"),
        Shortcut("Enter", "Enter", "enter"),
        Shortcut("⌫", "Backspace", "backspace"),
        Shortcut("←", "Left", "left"),
        Shortcut("→", "Right", "right"),
        Shortcut("↑", "Up", "up"),
        Shortcut("↓", "Down", "down"),
        Shortcut("F11", "F11", "f11"),
        Shortcut("Ctrl+L", "Control L", "ctrl+l", combo = true),
        Shortcut("Ctrl+T", "Control T", "ctrl+t", combo = true),
        Shortcut("Ctrl+W", "Control W", "ctrl+w", combo = true),
        Shortcut("Alt+←", "Alt Left", "alt+left", combo = true),
    )

/** Special keys and shortcuts, as on the Pi (FR-INPUT-04). */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ShortcutKeys(
    vm: AppModel,
    scrolling: Boolean = false,
    modifier: Modifier = Modifier,
) {
    val haptics = LocalHaptics.current
    val enabled = LocalControlsEnabled.current
    val chips: @Composable () -> Unit = {
        shortcutKeys.forEach { k ->
            Surface(
                onClick = {
                    haptics.tap()
                    if (k.combo) vm.combo(k.key) else vm.key(k.key, haptic = false)
                },
                enabled = enabled,
                shape = RoundedCornerShape(10.dp),
                color = Pt.surfaceHigh,
                modifier = Modifier.heightIn(min = 48.dp).testTag("key-${k.key}").semantics { contentDescription = k.spoken },
            ) {
                Box(Modifier.padding(horizontal = 14.dp), contentAlignment = Alignment.Center) {
                    Text(k.title, style = MaterialTheme.typography.titleSmall, fontWeight = FontWeight.SemiBold, maxLines = 1, softWrap = false)
                }
            }
        }
    }
    if (scrolling) {
        Row(modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) { chips() }
    } else {
        FlowRow(modifier, horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) { chips() }
    }
}

/** A text field whose edits go to the TV as you type: insertions as `text`, deletions as Backspace. */
@Composable
fun LiveTypingField(
    vm: AppModel,
    modifier: Modifier = Modifier,
    focusRequester: FocusRequester? = null,
    placeholder: String = "Type here, it appears on the TV",
) {
    var text by remember { mutableStateOf("") }
    OutlinedTextField(
        value = text,
        onValueChange = { new ->
            vm.typeEdit(LiveTyping.edit(text, new))
            text = new
        },
        placeholder = { Text(placeholder) },
        singleLine = true,
        keyboardOptions = KeyboardOptions(autoCorrectEnabled = false, capitalization = KeyboardCapitalization.None, imeAction = ImeAction.Send),
        keyboardActions = KeyboardActions(onSend = { vm.key("enter", haptic = false) }),
        modifier = modifier.then(if (focusRequester != null) Modifier.focusRequester(focusRequester) else Modifier).testTag("live-typing-field"),
    )
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun KeyboardSheet(
    vm: AppModel,
    onDismiss: () -> Unit,
) {
    val mode by vm.ui.keyboardMode.collectAsState()
    var text by remember { mutableStateOf("") }
    val focus = remember { FocusRequester() }
    val live = mode == "live"
    LaunchedEffect(mode) { runCatching { focus.requestFocus() } }
    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true), containerColor = Pt.background) {
        // Scrolls inside the space above the IME. Without it, content taller than that space (a tall keyboard with clipboard
        // chips) makes the sheet and the IME inset feed each other, and the sheet bounces forever.
        Column(Modifier.imePadding().verticalScroll(rememberScrollState()).testTag("keyboard-sheet-content").padding(horizontal = 20.dp).padding(bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
            Text("Keyboard", style = MaterialTheme.typography.titleLarge)
            SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth().testTag("keyboard-mode")) {
                listOf("live" to "Live", "compose" to "Compose").forEachIndexed { i, (id, label) ->
                    SegmentedButton(
                        selected = mode == id,
                        onClick = {
                            text = ""
                            vm.ui.setKeyboardMode(id)
                        },
                        shape = SegmentedButtonDefaults.itemShape(i, 2),
                    ) { Text(label) }
                }
            }
            val shape = RoundedCornerShape(18.dp)
            Column(
                Modifier.fillMaxWidth().border(1.dp, Pt.accent.copy(alpha = 0.4f), shape).padding(14.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Text(
                    if (live) "● Typing on ${vm.hub.collectAsState().value?.name ?: "Pi TV"}" else "Compose",
                    style = MaterialTheme.typography.labelMedium,
                    color = if (live) Pt.ok else Pt.textSecondary,
                )
                if (live) {
                    LiveTypingField(vm, Modifier.fillMaxWidth(), focus)
                } else {
                    OutlinedTextField(
                        value = text,
                        onValueChange = { text = it },
                        placeholder = { Text("Type here, then Send") },
                        maxLines = 5,
                        modifier = Modifier.fillMaxWidth().focusRequester(focus).testTag("compose-field"),
                    )
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
                        Button(
                            {
                                vm.typeText(text)
                                text = ""
                            },
                            Modifier.heightIn(min = 48.dp).testTag("compose-send"),
                            enabled = text.isNotEmpty(),
                        ) { Text("Send") }
                    }
                }
            }
            Text(
                if (live) "Every key goes to the TV as you type; delete sends Backspace." else "Write first, then send it all at once.",
                style = MaterialTheme.typography.bodySmall,
                color = Pt.textTertiary,
            )
            ShortcutKeys(vm)
            Box(Modifier.size(1.dp))
        }
    }
}
