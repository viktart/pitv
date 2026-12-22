package tv.pitv.app

import android.content.Context
import android.content.Intent
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import org.junit.After
import org.junit.Rule
import org.junit.Test
import java.net.ServerSocket
import kotlin.concurrent.thread

/**
 * E09-S04: a hub that speaks another protocol version gets a screen that says what to update. The "hub" is a few lines in this
 * test that answer every request with its `/api/v1/info`, so nothing else is needed to run it.
 */
class UpdateScreenUiTest {
    @get:Rule val rule = createEmptyComposeRule()
    private var scenario: ActivityScenario<MainActivity>? = null
    private val server = ServerSocket(0)

    @After fun close() {
        scenario?.close()
        server.close()
    }

    private fun hub(
        api: Int,
        minClientApi: Int,
    ) {
        val body = """{"id":"old","name":"Old Pi TV","version":"9.9.9","api":$api,"min_client_api":$minClientApi,"tls":false}"""
        val reply =
            "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: ${body.length}\r\nConnection: close\r\n\r\n$body"
        thread(isDaemon = true) {
            while (!server.isClosed) {
                runCatching {
                    server.accept().use { socket ->
                        val request = socket.getInputStream().bufferedReader()
                        while (!request.readLine().isNullOrEmpty()) Unit
                        socket.getOutputStream().write(reply.toByteArray())
                    }
                }
            }
        }
        val intent =
            Intent(ApplicationProvider.getApplicationContext<Context>(), MainActivity::class.java)
                .putExtra(MainActivity.EXTRA_TEST_HOST, "127.0.0.1")
                .putExtra(MainActivity.EXTRA_TEST_PORT, server.localPort)
                .putExtra(MainActivity.EXTRA_TEST_TOKEN, "not-a-real-token")
                .putExtra(MainActivity.EXTRA_TEST_LAYOUT, "a")
        scenario = ActivityScenario.launch(intent)
    }

    private fun waitForText(text: String) = rule.waitUntil(20_000) { rule.onAllNodesWithText(text).fetchSemanticsNodes().isNotEmpty() }

    @Test fun aHubThatNeedsANewerApp() {
        hub(api = 99, minClientApi = 99)
        waitForText("Update the app")
        rule.onNodeWithTag("incompatible").assertExists()
        rule.onNodeWithText("Try again").assertExists()
        rule.onNodeWithText("Forget this TV").assertExists()
    }

    @Test fun aHubOlderThanThisApp() {
        hub(api = 0, minClientApi = 0)
        waitForText("Update the hub")
    }
}
