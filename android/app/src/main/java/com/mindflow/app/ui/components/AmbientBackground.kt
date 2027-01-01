package com.mindflow.app.ui.components

import androidx.compose.foundation.Canvas
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import com.mindflow.app.ui.theme.MindFlowBg

/**
 * v4 背景大简化（总裁意见：太复杂、花哨）：纯净浅灰底，
 * 只有一处极淡的单色纵向渐变（近白 → 浅灰），无多色光晕。
 * 玻璃感只留在卡片与底栏的半透明 + 细描边上。
 */
@Composable
fun AmbientBackground(modifier: Modifier = Modifier) {
    Canvas(modifier) {
        drawRect(
            Brush.verticalGradient(
                colors = listOf(Color(0xFFFAFAFB), MindFlowBg),
                startY = 0f,
                endY = size.height * 0.45f,
            ),
        )
    }
}
