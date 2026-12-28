package tv.pitv.app.media

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.drawable.Icon
import android.media.MediaMetadata
import android.media.session.MediaSession
import android.media.VolumeProvider
import android.media.session.PlaybackState
import android.os.Build
import android.os.IBinder
import androidx.core.content.ContextCompat
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import okhttp3.Request
import tv.pitv.app.MainActivity
import tv.pitv.app.R
import tv.pitv.app.SecureStore
import tv.pitv.core.ConnectionState
import tv.pitv.core.HubClient
import tv.pitv.core.HubEvent
import tv.pitv.core.HubHttp
import tv.pitv.core.isHubPicture
import tv.pitv.core.OkHttpTransport
import tv.pitv.core.Pinning
import tv.pitv.core.defaultOkHttp

/**
 * The ongoing media-style notification with play/pause, ±10 s and the Pi's volume (FR-APP-09, FR-APP-12, E10-S10).
 *
 * It is a foreground service because the controls matter most when the phone is locked or the app is closed, and then
 * Android would otherwise freeze the app's own connection. The service keeps its own connection to the hub (a hello and one
 * small event a second), so it keeps working after the activity is gone. [tv.pitv.app.AppModel] starts it when the phone is
 * connected and something is loaded; the service stops itself when playback ends, the hub is unreachable for
 * [GIVE_UP_AFTER_MS], the pairing is revoked, or the notification is swiped away. A tap on a button works from a cold
 * process too, because the button's intent starts this service.
 */
