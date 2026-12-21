package tv.pitv.core

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.withTimeoutOrNull

object ShareUrl {
    private val re = Regex("""https?://[^\s<>"']+""", RegexOption.IGNORE_CASE)

    /** First http(s) URL in shared text, trailing punctuation trimmed. */
    fun extract(text: String): String? {
        val m = re.find(text)?.value ?: return null
        val s = m.trimEnd('.', ',', ';', ':', '!', '?', ')', ']', '}', '>')
        return s.takeIf { it.substringAfter("://").isNotEmpty() }
    }
}

sealed interface ShareOutcome {
    data class Sent(val response: PlayResponse) : ShareOutcome

    data object NeedsRepair : ShareOutcome

    data object Unreachable : ShareOutcome

    data class Rejected(val message: String) : ShareOutcome
}

/** One button of the share dialog. */
data class ShareChoice(val mode: PlayMode, val app: String?, val label: String)

/** Which buttons the share dialog shows, and in which order (E13-S10, ADR-022). The hub decides the order, so iOS, Android and the web client agree. */
object ShareChoices {
    private val now = ShareChoice(PlayMode.Now, null, "Play now")
    private val queue = ShareChoice(PlayMode.Queue, null, "Add to queue")
    private val browser = ShareChoice(PlayMode.Browser, null, "Open in browser")

    /** What a phone shows before the hub has answered, when it does not answer in time, errs, or is an older hub. */
    val classic: List<ShareChoice> = listOf(now, queue, browser)

    /** null (no answer) gives [classic]. Modes this app does not know, and `auto`, are skipped, and so is an `app` option without an app id. */
    fun make(options: PlayOptions?): List<ShareChoice> {
        if (options == null) return classic
        val choices =
            options.options.mapNotNull { o ->
                when (o.mode) {
                    "app" -> o.app?.takeIf { it.isNotEmpty() }?.let { ShareChoice(PlayMode.App, it, "Open in " + (o.title ?: it)) }
                    "now" -> now
                    "queue" -> queue
                    "browser" -> browser
                    else -> null
                }
            }
        return choices.ifEmpty { classic }
    }
}

/** Share-sheet send with the retry policy: retry network errors for [budgetMs], re-resolving the hub once. */
class ShareService(
    private val budgetMs: Long = 10_000,
    private val retryDelayMs: Long = 500,
    private val now: () -> Long = System::currentTimeMillis,
) {
    companion object {
        /** How long the share dialog waits for the hub's list. Measured on a real phone over Wi-Fi: 750 to 950 ms, so 700 ms never made it. */
        const val OPTIONS_WAIT_MS = 2000L
    }

    /**
     * The choices for a link: the hub's list, or null when it is not there in time, errs, or is older and answers 404.
     * One try, no retries: the dialog must not wait for this (it shows [ShareChoices.classic] meanwhile).
     */
    suspend fun options(
        url: String,
        token: String?,
        base: String,
        timeoutMs: Long = OPTIONS_WAIT_MS,
        onFailure: (String) -> Unit = {},
        fetch: suspend (base: String, token: String, url: String) -> PlayOptions = { b, t, u -> HubHttp(b, t, requestTimeoutMs = timeoutMs).playOptions(u) },
    ): PlayOptions? {
        if (token == null) {
            onFailure("no token for this hub")
            return null
        }
        return try {
            withTimeoutOrNull(timeoutMs) { fetch(base, token, url) } ?: run {
                onFailure("no answer within $timeoutMs ms")
                null
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            onFailure(e::class.java.simpleName + (e as? HubClientException)?.let { ": " + it.body.code }.orEmpty())
            null
        }
    }

    suspend fun send(
        url: String,
        mode: PlayMode,
        token: String?,
        base: String,
        resolve: (suspend () -> String?)? = null,
        app: String? = null,
        play: suspend (base: String, token: String, req: PlayRequest) -> PlayResponse = { b, t, r -> HubHttp(b, t).play(r) },
    ): ShareOutcome {
        if (token == null) return ShareOutcome.NeedsRepair
        var target = base
        var resolved = false
        val deadline = now() + budgetMs
        while (true) {
            try {
                return ShareOutcome.Sent(play(target, token, PlayRequest(url = url, mode = mode, source = "share-android", app = app)))
            } catch (e: HubClientException) {
                return if (e.body.code == "unauthorized" || e.body.code == "http_401") ShareOutcome.NeedsRepair else ShareOutcome.Rejected(e.body.message)
            } catch (e: Exception) {
                if (!resolved && resolve != null) {
                    resolved = true
                    resolve()?.let { target = it }
                }
                if (now() >= deadline) return ShareOutcome.Unreachable
                delay(retryDelayMs)
            }
        }
    }
}
