package com.mindflow.app.ui.screens

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Check
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.mindflow.app.ui.MindFlowViewModel
import com.mindflow.app.ui.components.OrbAvatar
import com.mindflow.app.ui.theme.MindFlowMint
import com.mindflow.app.ui.theme.MindFlowRed
import com.mindflow.app.ui.theme.MindFlowText
import com.mindflow.app.ui.theme.MindFlowTextSecondary
import com.mindflow.app.ui.theme.MindFlowTextTertiary

private val Ink = Color(0xFF121412)
private val Lime = Color(0xFFD6F56B)

/**
 * 登录 / 注册。手机号作为唯一账号标识提交为 username；
 * 密码仍由后端校验，短信验证码登录需要后端新增接口，暂未接入。
 */
@Composable
fun LoginScreen(viewModel: MindFlowViewModel) {
    val authBusy by viewModel.authBusy.collectAsStateWithLifecycle()
    val authError by viewModel.authError.collectAsStateWithLifecycle()

    var registerMode by remember { mutableStateOf(false) }
    var phone by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var passwordConfirm by remember { mutableStateOf("") }
    var displayName by remember { mutableStateOf("") }
    var agreed by remember { mutableStateOf(false) }
    var localError by remember { mutableStateOf<String?>(null) }

    fun switchMode() {
        registerMode = !registerMode
        localError = null
        viewModel.clearAuthError()
    }

    fun submit() {
        localError = null
        viewModel.clearAuthError()
        val normalized = phone.trim()
        if (normalized.length != 11 || !normalized.all { it.isDigit() }) {
            localError = "请输入 11 位手机号"
            return
        }
        if (password.isEmpty()) {
            localError = "请输入密码"
            return
        }
        if (!agreed) {
            localError = "请先阅读并同意隐私政策与用户协议"
            return
        }
        if (registerMode) {
            if (password.length < 8) {
                localError = "密码至少 8 个字符"
                return
            }
            if (password != passwordConfirm) {
                localError = "两次输入的密码不一致"
                return
            }
            viewModel.register(
                username = normalized,
                email = "",
                password = password,
                passwordConfirm = passwordConfirm,
                displayName = displayName,
            )
        } else {
            viewModel.login(normalized, password)
        }
    }

    val errorText = localError ?: authError
    val entrance = remember { Animatable(0f) }
    LaunchedEffect(Unit) {
        entrance.animateTo(1f, tween(480))
    }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(
                Brush.verticalGradient(
                    listOf(Color(0xFFFFFDF2), Color(0xFFF4FBEF), Color(0xFFE6F7EE)),
                ),
            ),
    ) {
        PlayfulBackground()

        Box(
            modifier = Modifier
                .align(Alignment.TopEnd)
                .offset(x = 12.dp, y = 88.dp),
        ) {
            OrbAvatar(size = 118.dp)
        }

        Column(
            modifier = Modifier
                .fillMaxSize()
                .statusBarsPadding()
                .navigationBarsPadding()
                .imePadding()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 26.dp)
                .padding(top = 56.dp, bottom = 24.dp),
            horizontalAlignment = Alignment.Start,
        ) {
            Text(
                "Hello",
                fontSize = 56.sp,
                fontWeight = FontWeight.Bold,
                color = Ink,
                modifier = Modifier
                    .offset(y = ((1f - entrance.value) * 18f).dp)
                    .graphicsLayer { alpha = entrance.value }
                    .drawHighlight(),
            )
            Spacer(Modifier.height(6.dp))
            Text(
                if (registerMode) "很高兴认识你，填个手机号就能开始。" else "欢迎回来，用手机号继续你的 MindFlow。",
                fontSize = 13.sp,
                lineHeight = 19.sp,
                color = MindFlowTextSecondary,
                modifier = Modifier.graphicsLayer { alpha = entrance.value },
            )

            Spacer(Modifier.height(64.dp))

            PillField(
                value = phone,
                onValueChange = { phone = it },
                placeholder = "手机号",
                keyboardPhone = true,
            )
            Spacer(Modifier.height(12.dp))
            PillField(
                value = password,
                onValueChange = { password = it },
                placeholder = if (registerMode) "设置密码（至少 8 位）" else "密码",
                password = true,
            )

            if (registerMode) {
                Spacer(Modifier.height(12.dp))
                PillField(
                    value = passwordConfirm,
                    onValueChange = { passwordConfirm = it },
                    placeholder = "确认密码",
                    password = true,
                )
                Spacer(Modifier.height(12.dp))
                PillField(
                    value = displayName,
                    onValueChange = { displayName = it },
                    placeholder = "昵称（可选）",
                )
            }

            if (!errorText.isNullOrBlank()) {
                Spacer(Modifier.height(10.dp))
                Text(
                    errorText,
                    color = MindFlowRed,
                    fontSize = 11.sp,
                    lineHeight = 15.sp,
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(MindFlowRed.copy(alpha = 0.08f), RoundedCornerShape(14.dp))
                        .padding(horizontal = 14.dp, vertical = 10.dp),
                )
            }

            Spacer(Modifier.height(20.dp))

            Button(
                onClick = { submit() },
                enabled = !authBusy,
                modifier = Modifier
                    .fillMaxWidth()
                    .height(54.dp),
                shape = RoundedCornerShape(999.dp),
                colors = ButtonDefaults.buttonColors(
                    containerColor = Ink,
                    contentColor = Color.White,
                    disabledContainerColor = Ink.copy(alpha = 0.35f),
                    disabledContentColor = Color.White.copy(alpha = 0.75f),
                ),
            ) {
                if (authBusy) {
                    CircularProgressIndicator(
                        modifier = Modifier.size(18.dp),
                        strokeWidth = 2.dp,
                        color = Color.White,
                    )
                    Spacer(Modifier.size(8.dp))
                    Text("请稍候…", fontWeight = FontWeight.Medium)
                } else {
                    Text(
                        if (registerMode) "创建账号" else "登录",
                        fontWeight = FontWeight.SemiBold,
                        fontSize = 15.sp,
                    )
                }
            }

            Spacer(Modifier.height(10.dp))

            OutlinedButton(
                onClick = { switchMode() },
                enabled = !authBusy,
                modifier = Modifier
                    .fillMaxWidth()
                    .height(52.dp),
                shape = RoundedCornerShape(999.dp),
                border = androidx.compose.foundation.BorderStroke(1.dp, Color(0xFFD9E2DE)),
                colors = ButtonDefaults.outlinedButtonColors(
                    containerColor = Color.White.copy(alpha = 0.82f),
                    contentColor = Ink,
                ),
            ) {
                Text(
                    if (registerMode) "已有账号？去登录" else "还没有账号？用手机号注册",
                    fontWeight = FontWeight.Medium,
                    fontSize = 13.sp,
                )
            }

            Spacer(Modifier.height(24.dp))

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable { agreed = !agreed }
                    .padding(vertical = 4.dp),
                horizontalArrangement = Arrangement.Center,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Box(
                    modifier = Modifier
                        .size(16.dp)
                        .background(
                            if (agreed) MindFlowMint else Color.Transparent,
                            CircleShape,
                        )
                        .border(1.dp, if (agreed) MindFlowMint else Color(0xFFB9C6C1), CircleShape),
                    contentAlignment = Alignment.Center,
                ) {
                    if (agreed) {
                        Icon(
                            Icons.Outlined.Check,
                            contentDescription = null,
                            tint = Color.White,
                            modifier = Modifier.size(11.dp),
                        )
                    }
                }
                Spacer(Modifier.width(6.dp))
                Text(
                    "阅读并同意《隐私政策》和《用户协议》",
                    fontSize = 10.sp,
                    color = MindFlowTextTertiary,
                )
            }

            Spacer(Modifier.height(10.dp))
            Text(
                "密码只发送到 MindFlow 后端；短信验证码登录待后端接口接入。",
                fontSize = 9.sp,
                lineHeight = 14.sp,
                color = MindFlowTextTertiary,
                textAlign = TextAlign.Start,
            )
        }
    }
}

