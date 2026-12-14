package com.mindflow.app.ui.components

import android.graphics.Paint
import android.graphics.RuntimeShader
import android.os.Build
import androidx.annotation.RequiresApi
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
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.clipPath
import androidx.compose.ui.graphics.drawscope.drawIntoCanvas
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay
import kotlin.math.floor
import kotlin.math.min
import kotlin.math.sin

/**
 * 流核 · AI 助手形象。
 *
 * Android 13+ 使用 AGSL 玻璃 shader 实时绘制：球体、流脊、水面涟漪、内部水滴、眨眼。
 * 低版本用渐变球体回落。
 *
 * @param ripples 是否在球体周围绘制向外扩散的水波（需要额外的画布留白）
 * @param animated 是否播放待机循环与进入时的眨眼
 */
@Composable
fun AssistantOrb(
    modifier: Modifier = Modifier,
    size: Dp = 190.dp,
    ripples: Boolean = false,
    animated: Boolean = true,
) {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
        AgslOrb(
            modifier = modifier.size(size),
            ripples = ripples,
            animated = animated,
        )
    } else {
        FallbackOrb(modifier = modifier.size(size))
    }
}

@RequiresApi(Build.VERSION_CODES.TIRAMISU)
@Composable
private fun AgslOrb(
    modifier: Modifier = Modifier,
    ripples: Boolean,
    animated: Boolean,
) {
    val shader = remember { RuntimeShader(ORB_SHADER) }
    val paint = remember { Paint().apply { isAntiAlias = true } }
    val time = remember { mutableFloatStateOf(0f) }
    val blink = remember { Animatable(1f) }

    LaunchedEffect(animated) {
        if (!animated) return@LaunchedEffect
        while (true) {
            withFrameNanos { nanos -> time.floatValue = nanos / 1_000_000_000f }
        }
    }

    LaunchedEffect(animated) {
        if (!animated) return@LaunchedEffect
        // 首次进入欢迎页时眨一次眼，做得更明显一点
        delay(900)
        blink.animateTo(0.06f, tween(80, easing = FastOutSlowInEasing))
        blink.animateTo(0.08f, tween(35, easing = FastOutLinearInEasing))
        blink.animateTo(1f, tween(150, easing = FastOutLinearInEasing))
    }

    Box(modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        // 低分辨率渲染 shader，再放大：球体本身是柔光玻璃，放大后观感不变，
        // 但每帧片元数量降到约 20%，模拟器上也能明显更顺。
        val shaderScale = 0.45f
        Canvas(
            Modifier
                .fillMaxSize(shaderScale)
                .graphicsLayer {
                    scaleX = 1f / shaderScale
                    scaleY = 1f / shaderScale
                },
        ) {
            val seconds = time.floatValue
            shader.setFloatUniform("uSize", this.size.width, this.size.height)
            shader.setFloatUniform("uRidge", 0.35f + 0.06f * sin(seconds * 0.35f))
            shader.setFloatUniform("uEye", 1f)
            shader.setFloatUniform("uTime", seconds)
            shader.setFloatUniform("uSpan", 1.15f)
            shader.setFloatUniform("uRipples", 0f)
            paint.shader = shader
            drawIntoCanvas { canvas ->
                canvas.nativeCanvas.drawRect(0f, 0f, this.size.width, this.size.height, paint)
            }
        }

        // 粒子与眼睛保持全分辨率，叠在低速渲染的球体上
        Canvas(Modifier.fillMaxSize()) {
            val seconds = time.floatValue
            val s = this.size.minDimension
            val breath = 1f + 0.035f * sin(seconds * 0.62f)
            val sphereR = (s / 2f) / 1.15f * breath
            val orbCenter = center

            val clip = Path().apply {
                addOval(
                    Rect(
                        left = orbCenter.x - sphereR,
                        top = orbCenter.y - sphereR,
                        right = orbCenter.x + sphereR,
                        bottom = orbCenter.y + sphereR,
                    ),
                )
            }
            clipPath(clip) {
                for (i in 0 until 22) {
                    val fi = i.toFloat()
                    val seed = frac(fi * 0.6180339f)
                    val speed = 0.02f + 0.035f * seed
                    val cycle = frac(seed + seconds * speed)
                    val y = cycle * 1.8f - 0.9f
                    val fade = smoothStep(0f, 0.18f, cycle) * (1f - smoothStep(0.80f, 1f, cycle))
                    val x = sin(seconds * (0.30f + 0.20f * seed) + fi * 2.1f) *
                        (0.30f + 0.35f * frac(seed * 7f))
                    val rad = (0.007f + 0.012f * frac(seed * 13f)) * sphereR
                    val alpha = 0.45f * (0.35f + 0.65f * frac(seed * 3f)) * fade
                    val pos = Offset(orbCenter.x + x * sphereR, orbCenter.y + y * sphereR)
                    drawCircle(
                        color = Color(0xFF8CFFE9),
                        radius = rad * 2.0f,
                        center = pos,
                        alpha = alpha * 0.35f,
                    )
                    drawCircle(
                        color = Color(0xFFE8FFF9),
                        radius = rad,
                        center = pos,
                        alpha = alpha,
                    )
                }
            }

            val eyeW = 0.175f * sphereR
            val eyeH = 0.80f * blink.value * sphereR
            val eyeR = min(eyeW, eyeH) * 0.5f
            val eyeY = orbCenter.y + 0.01f * sphereR
            listOf(-0.27f, 0.27f).forEach { dx ->
                val cx = orbCenter.x + dx * sphereR
                drawRoundRect(
                    color = Color(0xFFE8FFF9),
                    topLeft = Offset(cx - eyeW / 2f, eyeY - eyeH / 2f),
                    size = Size(eyeW, eyeH),
                    cornerRadius = CornerRadius(eyeR),
                )
            }
        }
    }
}

