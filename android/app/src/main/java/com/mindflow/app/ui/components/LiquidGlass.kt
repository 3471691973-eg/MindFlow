package com.mindflow.app.ui.components

import android.graphics.RenderEffect
import android.graphics.RuntimeShader
import android.os.Build
import androidx.annotation.RequiresApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.outlined.Check
import androidx.compose.material.icons.outlined.KeyboardArrowRight
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.IntOffset
import kotlin.math.roundToInt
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

/** 调整逻辑见下方实现 */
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
    val haptic = LocalHapticFeedback.current
    val scope = rememberCoroutineScope()
    val threshold = 0.72f
    val trackHeight = 60.dp
    val thumbSize = 46.dp
    val trackPadding = 7.dp
    val thumbPx = with(density) { thumbSize.toPx() }
    val trackPaddingPx = with(density) { trackPadding.toPx() }

    var progress by remember { mutableFloatStateOf(0f) }
    var entering by remember { mutableStateOf(false) }
    var trackWidthPx by remember { mutableFloatStateOf(0f) }
    val maxTravel = (trackWidthPx - thumbPx - trackPaddingPx * 2f).coerceAtLeast(1f)

    LaunchedEffect(Unit) { onLensClear() }

    val infinite = rememberInfiniteTransition(label = "slide-hint")
    val arrowBob by infinite.animateFloat(
        initialValue = 0f,
        targetValue = 4f,
        animationSpec = infiniteRepeatable(
            animation = tween(650),
            repeatMode = RepeatMode.Reverse,
        ),
        label = "arrow-bob",
    )

    val triggered = progress >= threshold
    val hintText = if (triggered) "松开开始" else "向右滑动开始"
    val hintAlpha = when {
        entering -> 0f
        triggered -> 0.95f
        else -> (1f - progress * 1.15f).coerceIn(0f, 1f)
    }

    Box(
        modifier = modifier
            .fillMaxWidth()
            .padding(horizontal = 22.dp)
            .padding(bottom = 18.dp),
    ) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(trackHeight)
                .onSizeChanged { trackWidthPx = it.width.toFloat() }
                .clip(RoundedCornerShape(50))
                .background(
                    Brush.verticalGradient(
                        listOf(
                            Color.White.copy(alpha = 0.72f),
                            Color(0xFFF2FAF8).copy(alpha = 0.88f),
                        ),
                    ),
                )
                .border(1.dp, Color.White.copy(alpha = 0.9f), RoundedCornerShape(50))
                .semantics { contentDescription = "向右滑动进入" }
                .pointerInput(trackWidthPx, entering) {
                    if (entering) return@pointerInput
                    detectHorizontalDragGestures(
                        onDragStart = {
                            if (!entering) {
                                haptic.performHapticFeedback(HapticFeedbackType.LongPress)
                            }
                        },
                        onDragCancel = {
                            if (!entering) {
                                scope.launch {
                                    animate(progress, 0f, animationSpec = tween(240)) { value, _ ->
                                        progress = value
                                    }
                                }
                            }
                        },
                        onDragEnd = {
                            if (entering) return@detectHorizontalDragGestures
                            if (progress >= threshold) {
                                entering = true
                                haptic.performHapticFeedback(HapticFeedbackType.LongPress)
                                scope.launch {
                                    animate(progress, 1f, animationSpec = tween(160)) { value, _ ->
                                        progress = value
                                    }
                                    onEnter()
                                }
                            } else {
                                scope.launch {
                                    animate(progress, 0f, animationSpec = tween(280)) { value, _ ->
                                        progress = value
                                    }
                                }
                            }
                        },
                        onHorizontalDrag = { change, dragAmount ->
                            if (entering) return@detectHorizontalDragGestures
                            change.consume()
                            val next = (progress + dragAmount / maxTravel).coerceIn(0f, 1f)
                            if (progress < threshold && next >= threshold) {
                                haptic.performHapticFeedback(HapticFeedbackType.LongPress)
                            }
                            progress = next
                        },
                    )
                },
        ) {
            // 薄荷进度填充
            Box(
                Modifier
                    .matchParentSize()
                    .clip(RoundedCornerShape(50))
                    .drawBehind {
                        if (progress > 0.01f) {
                            val fillWidth = (thumbPx + progress * maxTravel + trackPaddingPx)
                                .coerceAtMost(size.width)
                            drawRoundRect(
                                brush = Brush.horizontalGradient(
                                    colors = listOf(
                                        MindFlowMint.copy(alpha = 0.18f),
                                        MindFlowMint.copy(alpha = 0.34f),
                                    ),
                                    startX = 0f,
                                    endX = fillWidth.coerceAtLeast(1f),
                                ),
                                size = androidx.compose.ui.geometry.Size(fillWidth, size.height),
                                cornerRadius = androidx.compose.ui.geometry.CornerRadius(size.height / 2f),
                            )
                        }
                    },
            )

            // 提示文字
            Text(
                text = hintText,
                modifier = Modifier
                    .align(Alignment.Center)
                    .graphicsLayer { alpha = hintAlpha },
                color = if (triggered) MindFlowMint else MindFlowTextSecondary,
                fontSize = 13.sp,
            )

            // 可拖动滑块
            Box(
                modifier = Modifier
                    .align(Alignment.CenterStart)
                    .padding(horizontal = trackPadding)
                    .offset {
                        IntOffset(
                            x = (progress * maxTravel).roundToInt(),
                            y = 0,
                        )
                    }
                    .size(thumbSize)
                    .shadow(
                        elevation = 8.dp,
                        shape = CircleShape,
                        ambientColor = Color(0x330E7C72),
                        spotColor = Color(0x330E7C72),
                    )
                    .background(Color.White, CircleShape)
                    .border(1.dp, Color(0xFFDCEFEA), CircleShape),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    imageVector = if (triggered) Icons.Outlined.Check else Icons.Outlined.KeyboardArrowRight,
                    contentDescription = null,
                    tint = MindFlowMint,
                    modifier = Modifier
                        .size(26.dp)
                        .graphicsLayer {
                            if (progress <= 0.01f && !entering) {
                                translationX = with(density) { arrowBob.dp.toPx() }
                            }
                        },
                )
            }
        }
    }
}