private fun Modifier.drawHighlight(): Modifier = this.drawBehind {
    drawRoundRect(
        color = Lime.copy(alpha = 0.85f),
        topLeft = Offset(-4.dp.toPx(), size.height * 0.58f),
        size = Size(size.width + 10.dp.toPx(), size.height * 0.36f),
        cornerRadius = CornerRadius(10.dp.toPx()),
    )
}

@Composable
private fun PlayfulBackground() {
    Canvas(Modifier.fillMaxSize()) {
        // 左上淡黄团
        drawCircle(
            brush = Brush.radialGradient(
                listOf(Color(0xFFFFF3B8).copy(alpha = 0.55f), Color.Transparent),
                center = Offset(size.width * 0.08f, size.height * 0.16f),
                radius = size.width * 0.55f,
            ),
            radius = size.width * 0.55f,
            center = Offset(size.width * 0.08f, size.height * 0.16f),
        )
        // 右上青绿团
        drawCircle(
            brush = Brush.radialGradient(
                listOf(Color(0xFFC9EFA9).copy(alpha = 0.75f), Color.Transparent),
                center = Offset(size.width * 0.92f, size.height * 0.20f),
                radius = size.width * 0.48f,
            ),
            radius = size.width * 0.48f,
            center = Offset(size.width * 0.92f, size.height * 0.20f),
        )
        // 左下薄荷团
        drawCircle(
            brush = Brush.radialGradient(
                listOf(Color(0xFFDFF6E4).copy(alpha = 0.8f), Color.Transparent),
                center = Offset(size.width * 0.10f, size.height * 0.86f),
                radius = size.width * 0.42f,
            ),
            radius = size.width * 0.42f,
            center = Offset(size.width * 0.10f, size.height * 0.86f),
        )

        // 星星
        val stars = listOf(
            Triple(0.26f, 0.245f, Color(0xFF67E8F9)),
            Triple(0.72f, 0.40f, Color(0xFFFBBF24)),
            Triple(0.86f, 0.145f, Color(0xFFA7F3D0)),
            Triple(0.16f, 0.52f, Color(0xFFFCD34D)),
        )
        stars.forEachIndexed { index, (fx, fy, color) ->
            val cx = size.width * fx
            val cy = size.height * fy
            val r = (5.dp.toPx() + index * 1.4.dp.toPx())
            val path = Path().apply {
                moveTo(cx, cy - r)
                quadraticTo(cx + r * 0.24f, cy - r * 0.24f, cx + r, cy)
                quadraticTo(cx + r * 0.24f, cy + r * 0.24f, cx, cy + r)
                quadraticTo(cx - r * 0.24f, cy + r * 0.24f, cx - r, cy)
                quadraticTo(cx - r * 0.24f, cy - r * 0.24f, cx, cy - r)
                close()
            }
            drawPath(path, color)
        }
    }
}

