package tv.pitv.app.layout

import android.content.Context
import android.content.Intent
import androidx.core.content.pm.ShortcutInfoCompat
import androidx.core.content.pm.ShortcutManagerCompat
import androidx.core.graphics.drawable.IconCompat
import tv.pitv.app.ActionActivity
import tv.pitv.app.MainActivity
import tv.pitv.app.R

/**
 * Launcher quick actions (long-press the app icon): one per layout, the current one marked with a check mark and
 * "(current)". They are pushed as dynamic shortcuts, so the share-target shortcut the hub list publishes is left alone.
 */
object LayoutShortcuts {
    const val ACTION_SET_LAYOUT = "tv.pitv.app.action.SET_LAYOUT"
    const val EXTRA_LAYOUT = "tv.pitv.app.extra.LAYOUT"

    fun iconFor(layout: RemoteLayout): Int =
        when (layout) {
            RemoteLayout.OneRemote -> R.drawable.ic_layout_a
            RemoteLayout.Adaptive -> R.drawable.ic_layout_b
            RemoteLayout.ControlCenter, RemoteLayout.Classic -> R.drawable.ic_layout_c
            RemoteLayout.AdaptiveCenter -> R.drawable.ic_layout_d
        }

    /** The label shown for a layout shortcut: marks the current one. */
    fun longLabel(
        layout: RemoteLayout,
        current: RemoteLayout,
    ) = if (layout == current) "${layout.title} (current)" else "${layout.title} · ${layout.shortSummary}"

    fun refresh(
        context: Context,
        current: RemoteLayout,
    ) {
        runCatching {
            RemoteLayout.concepts.forEachIndexed { rank, layout ->
                val info =
                    ShortcutInfoCompat.Builder(context, "layout-${layout.id}")
                        .setShortLabel(layout.title)
                        .setLongLabel(longLabel(layout, current))
                        .setIcon(IconCompat.createWithResource(context, if (layout == current) R.drawable.ic_shortcut_check else iconFor(layout)))
                        .setRank(rank)
                        .setIntent(
                            Intent(context, MainActivity::class.java)
                                .setAction(ACTION_SET_LAYOUT)
                                .putExtra(EXTRA_LAYOUT, layout.id),
                        )
                        .build()
                ShortcutManagerCompat.pushDynamicShortcut(context, info)
            }
        }
    }

    /** Offers to pin a one-tap Play/Pause or Home icon to the home screen (they run [ActionActivity] with no UI). */
    fun requestPin(
        context: Context,
        action: String,
    ): Boolean {
        val (id, label, icon) =
            when (action) {
                ActionActivity.ACTION_PLAY_PAUSE -> Triple("pin-playpause", "Play/Pause", R.drawable.ic_shortcut_playpause)
                ActionActivity.ACTION_HOME -> Triple("pin-home", "Pi TV home", R.drawable.ic_shortcut_home)
                else -> return false
            }
        if (!ShortcutManagerCompat.isRequestPinShortcutSupported(context)) return false
        val info =
            ShortcutInfoCompat.Builder(context, id)
                .setShortLabel(label)
                .setLongLabel("$label on the TV")
                .setIcon(IconCompat.createWithResource(context, icon))
                .setIntent(Intent(context, ActionActivity::class.java).setAction(action))
                .build()
        return ShortcutManagerCompat.requestPinShortcut(context, info, null)
    }
}
