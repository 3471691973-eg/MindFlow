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
 * v5 背景：柔和薄荷绿渐变（总裁要求），单色系不花哨。
 * 近白薄荷 → 浅薄荷 → 稍深薄荷，顶部一处同色系柔光，
 * 让液态玻璃卡片/底栏有可透出的底色与高光。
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
        // 顶部同色系柔光（单色，不引入其他颜色）
        drawCircle(
            brush = Brush.radialGradient(
                colors = listOf(Color.White.copy(alpha = 0.55f), Color.Transparent),
                center = Offset(size.width * 0.85f, -size.height * 0.05f),
                radius = size.width * 0.9f,
            ),
            radius = size.width * 0.9f,
            center = Offset(size.width * 0.85f, -size.height * 0.05f),
        )
    }
}
