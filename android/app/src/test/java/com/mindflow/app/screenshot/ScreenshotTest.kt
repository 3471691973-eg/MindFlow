package com.mindflow.app.screenshot

import android.app.Application
import android.graphics.Bitmap
import android.graphics.Canvas
import android.os.Looper
import android.view.View
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import com.mindflow.app.R
import com.mindflow.app.core.ui.theme.MindFlowTheme
import com.mindflow.app.feature.chat.ChatScreen
import com.mindflow.app.feature.home.HomeScreen
import com.mindflow.app.feature.home.HomeUiState
import com.mindflow.app.feature.messages.MessagesScreen
import com.mindflow.app.feature.profile.ProfileScreen
import com.mindflow.app.feature.tasks.TasksScreen
import com.mindflow.app.navigation.MindFlowAppScaffold
import com.mindflow.app.navigation.topLevelDestinations
import java.io.File
import java.io.FileOutputStream
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/**
 * Renders the real Compose screens on the JVM (Robolectric native graphics)
 * and writes PNGs to app/build/screenshots.
 *
 * This is a rendering preview, not an emulator/device runtime screenshot.
 */
@RunWith(RobolectricTestRunner::class)
@Config(
    sdk = [35],
    qualifiers = "w411dp-h891dp-xxhdpi",
    application = Application::class,
)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class ScreenshotTest {
    private val outputDir = File("build/screenshots").apply { mkdirs() }

    @Test
    fun home() = render("01-home", 0) {
        HomeScreen(
            uiState = HomeUiState.Success(
                version = "0.1.0",
                environment = "development",
                database = "ok",
            ),
            onCheckConnection = {},
        )
    }

    @Test
    fun messages() = render("02-messages", 1) {
        MessagesScreen()
    }

    @Test
    fun chat() = render("03-chat", 2) {
        ChatScreen()
    }

    @Test
    fun tasks() = render("04-tasks", 3) {
        TasksScreen()
    }

    @Test
    fun profile() = render("05-profile", 4) {
        ProfileScreen()
    }

    private fun render(
        name: String,
        selectedIndex: Int,
        screen: @Composable () -> Unit,
    ) {
        val controller = Robolectric.buildActivity(ComponentActivity::class.java).setup()
        val activity = controller.get()
        activity.setTheme(R.style.Theme_MindFlow)
        val selected = topLevelDestinations[selectedIndex]

        activity.setContent {
            MindFlowTheme {
                MindFlowAppScaffold(
                    isSelected = { it.route == selected.route },
                    onDestinationSelected = {},
                ) { padding ->
                    Box(
                        modifier = Modifier
                            .padding(padding)
                            .fillMaxSize(),
                    ) {
                        screen()
                    }
                }
            }
        }

        shadowOf(Looper.getMainLooper()).idle()
        val decor = activity.window.decorView
        val metrics = activity.resources.displayMetrics
        val width = decor.width.takeIf { it > 0 } ?: metrics.widthPixels
        val height = decor.height.takeIf { it > 0 } ?: metrics.heightPixels
        decor.measure(
            View.MeasureSpec.makeMeasureSpec(width, View.MeasureSpec.EXACTLY),
            View.MeasureSpec.makeMeasureSpec(height, View.MeasureSpec.EXACTLY),
        )
        decor.layout(0, 0, width, height)
        shadowOf(Looper.getMainLooper()).idle()

        val bitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
        decor.draw(Canvas(bitmap))
        FileOutputStream(File(outputDir, "$name.png")).use { stream ->
            bitmap.compress(Bitmap.CompressFormat.PNG, 100, stream)
        }

        controller.pause().stop().destroy()
    }
}
