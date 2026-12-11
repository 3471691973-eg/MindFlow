package com.mindflow.app.ui.components

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.graphics.drawscope.withTransform
import com.mindflow.app.ui.theme.MindFlowBrandCanvas
import com.mindflow.app.ui.theme.MindFlowBrandCoral
import com.mindflow.app.ui.theme.MindFlowBrandMint
import kotlin.math.min

/**
 * 品牌主形的唯一几何定义（100x100 画布）。
 * 启动图标 vector、应用内 logo 徽标、Flow Draw 开屏动画共用同一组控制点。
 */
object BrandMark {
    const val VIEWPORT = 100f
    const val STROKE = 7f
    const val DOT_RADIUS = 2.6f
    val DOT_CENTER = Offset(70.26f, 54.2f)

    fun path(): Path = Path().apply {
        moveTo(28.68f, 58.0f)
        cubicTo(31.96f, 54.34f, 33.63f, 40.76f, 39.14f, 40.76f)
        cubicTo(45.92f, 40.76f, 44.75f, 56.51f, 51.09f, 56.51f)
        cubicTo(56.19f, 56.51f, 54.87f, 47.77f, 59.35f, 46.42f)
        cubicTo(62.52f, 45.9f, 66.12f, 45.6f, 69.72f, 45.5f)
    }
}

/** 应用内品牌徽标：奶油圆角底 + 薄荷主形 + 珊瑚确认点。 */
@Composable
fun BrandLogo(
    modifier: Modifier = Modifier,
    cornerPercent: Int = 30,
) {
    val path = remember { BrandMark.path() }
    Box(
        modifier
            .clip(RoundedCornerShape(percent = cornerPercent))
            .background(MindFlowBrandCanvas),
    ) {
        Canvas(Modifier.fillMaxSize()) {
            // 应用内徽标比 1:1 图标略放大主形，避免小尺寸下留白过多
            val scaleFactor = min(size.width, size.height) / BrandMark.VIEWPORT * 1.25f
            val contentSize = BrandMark.VIEWPORT * scaleFactor
            withTransform({
                translate(
                    (size.width - contentSize) / 2f,
                    (size.height - contentSize) / 2f,
                )
                scale(scaleFactor, scaleFactor, pivot = Offset.Zero)
            }) {
                drawPath(
                    path = path,
                    color = MindFlowBrandMint,
                    style = Stroke(
                        width = BrandMark.STROKE,
                        cap = StrokeCap.Round,
                        join = StrokeJoin.Round,
                    ),
                )
                drawCircle(
                    color = MindFlowBrandCoral,
                    radius = BrandMark.DOT_RADIUS,
                    center = BrandMark.DOT_CENTER,
                )
            }
        }
    }
}