@Composable
private fun PillField(
    value: String,
    onValueChange: (String) -> Unit,
    placeholder: String,
    password: Boolean = false,
    keyboardPhone: Boolean = false,
) {
    var revealed by remember { mutableStateOf(false) }
    OutlinedTextField(
        value = value,
        onValueChange = onValueChange,
        modifier = Modifier.fillMaxWidth(),
        placeholder = { Text(placeholder, color = Color(0xFF9AA6A2), fontSize = 13.sp) },
        singleLine = true,
        visualTransformation = if (password && !revealed) {
            PasswordVisualTransformation()
        } else {
            VisualTransformation.None
        },
        trailingIcon = if (password) {
            {
                Text(
                    if (revealed) "隐藏" else "显示",
                    fontSize = 10.sp,
                    color = Color(0xFF8A9692),
                    modifier = Modifier
                        .clickable { revealed = !revealed }
                        .padding(horizontal = 12.dp),
                )
            }
        } else {
            null
        },
        keyboardOptions = androidx.compose.foundation.text.KeyboardOptions(
            keyboardType = if (keyboardPhone) {
                androidx.compose.ui.text.input.KeyboardType.Phone
            } else {
                androidx.compose.ui.text.input.KeyboardType.Text
            },
        ),
        shape = RoundedCornerShape(999.dp),
        colors = OutlinedTextFieldDefaults.colors(
            focusedBorderColor = MindFlowMint,
            unfocusedBorderColor = Color.White,
            focusedContainerColor = Color.White,
            unfocusedContainerColor = Color.White.copy(alpha = 0.92f),
            cursorColor = MindFlowMint,
            focusedTextColor = Ink,
            unfocusedTextColor = Ink,
        ),
    )
}
