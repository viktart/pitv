package tv.pitv.core

import kotlinx.coroutines.delay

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

/** Share-sheet send with the retry policy: retry network errors for [budgetMs], re-resolving the hub once. */
class ShareService(
    private val budgetMs: Long = 10_000,
    private val retryDelayMs: Long = 500,
    private val now: () -> Long = System::currentTimeMillis,
) {
    suspend fun send(
        url: String,
        mode: PlayMode,
        token: String?,
        base: String,
        resolve: (suspend () -> String?)? = null,
        play: suspend (base: String, token: String, req: PlayRequest) -> PlayResponse = { b, t, r -> HubHttp(b, t).play(r) },
    ): ShareOutcome {
        if (token == null) return ShareOutcome.NeedsRepair
        var target = base
        var resolved = false
        val deadline = now() + budgetMs
        while (true) {
            try {
                return ShareOutcome.Sent(play(target, token, PlayRequest(url = url, mode = mode, source = "share-android")))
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
