package com.mindflow.app.ui.components

import android.app.Activity
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.animation.core.FastOutLinearInEasing
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.LinearOutSlowInEasing
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathMeasure
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.graphics.drawscope.withTransform
import androidx.compose.ui.platform.LocalView
import androidx.core.view.WindowCompat
import com.mindflow.app.ui.theme.MindFlowBrandCanvas
import com.mindflow.app.ui.theme.MindFlowBrandCoral
import com.mindflow.app.ui.theme.MindFlowBrandMint
import kotlinx.coroutines.delay
import kotlin.math.min

/**
 * Point to Icon / Flow Draw 开屏动画：
 * 珊瑚点沿品牌主形路径移动并留下薄荷绿轨迹 → 移动到确认点 → 轻跳一次。
 * 只播放一次，不循环。
 */
@Composable
fun FlowSplash(
    onFinished: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val draw = remember { Animatable(0f) }
    val travel = remember { Animatable(0f) }
    val bounce = remember { Animatable(1f) }
    val path = remember { BrandMark.path() }
    val measure = remember(path) {
        PathMeasure().apply { setPath(path, false) }
    }
    val segment = remember { Path() }
    val view = LocalView.current

    // 奶油底期间状态栏/导航栏使用深色图标，淡出后恢复深色界面的浅色图标
    DisposableEffect(Unit) {
        val window = (view.context as? Activity)?.window
        val controller = window?.let { WindowCompat.getInsetsController(it, it.decorView) }
        val previousStatusBar = controller?.isAppearanceLightStatusBars
        val previousNavBar = controller?.isAppearanceLightNavigationBars
        controller?.isAppearanceLightStatusBars = true
        controller?.isAppearanceLightNavigationBars = true
        onDispose {
            controller?.isAppearanceLightStatusBars = previousStatusBar ?: false
            controller?.isAppearanceLightNavigationBars = previousNavBar ?: false
        }
    }

    LaunchedEffect(Unit) {
        // 01-03 珊瑚点流动画出主形
        draw.animateTo(
            targetValue = 1f,
            animationSpec = tween(
                durationMillis = 1250,
                easing = CubicBezierEasing(0.42f, 0f, 0.18f, 1f),
            ),
        )
        // 04 从主形末端移动到右侧确认点
        travel.animateTo(
            targetValue = 1f,
            animationSpec = tween(durationMillis = 340, easing = FastOutSlowInEasing),
        )
        // 05 到达确认点后轻跳一次：放大 → 回弹 → 稳定
        bounce.animateTo(
            targetValue = 1.30f,
            animationSpec = tween(durationMillis = 110, easing = LinearOutSlowInEasing),
        )
        bounce.animateTo(
            targetValue = 0.92f,
            animationSpec = tween(durationMillis = 110, easing = FastOutLinearInEasing),
        )
        bounce.animateTo(
            targetValue = 1f,
            animationSpec = tween(durationMillis = 170, easing = LinearOutSlowInEasing),
        )
        delay(220)
        onFinished()
    }

    Box(modifier = modifier.fillMaxSize().background(MindFlowBrandCanvas)) {
        Canvas(Modifier.fillMaxSize()) {
            val side = min(size.width, size.height) * 0.72f
            val scaleFactor = side / BrandMark.VIEWPORT
            val originX = (size.width - side) / 2f
            val originY = (size.height - side) / 2f

            val drawProgress = draw.value
            segment.reset()
            if (drawProgress > 0f) {
                measure.getSegment(
                    startDistance = 0f,
                    stopDistance = measure.length * drawProgress,
                    destination = segment,
                    startWithMoveTo = true,
                )
            }

            val pathEnd = measure.getPosition(measure.length)
            val travelProgress = travel.value
            val dotCenter = when {
                travelProgress > 0f -> Offset(
                    x = pathEnd.x + (BrandMark.DOT_CENTER.x - pathEnd.x) * travelProgress,
                    y = pathEnd.y + (BrandMark.DOT_CENTER.y - pathEnd.y) * travelProgress,
                )
                drawProgress > 0f -> measure.getPosition(measure.length * drawProgress)
                else -> measure.getPosition(0f)
            }

            withTransform({
                translate(originX, originY)
                scale(scaleFactor, scaleFactor, pivot = Offset.Zero)
            }) {
                if (drawProgress > 0f) {
                    drawPath(
                        path = segment,
                        color = MindFlowBrandMint,
                        style = Stroke(
                            width = BrandMark.STROKE,
                            cap = StrokeCap.Round,
                            join = StrokeJoin.Round,
                        ),
                    )
                }
                drawCircle(
                    color = MindFlowBrandCoral,
                    radius = BrandMark.DOT_RADIUS * bounce.value,
                    center = dotCenter,
                )
            }
        }
    }
}
