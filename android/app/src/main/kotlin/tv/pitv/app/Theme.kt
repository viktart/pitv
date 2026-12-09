package tv.pitv.app

import android.view.HapticFeedbackConstants
import android.view.View
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.compositionLocalOf
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color

/** Design tokens shared with the iOS app (dark first, same palette), so both apps look like the same product. */
object Pt {
    val background = Color(0xFF0F121A)
    val surface = Color(0xFF1C212E)
    val surfaceHigh = Color(0xFF252B3B)
    val border = Color(0xFF2E3547)
    val accent = Color(0xFF5C9EFF)
    val onAccent = Color(0xFF0B1426)
    val accentFill = Color(0xFF2B3B5C)
    val accentText = Color(0xFF8FB8FF)
    val danger = Color(0xFFFF5959)
    val dangerFill = Color(0xFF2A1A1E)
    val dangerText = Color(0xFFFF9B9B)
    val ok = Color(0xFF59D98C)
    val warn = Color(0xFFFFB547)
    val warnFill = Color(0xFF1F1B14)
    val textSecondary = Color(0xFFA3ACBF)
    val textTertiary = Color(0xFF8A94A8)
}

@Composable
fun PiTvTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme =
            darkColorScheme(
                primary = Pt.accent,
                onPrimary = Pt.onAccent,
                secondaryContainer = Pt.accentFill,
                onSecondaryContainer = Pt.accentText,
                background = Pt.background,
                onBackground = Color.White,
                surface = Pt.background,
                onSurface = Color.White,
                surfaceVariant = Pt.surface,
                onSurfaceVariant = Pt.textSecondary,
                surfaceContainer = Pt.surface,
                surfaceContainerHigh = Pt.surfaceHigh,
                surfaceContainerHighest = Pt.surfaceHigh,
                outline = Pt.border,
                outlineVariant = Pt.border,
                error = Pt.danger,
            ),
        content = content,
    )
}

/** Haptic feedback that respects the app's own Haptic feedback switch. */
class Haptics(private val view: View?, private val enabled: () -> Boolean) {
    fun tap(strong: Boolean = false) {
        if (!enabled()) return
        view?.performHapticFeedback(if (strong) HapticFeedbackConstants.LONG_PRESS else HapticFeedbackConstants.VIRTUAL_KEY)
    }
}

val LocalHaptics = staticCompositionLocalOf { Haptics(null) { false } }

/** False while the hub is unreachable: the controls stop responding so a queued press can't fire when it comes back. */
val LocalControlsEnabled = compositionLocalOf { true }
