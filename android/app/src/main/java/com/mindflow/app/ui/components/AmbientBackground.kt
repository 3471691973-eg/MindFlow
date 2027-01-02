package com.mindflow.app.ui.components

import androidx.compose.foundation.Canvas
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import com.mindflow.app.ui.theme.MintGradientBottom
import com.mindflow.app.ui.theme.MintGradientMid
import com.mindflow.app.ui.theme.MintGradientTop

/**
 * v13 背景：薄荷渐变加深 + 三处同色系柔光团（左上白光、右中薄荷、左下深薄荷）。
 * 真机教训：底色太浅太匀，半透明卡片也透不出东西，看起来就是实心白。
 * 底色有明暗与色相变化，液态玻璃的折射感才成立；仍单色系不花哨。
 */
@Composable
fun AmbientBackground(modifier: Modifier = Modifier) {
    Canvas(modifier) {
        drawRect(
            Brush.verticalGradient(
                colors = listOf(MintGradientTop, MintGradientMid, MintGradientBottom),
                startY = 0f,
                endY = size.height,
            ),
        )
        fun blob(cx: Float, cy: Float, r: Float, color: Color) {
            drawCircle(
                brush = Brush.radialGradient(
                    colors = listOf(color, Color.Transparent),
                    center = Offset(cx, cy),
                    radius = r,
                ),
                radius = r,
                center = Offset(cx, cy),
            )
        }
        blob(size.width * 0.88f, -size.height * 0.04f, size.width * 0.95f, Color.White.copy(alpha = 0.65f))
        blob(size.width * 1.05f, size.height * 0.42f, size.width * 0.85f, Color(0xFF7FD1B4).copy(alpha = 0.38f))
        blob(-size.width * 0.15f, size.height * 0.92f, size.width * 0.95f, Color(0xFF3FA98A).copy(alpha = 0.30f))
        blob(size.width * 0.25f, size.height * 0.18f, size.width * 0.6f, Color(0xFFB9EBD6).copy(alpha = 0.45f))
    }
}
