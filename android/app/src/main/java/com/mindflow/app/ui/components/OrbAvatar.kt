package com.mindflow.app.ui.components

import android.content.Context
import android.graphics.ColorMatrix
import android.graphics.ColorMatrixColorFilter
import android.graphics.RenderEffect
import android.os.Build
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutLinearInEasing
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import app.rive.runtime.kotlin.RiveAnimationView
import app.rive.runtime.kotlin.core.Rive
import kotlinx.coroutines.delay
import kotlin.math.min

/**
 * AI 形象入口：
 * - 如果 res/raw/orb.riv 存在，用 Rive 运行时播放；
 * - 不存在时回落到 AGSL 版本（AssistantOrb）。
 *
 * 目前使用 ai-elements Persona 的 obsidian 视觉（Apache-2.0），
 * 状态机 "default"，常驻 thinking 状态作为待机；眼睛由 Compose 叠加。
 */
private const val RIVE_RAW_NAME = "orb"
private const val RIVE_ARTBOARD = "Obsidian"
private const val RIVE_STATE_MACHINE = "default"

@Composable
fun OrbAvatar(
    modifier: Modifier = Modifier,
    size: Dp = 190.dp,
    ripples: Boolean = false,
    thinking: Boolean = false,
) {
    val context = LocalContext.current
    val riveResId = remember(context) {
        context.resources.getIdentifier(RIVE_RAW_NAME, "raw", context.packageName)
    }

    if (riveResId == 0) {
        AssistantOrb(modifier = modifier, size = size, ripples = ripples, thinking = thinking)
        return
    }

    RiveOrb(modifier = modifier.size(size), riveResId = riveResId, thinking = thinking)
}

@Composable
private fun RiveOrb(
    modifier: Modifier = Modifier,
    riveResId: Int,
    thinking: Boolean,
) {
    var riveView by remember { mutableStateOf<RiveAnimationView?>(null) }
    val blink = remember { Animatable(1f) }

    if (riveView != null) {
        LaunchedEffect(thinking, riveView) {
            riveView?.setBooleanState(RIVE_STATE_MACHINE, "thinking", thinking)
        }
    }

    // 进入页面后眨一次眼
    LaunchedEffect(riveResId) {
        delay(2200)
        blink.animateTo(0.08f, tween(90, easing = FastOutSlowInEasing))
        blink.animateTo(1f, tween(150, easing = FastOutLinearInEasing))
    }

    Box(modifier) {
        AndroidView(
            modifier = Modifier.fillMaxSize(),
            factory = { context ->
                RiveBootstrap.ensure(context.applicationContext)
                RiveAnimationView(context).apply {
                    setRiveResource(
                        riveResId,
                        artboardName = RIVE_ARTBOARD,
                        stateMachineName = RIVE_STATE_MACHINE,
                        animationName = null,
                        autoplay = true,
                    )
                    // 把 Persona 的黑白云染回品牌青绿
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                        val matrix = ColorMatrix().apply {
                            setScale(0.20f, 0.85f, 0.78f, 1f)
                        }
                        setRenderEffect(
                            RenderEffect.createColorFilterEffect(
                                ColorMatrixColorFilter(matrix),
                            ),
                        )
                    }
                    postDelayed({ setBooleanState(RIVE_STATE_MACHINE, "thinking", true) }, 1500)
                    riveView = this
                }
            },
        )

        // 品牌薄荷轮廓光 + Q 版长胶囊眼睛，叠在 Rive 球体上
        Canvas(Modifier.fillMaxSize()) {
            val s = min(size.width, size.height)
            val orbRadius = s * 0.44f

            drawCircle(
                color = Color(0x336EE7D8),
                radius = orbRadius,
                center = center,
                style = androidx.compose.ui.graphics.drawscope.Stroke(width = s * 0.02f),
            )
            drawCircle(
                color = Color(0xAA6EE7D8),
                radius = orbRadius,
                center = center,
                style = androidx.compose.ui.graphics.drawscope.Stroke(width = s * 0.004f),
            )
            val ew = s * 0.085f
            val eh = s * 0.34f * blink.value
            val cx = size.width / 2f
            val cy = size.height / 2f + s * 0.015f
            val dx = s * 0.13f
            val coreRadius = CornerRadius(min(ew, eh) * 0.5f)

            listOf(cx - dx, cx + dx).forEach { x ->
                val glowW = ew * 1.30f
                val glowH = eh * 1.20f
                drawRoundRect(
                    color = Color(0x2E6EE7D8),
                    topLeft = Offset(x - glowW / 2f, cy - glowH / 2f),
                    size = Size(glowW, glowH),
                    cornerRadius = CornerRadius(min(glowW, glowH) * 0.5f),
                )
                val rimW = ew * 1.16f
                val rimH = eh * 1.10f
                drawRoundRect(
                    color = Color(0xD906201E),
                    topLeft = Offset(x - rimW / 2f, cy - rimH / 2f),
                    size = Size(rimW, rimH),
                    cornerRadius = CornerRadius(min(rimW, rimH) * 0.5f),
                )
                drawRoundRect(
                    color = Color(0xFFF2FFFB),
                    topLeft = Offset(x - ew / 2f, cy - eh / 2f),
                    size = Size(ew, eh),
                    cornerRadius = coreRadius,
                )
            }
        }
    }
}

private object RiveBootstrap {
    private var initialized = false

    fun ensure(context: Context) {
        if (!initialized) {
            Rive.init(context)
            initialized = true
        }
    }
}
