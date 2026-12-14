package com.mindflow.app.ui.components

import androidx.compose.foundation.Canvas
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import com.mindflow.app.ui.theme.MindFlowBg

/**
 * 全局环境光背景：灰底 + 很淡的薄荷/蜜桃/浅蓝光斑。
 * 液态玻璃需要背景有颜色变化才能"折射"出来，所有页面共用同一层。
 */
@Composable
fun AmbientBackground(modifier: Modifier = Modifier) {
    Canvas(modifier) {
        drawRect(MindFlowBg)
        drawRect(
            Brush.radialGradient(
                colors = listOf(Color(0xFF8FE7DB).copy(alpha = 0.55f), Color.Transparent),
                center = Offset(size.width * 0.92f, 0f),
                radius = size.width * 1.0f,
            ),
        )
        drawRect(
            Brush.radialGradient(
                colors = listOf(Color(0xFFBBD8F5).copy(alpha = 0.45f), Color.Transparent),
                center = Offset(size.width * 0.02f, size.height * 0.74f),
                radius = size.width * 0.90f,
            ),
        )
        drawRect(
            Brush.radialGradient(
                colors = listOf(Color(0xFFBFEFE7).copy(alpha = 0.42f), Color.Transparent),
                center = Offset(size.width * 0.55f, size.height * 1.0f),
                radius = size.width * 0.95f,
            ),
        )
    }
}
