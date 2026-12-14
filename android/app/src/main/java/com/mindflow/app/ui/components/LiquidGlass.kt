package com.mindflow.app.ui.components

import android.graphics.RenderEffect
import android.graphics.RuntimeShader
import android.os.Build
import androidx.annotation.RequiresApi
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animate
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.gestures.detectVerticalDragGestures
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.size
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.KeyboardArrowUp
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asComposeRenderEffect
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.mindflow.app.ui.theme.MindFlowMint
import com.mindflow.app.ui.theme.MindFlowTextSecondary
import kotlinx.coroutines.launch

/**
 * 液态玻璃透镜的 AGSL shader。
 * 作为 RenderEffect 套在欢迎页内容层上，在玻璃球范围内对底层内容做折射、
 * 色散和镜面高光；球体范围外原样输出。
 */
object LiquidGlassLens {
    const val SHADER = """
uniform shader content;
uniform float2 uBall;
uniform float uRadius;
uniform float uStrength;

half4 main(float2 fragCoord) {
    if (uRadius <= 0.5) return content.eval(fragCoord);
    float2 local = fragCoord - uBall;
    float r = length(local);
    if (r > uRadius) return content.eval(fragCoord);

    float rr = r / uRadius;
    float2 n = local / uRadius;
    float2 dir = r > 0.0001 ? local / r : float2(0.0);

    // 凸透镜：中心放大，越靠近边缘越接近 1:1，并在边缘额外掰弯
    float magnify = mix(0.60, 1.0, smoothstep(0.0, 1.0, rr));
    float2 sample = uBall + local * magnify;
    sample += dir * smoothstep(0.68, 1.0, rr) * 0.10 * uRadius * uStrength;

    // 色散沿边缘增强
    float chroma = 0.025 * smoothstep(0.35, 1.0, rr);
    float2 sr = uBall + (sample - uBall) * (1.0 + chroma);
    float2 sb = uBall + (sample - uBall) * (1.0 - chroma);
    half4 cR = content.eval(sr);
    half4 cG = content.eval(sample);
    half4 cB = content.eval(sb);
    half3 col = half3(cR.r, cG.g, cB.b);

    // 亮度自适应：暗底略提亮，亮底略压暗
    float lum = dot(col, half3(0.299, 0.587, 0.114));
    col = mix(col, half3(lum), 0.08);
    col += half3(0.02, 0.05, 0.045) * (1.0 - lum);

    // 菲涅尔边缘光
    float fres = pow(rr, 7.0);
    col += half3(0.55, 1.00, 0.92) * fres * 0.90;

    // 顶部内高光
    float2 sp = n - float2(-0.45, -0.55);
    float spec = exp(-dot(sp, sp) * 22.0) * smoothstep(0.2, 0.9, rr);
    col += half3(spec * 0.50);

    // 边缘色散彩边
    col += half3(0.00, 0.08, 0.10) * smoothstep(0.75, 0.98, rr) * 0.35;

    return half4(col, 1.0);
}
"""

    @RequiresApi(Build.VERSION_CODES.TIRAMISU)
    fun effect(shader: RuntimeShader): androidx.compose.ui.graphics.RenderEffect =
        RenderEffect.createRuntimeShaderEffect(shader, "content").asComposeRenderEffect()
}

/**
 * 底部向上滑进入：
 * - 箭头 + 文案上下浮动；
 * - 上滑时通过 onLens 上报玻璃球（屏幕像素坐标）的位置和半径；
 * - 滑过阈值后进入主页面。
 */
@Composable
fun LiquidSwipeToEnter(
    modifier: Modifier = Modifier,
    screenWidthPx: Float,
    screenHeightPx: Float,
    onLens: (cx: Float, cy: Float, radius: Float) -> Unit,
    onLensClear: () -> Unit,
    onEnter: () -> Unit,
) {
    val density = LocalDensity.current
    val threshold = with(density) { 170.dp.toPx() }
    val maxRadius = with(density) { 56.dp.toPx() }
    val baseY = screenHeightPx - with(density) { 84.dp.toPx() }
    var drag by remember { mutableFloatStateOf(0f) }
    var entering by remember { mutableStateOf(false) }
    val progress = (-drag / threshold).coerceIn(0f, 1f)
    val scope = rememberCoroutineScope()
    val infinite = rememberInfiniteTransition(label = "swipe-arrow")
    val bob by infinite.animateFloat(
        initialValue = 0f,
        targetValue = -9f,
        animationSpec = infiniteRepeatable(
            animation = tween(900),
            repeatMode = RepeatMode.Reverse,
        ),
        label = "arrow-bob",
    )

    fun updateLens(d: Float) {
        val p = (-d / threshold).coerceIn(0f, 1f)
        val radius = maxRadius * p
        val cy = baseY + d
        onLens(screenWidthPx / 2f, cy, radius)
    }

    Box(
        modifier = modifier
            .fillMaxWidth()
            .height(180.dp),
        contentAlignment = Alignment.Center,
    ) {
        Column(
            modifier = Modifier.graphicsLayer {
                alpha = (1f - progress).coerceIn(0f, 1f)
                translationY = bob
            },
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Icon(
                Icons.Outlined.KeyboardArrowUp,
                contentDescription = "向上滑",
                tint = MindFlowMint,
                modifier = Modifier.size(36.dp),
            )
            Text("向上滑", color = MindFlowTextSecondary, fontSize = 11.sp)
        }

        Box(
            Modifier
                .fillMaxSize()
                .pointerInput(screenWidthPx, screenHeightPx) {
                    detectVerticalDragGestures(
                        onVerticalDrag = { change, delta ->
                            if (entering) return@detectVerticalDragGestures
                            change.consume()
                            drag = (drag + delta).coerceIn(-threshold * 1.15f, 0f)
                            updateLens(drag)
                        },
                        onDragEnd = {
                            if (-drag > threshold * 0.55f) {
                                entering = true
                                scope.launch {
                                    val start = drag
                                    animate(start, -threshold) { value, _ ->
                                        drag = value
                                        updateLens(value)
                                    }
                                    onEnter()
                                }
                            } else {
                                scope.launch {
                                    val start = drag
                                    animate(start, 0f) { value, _ ->
                                        drag = value
                                        updateLens(value)
                                    }
                                    onLensClear()
                                }
                            }
                        },
                    )
                },
        )
    }
}
