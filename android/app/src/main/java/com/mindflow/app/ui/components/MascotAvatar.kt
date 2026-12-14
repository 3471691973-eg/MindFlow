package com.mindflow.app.ui.components

import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.mindflow.app.R
import com.mindflow.app.ui.theme.MindFlowText

/**
 * 登录页拟人化 AI 吉祥物「小水滴」：
 * 使用 3D 渲染的薄荷色水滴形象（res/drawable-nodpi/mascot_droplet.png），
 * 待机时轻微上下浮动和左右轻摆，右上角带 "Hello" 气泡。
 * 仅用于登录页，其他页面仍使用 OrbAvatar / AssistantOrb。
 */
@Composable
fun MascotAvatar(
    modifier: Modifier = Modifier,
    avatarSize: Dp = 240.dp,
    greeting: String = "Hello",
) {
    val transition = rememberInfiniteTransition(label = "dropletIdle")
    val bob by transition.animateFloat(
        initialValue = -4f,
        targetValue = 4f,
        animationSpec = infiniteRepeatable(
            animation = tween(1700, easing = FastOutSlowInEasing),
            repeatMode = RepeatMode.Reverse,
        ),
        label = "bob",
    )
    val sway by transition.animateFloat(
        initialValue = -1.6f,
        targetValue = 1.6f,
        animationSpec = infiniteRepeatable(
            animation = tween(2100, easing = FastOutSlowInEasing),
            repeatMode = RepeatMode.Reverse,
        ),
        label = "sway",
    )

    Box(modifier.size(avatarSize)) {
        Image(
            painter = painterResource(id = R.drawable.mascot_droplet),
            contentDescription = "MindFlow AI 小水滴",
            contentScale = ContentScale.Fit,
            modifier = Modifier
                .fillMaxSize()
                .graphicsLayer {
                    translationY = bob.dp.toPx()
                    rotationZ = sway
                },
        )

        // Hello 气泡
        Box(
            modifier = Modifier
                .align(Alignment.TopEnd)
                .padding(top = 2.dp, end = 0.dp)
                .graphicsLayer { translationY = bob.dp.toPx() * 0.45f },
        ) {
            Box(
                Modifier
                    .align(Alignment.BottomStart)
                    .offset(x = 14.dp, y = 8.dp)
                    .size(11.dp)
                    .background(Color.White, CircleShape),
            )
            Box(
                Modifier
                    .shadow(
                        elevation = 8.dp,
                        shape = RoundedCornerShape(50),
                        ambientColor = Color(0x22000000),
                        spotColor = Color(0x22000000),
                    )
                    .background(Color.White, RoundedCornerShape(50))
                    .padding(horizontal = 16.dp, vertical = 8.dp),
            ) {
                Text(
                    text = greeting,
                    color = MindFlowText,
                    fontSize = 16.sp,
                    fontWeight = FontWeight.ExtraBold,
                )
            }
        }
    }
}