class MediaControlService : Service() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private var pictures: HubHttp? = null
    private var client: HubClient? = null
    private var session: MediaSession? = null
    private var hubName = "Pi TV"
    private var now: NowPlaying? = null
    private var art: Bitmap? = null
    private var artUrl: String? = null
    private var artJob: Job? = null
    private var giveUpJob: Job? = null
    private var foregroundStarted = false
    private var lastPostedWithArt = false

    private val remoteVolume =
        object : VolumeProvider(VOLUME_CONTROL_ABSOLUTE, 100, 50) {
            override fun onSetVolumeTo(volume: Int) = volume("set", clampVolume(volume))

            override fun onAdjustVolume(direction: Int) {
                volumeStepFor(direction)?.let { volume("step", it) }
            }
        }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(
            NotificationChannel(CHANNEL_ID, "Playback controls", NotificationManager.IMPORTANCE_LOW).apply {
                description = "Play, pause and skip on the TV from the notification shade and lock screen"
                setShowBadge(false)
                lockscreenVisibility = Notification.VISIBILITY_PUBLIC
            },
        )
        session =
            MediaSession(this, "PiTV").apply {
                setCallback(
                    object : MediaSession.Callback() {
                        override fun onPlay() = playback("play")

                        override fun onPause() = playback("pause")

                        override fun onRewind() = playback("seek", -SEEK_STEP_SECONDS.toDouble())

                        override fun onFastForward() = playback("seek", SEEK_STEP_SECONDS.toDouble())

                        override fun onSeekTo(pos: Long) = playback("seek_to", clampSeek(pos, now?.durationMs))

                        override fun onCustomAction(
                            action: String,
                            extras: android.os.Bundle?,
                        ) {
                            press(action)
                        }
                    },
                )
                // The phone's volume keys control the Pi while this session is the active one, also on the lock screen and with the
                // screen off (the same mechanism a Cast sender uses). The phone's own volume does not move.
                setPlaybackToRemote(remoteVolume)
                isActive = true
            }
    }

    override fun onStartCommand(
        intent: Intent?,
        flags: Int,
        startId: Int,
    ): Int {
        if (intent?.action == ACTION_STOP) {
            shutdown()
            return START_NOT_STICKY
        }
        // Started with startForegroundService (or a notification button after the process died): Android wants this within 5 s.
        showForeground()
        if (!ensureConnected()) return START_NOT_STICKY
        intent?.action?.let(::press)
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        client?.stop()
        session?.release()
        scope.cancel()
        super.onDestroy()
    }

    // ---- hub

    /** False (and the service stops) when no hub is paired. */
    private fun ensureConnected(): Boolean {
        if (client != null) return true
        val store = SecureStore(this)
        val hub = store.hub() ?: store.hubs().firstOrNull()
        val token = hub?.let { store.token(it.id) }
        if (hub == null || token == null) {
            shutdown()
            return false
        }
        hubName = hub.name
        pictures = HubHttp(hub.httpBase, token, Pinning.pinnedClient(defaultOkHttp(), hub.tlsFingerprint))
        val c = HubClient(scope, OkHttpTransport(Pinning.pinnedClient(defaultOkHttp(), hub.tlsFingerprint)), hub.wsUrl, token)
        client = c
        c.start()
        scope.launch {
            c.events.collect { e ->
                if (e is HubEvent.Playback) onPlayback(e.state)
                if (e is HubEvent.Volume) remoteVolume.currentVolume = e.state.level.coerceIn(0, 100)
            }
        }
        scope.launch {
            c.state.collect { s ->
                when (s) {
                    is ConnectionState.Connected -> {
                        giveUpJob?.cancel()
                        remoteVolume.currentVolume = s.hello.state.volume.level.coerceIn(0, 100)
                        onPlayback(s.hello.state.playback)
                    }
                    ConnectionState.Unauthorized -> shutdown()
                    ConnectionState.Disconnected -> scheduleGiveUp()
                    ConnectionState.Connecting -> Unit
                }
            }
        }
        return true
    }

    private fun scheduleGiveUp() {
        if (giveUpJob?.isActive == true) return
        giveUpJob =
            scope.launch {
                delay(GIVE_UP_AFTER_MS)
                shutdown()
            }
    }

    private fun playback(
        op: String,
        value: Double? = null,
    ) {
        val c = client ?: return
        scope.launch {
            // A button pressed on a cold process starts the connection first; wait briefly for the hello.
            withTimeoutOrNull(CONNECT_WAIT_MS) { c.state.first { it is ConnectionState.Connected } } ?: return@launch
            runCatching { c.send("playback", buildJsonObject { put("op", op); value?.let { put("value", it) } }) }
        }
    }

    /** A button of the card, whether the system used the notification's or the media session's. */
    private fun press(action: String) {
        when (action) {
            ACTION_TOGGLE -> playback("toggle")
            ACTION_BACK -> playback("seek", -SEEK_STEP_SECONDS.toDouble())
            ACTION_FORWARD -> playback("seek", SEEK_STEP_SECONDS.toDouble())
            ACTION_VOLUME_DOWN -> volume("step", -VOLUME_STEP_PERCENT)
            ACTION_VOLUME_UP -> volume("step", VOLUME_STEP_PERCENT)
        }
    }

    private fun volume(
        op: String,
        value: Int,
    ) {
        val c = client ?: return
        scope.launch {
            withTimeoutOrNull(CONNECT_WAIT_MS) { c.state.first { it is ConnectionState.Connected } } ?: return@launch
            runCatching { c.send("volume", buildJsonObject { put("op", op); put("value", value) }) }
        }
    }

    private fun onPlayback(state: tv.pitv.core.PlaybackState) {
        val next = state.toNowPlaying(hubName)
        if (next == null) {
            shutdown()
            return
        }
        val old = now
        now = next
        updateArt(next.thumbnailUrl)
        updateSession(next, withMetadata = old == null || old.title != next.title || old.durationMs != next.durationMs)
        if (needsRepost(old, next, hadArt = lastPostedWithArt, hasArt = art != null)) post()
    }

    // ---- media session and notification

    private fun updateSession(
        n: NowPlaying,
        withMetadata: Boolean,
    ) {
        val s = session ?: return
        if (withMetadata) {
            s.setMetadata(
                MediaMetadata.Builder()
                    .putString(MediaMetadata.METADATA_KEY_TITLE, n.title)
                    .putString(MediaMetadata.METADATA_KEY_ARTIST, "On $hubName")
                    .putLong(MediaMetadata.METADATA_KEY_DURATION, n.durationMs ?: -1L)
                    .apply { art?.let { putBitmap(MediaMetadata.METADATA_KEY_ALBUM_ART, it) } }
                    .build(),
            )
        }
        var actions =
            PlaybackState.ACTION_PLAY or PlaybackState.ACTION_PAUSE or PlaybackState.ACTION_PLAY_PAUSE or
                PlaybackState.ACTION_REWIND or PlaybackState.ACTION_FAST_FORWARD
        if (n.seekable) actions = actions or PlaybackState.ACTION_SEEK_TO
        s.setPlaybackState(
            PlaybackState.Builder()
                .setActions(actions)
                .apply { CardButton.session.forEach { addCustomAction(intentAction(it), it.title, icon(it, playing = false)) } }
                .setState(
                    when (n.status) {
                        NowPlaying.Status.Loading -> PlaybackState.STATE_BUFFERING
                        NowPlaying.Status.Playing -> PlaybackState.STATE_PLAYING
                        NowPlaying.Status.Paused -> PlaybackState.STATE_PAUSED
                    },
                    if (n.live) PlaybackState.PLAYBACK_POSITION_UNKNOWN else n.positionMs,
                    if (n.playing) n.speed else 0f,
                )
                .build(),
        )
    }

    private fun showForeground() {
        val n = build()
        if (foregroundStarted) {
            getSystemService(NotificationManager::class.java).notify(NOTIFICATION_ID, n)
        } else {
            startForeground(NOTIFICATION_ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK)
            foregroundStarted = true
        }
        lastPostedWithArt = art != null
    }

    private fun post() = showForeground()

    private fun build(): Notification {
        val n = now
        val playing = n?.playing == true
        val session = session
        val builder =
            Notification.Builder(this, CHANNEL_ID)
                .setSmallIcon(R.drawable.ic_stat_tv)
                .setContentTitle(n?.title ?: "Pi TV")
                .setContentText(if (n == null) "Connecting to the TV…" else "On $hubName")
                .setOnlyAlertOnce(true)
                .setShowWhen(false)
                .setCategory(Notification.CATEGORY_TRANSPORT)
                .setVisibility(Notification.VISIBILITY_PUBLIC)
                .setOngoing(playing)
                .setContentIntent(PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), IMMUTABLE_UPDATE))
                .setDeleteIntent(servicePending(ACTION_STOP))
        CardButton.entries.forEach { button ->
            val title = if (button == CardButton.PlayPause && playing) "Pause" else button.title
            builder.addAction(action(icon(button, playing), title, intentAction(button)))
        }
        // Show the controls at once on Android 12+, instead of after a delay.
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) builder.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE)
        art?.let { builder.setLargeIcon(it) }
        builder.setStyle(
            Notification.MediaStyle()
                .setShowActionsInCompactView(*CardButton.compact)
                .apply { if (session != null) setMediaSession(session.sessionToken) },
        )
        return builder.build()
    }

    private fun action(
        icon: Int,
        title: String,
        action: String,
    ) = Notification.Action.Builder(Icon.createWithResource(this, icon), title, servicePending(action)).build()

    private fun icon(
        button: CardButton,
        playing: Boolean,
    ) = when (button) {
        CardButton.VolumeDown -> R.drawable.ic_notif_volume_down
        CardButton.Back -> R.drawable.ic_notif_replay10
        CardButton.PlayPause -> if (playing) R.drawable.ic_notif_pause else R.drawable.ic_notif_play
        CardButton.Forward -> R.drawable.ic_notif_forward10
        CardButton.VolumeUp -> R.drawable.ic_notif_volume_up
    }

    private fun intentAction(button: CardButton) =
        when (button) {
            CardButton.VolumeDown -> ACTION_VOLUME_DOWN
            CardButton.Back -> ACTION_BACK
            CardButton.PlayPause -> ACTION_TOGGLE
            CardButton.Forward -> ACTION_FORWARD
            CardButton.VolumeUp -> ACTION_VOLUME_UP
        }

    private fun servicePending(action: String): PendingIntent =
        PendingIntent.getService(
            this,
            action.hashCode(),
            Intent(this, MediaControlService::class.java).setAction(action),
            IMMUTABLE_UPDATE,
        )

    /** Loads the poster once per URL, off the main thread; a failure just leaves the notification without a picture. */
    private fun updateArt(url: String?) {
        if (url == artUrl) return
        artUrl = url
        art = null
        artJob?.cancel()
        if (url == null) return
        artJob =
            scope.launch {
                val bitmap =
                    withContext(Dispatchers.IO) {
                        runCatching {
                            // A path on the hub (the YouTube app's picture) needs the token; a web address is fetched as it is.
                            val bytes =
                                if (isHubPicture(url)) {
                                    pictures?.picture(url)
                                } else {
                                    defaultOkHttp().newCall(Request.Builder().url(url).build()).execute().use { r ->
                                        if (r.isSuccessful) r.body?.bytes() else null
                                    }
                                }
                            bytes?.let { BitmapFactory.decodeByteArray(it, 0, it.size) }
                        }.getOrNull()
                    }
                if (bitmap != null && artUrl == url) {
                    art = bitmap
                    now?.let { updateSession(it, withMetadata = true) }
                    post()
                }
            }
    }

    private fun shutdown() {
        client?.stop()
        client = null
        giveUpJob?.cancel()
        artJob?.cancel()
        if (foregroundStarted) stopForeground(STOP_FOREGROUND_REMOVE)
        foregroundStarted = false
        stopSelf()
    }

    companion object {
        const val CHANNEL_ID = "playback"
        const val NOTIFICATION_ID = 7
        const val ACTION_TOGGLE = "tv.pitv.app.media.TOGGLE"
        const val ACTION_BACK = "tv.pitv.app.media.BACK"
        const val ACTION_FORWARD = "tv.pitv.app.media.FORWARD"
        const val ACTION_STOP = "tv.pitv.app.media.STOP"
        const val ACTION_VOLUME_DOWN = "tv.pitv.app.media.VOLUME_DOWN"
        const val ACTION_VOLUME_UP = "tv.pitv.app.media.VOLUME_UP"
        private const val IMMUTABLE_UPDATE = PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        private const val GIVE_UP_AFTER_MS = 60_000L
        private const val CONNECT_WAIT_MS = 5_000L

        /** Starts the notification. Android refuses this from the background; that just means no notification this time. */
        fun start(context: Context) {
            runCatching { ContextCompat.startForegroundService(context, Intent(context, MediaControlService::class.java)) }
        }

        fun stop(context: Context) {
            runCatching { context.startService(Intent(context, MediaControlService::class.java).setAction(ACTION_STOP)) }
        }
    }
}