private fun frac(v: Float): Float = v - floor(v)

private fun smoothStep(edge0: Float, edge1: Float, x: Float): Float {
    val t = ((x - edge0) / (edge1 - edge0)).coerceIn(0f, 1f)
    return t * t * (3f - 2f * t)
}

@Composable
private fun FallbackOrb(modifier: Modifier = Modifier) {
    Canvas(modifier.fillMaxSize()) {
        val radius = this.size.minDimension / 2f
        drawCircle(
            brush = Brush.radialGradient(
                colors = listOf(Color(0xFF13746B), Color(0xFF0A2A27), Color(0xFF04100F)),
                center = center,
                radius = radius,
            ),
            radius = radius,
            center = center,
        )
        drawCircle(
            color = Color(0xFF6EE7D8).copy(alpha = 0.55f),
            radius = radius - 1.5.dp.toPx(),
            center = center,
            style = Stroke(width = 1.5.dp.toPx()),
        )
        val eyeWidth = radius * 0.30f
        val eyeHeight = radius * 0.62f
        val eyeRadius = CornerRadius(eyeWidth / 2f)
        listOf(-0.27f, 0.27f).forEach { dx ->
            val topLeft = Offset(
                center.x + dx * radius - eyeWidth / 2f,
                center.y + 0.01f * radius - eyeHeight / 2f,
            )
            drawRoundRect(
                color = Color(0xFFE0FFF9),
                topLeft = topLeft,
                size = Size(eyeWidth, eyeHeight),
                cornerRadius = eyeRadius,
            )
        }
    }
}

private const val ORB_SHADER = """
uniform float2 uSize;
uniform float uRidge;
uniform float uEye;
uniform float uTime;
uniform float uSpan;
uniform float uRipples;

half4 main(float2 fragCoord) {
    float breath = 1.0 + 0.035 * sin(uTime * 0.62);
    float2 uv = (fragCoord - 0.5 * uSize) / (0.5 * min(uSize.x, uSize.y)) * uSpan / breath;
    float r0 = length(uv);

    // 轮廓缓慢起伏；画布留出 15% 余量，起伏不会被裁掉
    float wobble = 0.045 * sin(uv.x * 2.2 + uv.y * 1.3 + uTime * 0.50)
                 + 0.024 * sin(uv.x * 3.1 - uv.y * 2.2 - uTime * 0.40)
                 + 0.011 * sin(uv.x * 5.0 + uv.y * 4.0 + uTime * 0.75);
    float edge = 1.0 + wobble;
    float r = r0 / edge;

    if (r0 > edge) {
        return half4(0.0);
    }

    float aa = max(1.5 * uSpan / min(uSize.x, uSize.y), 0.0015);
    float mask = 1.0 - smoothstep(1.0 - aa, 1.0 + aa, r);

    float z = sqrt(max(0.0, 1.0 - r * r));
    float2 p = uv / edge;

    float3 base = mix(float3(0.015, 0.075, 0.068), float3(0.055, 0.30, 0.27), smoothstep(0.0, 0.95, z));

    // 体内缓慢起伏：让表面法线随波流动，光在球体内部亮暗变化
    float t = uTime;
    float2 q = p * 2.4;
    float w1 = sin(q.x * 1.10 + t * 0.55) * cos(q.y * 0.90 - t * 0.40);
    float w2 = sin((q.x + q.y) * 0.70 + t * 0.32);
    float dx = 1.10 * cos(q.x * 1.10 + t * 0.55) * cos(q.y * 0.90 - t * 0.40)
             + 0.70 * cos((q.x + q.y) * 0.70 + t * 0.32);
    float dy = -0.90 * sin(q.x * 1.10 + t * 0.55) * sin(q.y * 0.90 - t * 0.40)
             + 0.70 * cos((q.x + q.y) * 0.70 + t * 0.32);
    float amp = 0.10;
    float3 nrm = normalize(float3(p.x - amp * dx, p.y - amp * dy, z));

    float3 light = normalize(float3(-0.55, 0.65, 0.78));
    float ndl = clamp(dot(nrm, light), 0.0, 1.0);
    base *= 0.68 + 0.68 * ndl;
    base += float3(0.08, 0.28, 0.25) * ndl * ndl * 0.35;

    float f = 1.0 - z;
    float fres = f * f * f;
    base += float3(0.55, 1.00, 0.92) * fres * 1.10;
    float rd = max(0.0, dot(nrm, normalize(float3(0.55, -0.55, 0.62))));
    float rim2 = rd * rd * rd * rd * rd * rd;
    base += float3(0.25, 0.72, 0.66) * rim2 * 0.18;

    base = clamp(base, 0.0, 1.0);
    return half4(base * mask, mask);
}
"""
