package com.mindflow.app.ui.components

import android.graphics.Paint
import android.graphics.RuntimeShader
import android.os.Build
import androidx.annotation.RequiresApi
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutLinearInEasing
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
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
import kotlin.math.abs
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
    thinking: Boolean = false,
) {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
        AgslOrb(
            modifier = modifier.size(size),
            ripples = ripples,
            animated = animated,
            thinking = thinking,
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
    thinking: Boolean,
) {
    val shader = remember { RuntimeShader(ORB_SHADER) }
    val paint = remember { Paint().apply { isAntiAlias = true } }
    val time = remember { mutableFloatStateOf(0f) }
    val blink = remember { Animatable(1f) }
    val think = remember { Animatable(0f) }

    LaunchedEffect(thinking) {
        think.animateTo(
            targetValue = if (thinking) 1f else 0f,
            animationSpec = tween(
                durationMillis = if (thinking) 360 else 520,
                easing = FastOutSlowInEasing,
            ),
        )
    }

    LaunchedEffect(animated) {
        if (!animated) return@LaunchedEffect
        while (true) {
            withFrameNanos { nanos -> time.floatValue = nanos / 1_000_000_000f }
        }
    }

    val thinkingNow by rememberUpdatedState(thinking)
    LaunchedEffect(animated) {
        if (!animated) return@LaunchedEffect
        // 待机时周期性眨眼，避免看起来"停住了"；思考时不眨眼
        delay(900)
        while (true) {
            if (!thinkingNow) {
                blink.animateTo(0.06f, tween(80, easing = FastOutSlowInEasing))
                blink.animateTo(0.08f, tween(35, easing = FastOutLinearInEasing))
                blink.animateTo(1f, tween(150, easing = FastOutLinearInEasing))
            }
            delay(if (thinkingNow) 1000L else 4200L)
        }
    }

    // 思考时整颗球做轻微呼吸缩放，小尺寸下也能一眼看出状态变化
    val pulse = rememberInfiniteTransition(label = "thinkPulse")
    val pulseScale by pulse.animateFloat(
        initialValue = 1f,
        targetValue = 1.03f,
        animationSpec = infiniteRepeatable(
            animation = tween(950, easing = FastOutSlowInEasing),
            repeatMode = RepeatMode.Reverse,
        ),
        label = "pulseScale",
    )

    Box(
        modifier
            .fillMaxSize()
            .graphicsLayer {
                val k = 1f + (pulseScale - 1f) * think.value
                scaleX = k
                scaleY = k
            },
        contentAlignment = Alignment.Center,
    ) {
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
            shader.setFloatUniform("uThink", think.value)
            paint.shader = shader
            drawIntoCanvas { canvas ->
                canvas.nativeCanvas.drawRect(0f, 0f, this.size.width, this.size.height, paint)
            }
        }

        // 粒子与眼睛保持全分辨率，叠在低速渲染的球体上
        Canvas(Modifier.fillMaxSize()) {
            val seconds = time.floatValue
            val thinkV = think.value
            val s = this.size.minDimension
            val breath = 1f + (0.035f + 0.020f * thinkV) * sin(seconds * 0.62f)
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
                    val alpha = (0.45f + 0.12f * thinkV) *
                        (0.35f + 0.65f * frac(seed * 3f)) * fade
                    val pos = Offset(orbCenter.x + x * sphereR, orbCenter.y + y * sphereR)
                    drawCircle(
                        color = Color(0xFFE9FFFA),
                        radius = rad * 2.0f,
                        center = pos,
                        alpha = alpha * 0.55f,
                    )
                    drawCircle(
                        color = Color(0xFF0E7C72),
                        radius = rad,
                        center = pos,
                        alpha = alpha * 0.75f,
                    )
                }
            }

            val eyeW = 0.175f * sphereR
            val eyeH = (0.80f - 0.28f * thinkV) * blink.value * sphereR
            // 目光在左右之间停顿式扫视：两端停留，中间快速掠过
            val sway = sin(seconds * 0.70f)
            val scanX = sway * abs(sway) * 0.040f * sphereR * thinkV
            val eyeDriftY = sin(seconds * 0.9f) * 0.004f * sphereR * thinkV
            // 思考时眼睛略微上抬，像在回忆/思索
            val eyeY = orbCenter.y + (0.01f - 0.040f * thinkV) * sphereR + eyeDriftY

            // 思考时眼睛下方浮起一层很淡的薄荷呼吸光
            if (thinkV > 0.01f) {
                val glowPulse = 0.22f + 0.08f * sin(seconds * 2.1f)
                drawCircle(
                    brush = Brush.radialGradient(
                        colors = listOf(Color(0xFFE9FFFA).copy(alpha = glowPulse * thinkV), Color.Transparent),
                        center = Offset(orbCenter.x, eyeY),
                        radius = sphereR * 0.50f,
                    ),
                    radius = sphereR * 0.50f,
                    center = Offset(orbCenter.x, eyeY),
                )
            }

            listOf(-0.27f, 0.27f).forEach { dx ->
                val cx = orbCenter.x + dx * sphereR + scanX
                // 思考时左眼略收一点，表情更专注
                val h = eyeH * (if (dx < 0f) 1f - 0.07f * thinkV else 1f)
                val r = min(eyeW, h) * 0.5f
                // 浅色球体上给白色眼睛留一点深色落影，保持轮廓可辨
                drawRoundRect(
                    color = Color(0xFF0B4B44).copy(alpha = 0.22f),
                    topLeft = Offset(cx - eyeW * 0.56f, eyeY - h * 0.525f + 0.03f * sphereR),
                    size = Size(eyeW * 1.12f, h * 1.05f),
                    cornerRadius = CornerRadius(r),
                )
                drawRoundRect(
                    color = Color(0xFFF4FFFC),
                    topLeft = Offset(cx - eyeW / 2f, eyeY - h / 2f),
                    size = Size(eyeW, h),
                    cornerRadius = CornerRadius(r),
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
                colors = listOf(Color(0xFFA9F5EB), Color(0xFF5FD6C8), Color(0xFF1E8C82)),
                center = center,
                radius = radius,
            ),
            radius = radius,
            center = center,
        )
        drawCircle(
            color = Color.White.copy(alpha = 0.65f),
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
                color = Color(0xFFF4FFFC),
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
uniform float uThink;

half4 main(float2 fragCoord) {
    // 所有频率保持不变，只让振幅随 uThink 变化，避免相位跳变导致的突然加速
    float breath = 1.0 + (0.035 + 0.020 * uThink) * sin(uTime * 0.62);
    float2 uv = (fragCoord - 0.5 * uSize) / (0.5 * min(uSize.x, uSize.y)) * uSpan / breath;
    float r0 = length(uv);

    // 轮廓缓慢起伏；画布留出 15% 余量，起伏不会被裁掉
    float wobble = (1.0 + 0.40 * uThink) * (
          0.045 * sin(uv.x * 2.2 + uv.y * 1.3 + uTime * 0.50)
        + 0.024 * sin(uv.x * 3.1 - uv.y * 2.2 - uTime * 0.40)
        + 0.011 * sin(uv.x * 5.0 + uv.y * 4.0 + uTime * 0.75));
    // 思考时叠加一层慢速大起伏，像水波一样整体鼓动
    wobble += uThink * (
          0.016 * sin(uv.y * 2.0 + uTime * 0.55)
        + 0.010 * sin(uv.x * 1.7 - uTime * 0.45));
    float edge = 1.0 + wobble;
    float r = r0 / edge;

    if (r0 > edge) {
        return half4(0.0);
    }

    float aa = max(1.5 * uSpan / min(uSize.x, uSize.y), 0.0015);
    float mask = 1.0 - smoothstep(1.0 - aa, 1.0 + aa, r);

    float z = sqrt(max(0.0, 1.0 - r * r));
    float2 p = uv / edge;

    float3 base = mix(float3(0.03, 0.34, 0.31), float3(0.52, 0.90, 0.85), smoothstep(0.0, 0.95, z));

    // 体内缓慢起伏：让表面法线随波流动，光在球体内部亮暗变化
    // 不做旋转，只加大起伏，保持波浪感
    float t = uTime;
    float2 q = p * 2.4;
    float w1 = sin(q.x * 1.10 + t * 0.55) * cos(q.y * 0.90 - t * 0.40);
    float w2 = sin((q.x + q.y) * 0.70 + t * 0.32);
    float dx = 1.10 * cos(q.x * 1.10 + t * 0.55) * cos(q.y * 0.90 - t * 0.40)
             + 0.70 * cos((q.x + q.y) * 0.70 + t * 0.32);
    float dy = -0.90 * sin(q.x * 1.10 + t * 0.55) * sin(q.y * 0.90 - t * 0.40)
             + 0.70 * cos((q.x + q.y) * 0.70 + t * 0.32);
    // 思考时让内部波形起伏更大，呈现流动的水波感
    float amp = 0.10 + 0.09 * uThink;
    float3 nrm = normalize(float3(p.x - amp * dx, p.y - amp * dy, z));

    float3 light = normalize(float3(-0.55, 0.65, 0.78));
    float ndl = clamp(dot(nrm, light), 0.0, 1.0);
    base *= 0.84 + (0.42 + 0.26 * uThink) * ndl;
    base += float3(0.30, 0.72, 0.67) * ndl * ndl * 0.24;
    // 波峰的薄荷高光，跟着水波一起明暗
    base += float3(0.30, 0.80, 0.72) * pow(ndl, 3.0) * 0.16 * uThink;

    // 思考时：从球体内部向外扩散的水波
    if (uThink > 0.001) {
        float ang = atan(p.y, p.x);
        float wav = sin(r * 12.0 - uTime * 2.4 + 1.8 * sin(ang * 3.0 + uTime * 0.9));
        float bodyMask = smoothstep(0.05, 0.45, z);
        base += float3(0.05, 0.22, 0.20) * wav * 0.50 * uThink * bodyMask;
        base += float3(0.32, 0.82, 0.75) * max(wav, 0.0) * 0.26 * uThink * bodyMask;
    }

    float f = 1.0 - z;
    float fres = f * f * f;
    base += float3(0.85, 1.00, 0.97) * fres * 0.40;
    float3 rimDir = normalize(float3(0.55, -0.55, 0.62));
    float rd = max(0.0, dot(nrm, rimDir));
    float rim2 = rd * rd * rd * rd * rd * rd;
    base += float3(0.55, 0.95, 0.89) * rim2 * 0.22;

    // 思考态：轻微提饱和（不再叠加硬边光带）
    base += float3(0.0, 0.050, 0.044) * uThink;

    base = clamp(base, 0.0, 1.0);
    return half4(base * mask, mask);
}
"""
