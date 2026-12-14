package com.mindflow.app.ui.screens

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Visibility
import androidx.compose.material.icons.outlined.VisibilityOff
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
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
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.mindflow.app.ui.MindFlowViewModel
import com.mindflow.app.ui.components.AmbientBackground
import com.mindflow.app.ui.components.BrandLogo
import com.mindflow.app.ui.theme.MindFlowMint
import com.mindflow.app.ui.theme.MindFlowRed
import com.mindflow.app.ui.theme.MindFlowText
import com.mindflow.app.ui.theme.MindFlowTextSecondary
import com.mindflow.app.ui.theme.MindFlowTextTertiary

/**
 * 登录 / 注册。认证成功后由 MindFlowApp 切换到 Welcome 与主界面。
 * 后端契约见 docs/api/API_CONVENTIONS.md §8。
 */
@Composable
fun LoginScreen(viewModel: MindFlowViewModel) {
    val authBusy by viewModel.authBusy.collectAsStateWithLifecycle()
    val authError by viewModel.authError.collectAsStateWithLifecycle()

    var registerMode by remember { mutableStateOf(false) }
    var username by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var passwordConfirm by remember { mutableStateOf("") }
    var displayName by remember { mutableStateOf("") }
    var email by remember { mutableStateOf("") }
    var localError by remember { mutableStateOf<String?>(null) }

    fun switchMode() {
        registerMode = !registerMode
        localError = null
        viewModel.clearAuthError()
    }

    fun submit() {
        localError = null
        viewModel.clearAuthError()
        val normalizedUsername = username.trim()
        if (normalizedUsername.length !in 3..30) {
            localError = "用户名需为 3–30 个字符"
            return
        }
        if (password.isEmpty()) {
            localError = "请输入密码"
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
            if (email.isNotBlank() && !email.contains("@")) {
                localError = "邮箱格式不正确"
                return
            }
            viewModel.register(
                username = normalizedUsername,
                email = email,
                password = password,
                passwordConfirm = passwordConfirm,
                displayName = displayName,
            )
        } else {
            viewModel.login(normalizedUsername, password)
        }
    }

    val errorText = localError ?: authError

    val entrance = remember { Animatable(0f) }
    LaunchedEffect(Unit) {
        entrance.animateTo(1f, tween(420))
    }

    val cardShape = RoundedCornerShape(30.dp)

    Box(Modifier.fillMaxSize()) {
        AmbientBackground(Modifier.fillMaxSize())

        Column(
            modifier = Modifier
                .fillMaxSize()
                .statusBarsPadding()
                .navigationBarsPadding()
                .imePadding()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 22.dp, vertical = 28.dp)
                .graphicsLayer {
                    alpha = entrance.value
                    translationY = (1f - entrance.value) * 36f
                },
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.Center,
        ) {
            // 品牌区
            BrandLogo(Modifier.size(46.dp))
            Spacer(Modifier.height(12.dp))
            Text("MindFlow", fontSize = 20.sp, fontWeight = FontWeight.SemiBold, color = MindFlowText)
            Spacer(Modifier.height(2.dp))
            Text("个人 AI 助手", fontSize = 11.sp, color = MindFlowTextTertiary)

            Spacer(Modifier.height(26.dp))

            // 玻璃卡片
            Column(
                modifier = Modifier
                    .widthIn(max = 420.dp)
                    .fillMaxWidth()
                    .shadow(
                        elevation = 28.dp,
                        shape = cardShape,
                        ambientColor = MindFlowMint.copy(alpha = 0.10f),
                        spotColor = MindFlowMint.copy(alpha = 0.16f),
                    )
                    .clip(cardShape)
                    .background(
                        Brush.verticalGradient(
                            listOf(
                                Color.White.copy(alpha = 0.90f),
                                Color.White.copy(alpha = 0.72f),
                            ),
                        ),
                    )
                    .border(1.dp, Color.White.copy(alpha = 0.95f), cardShape)
                    .padding(horizontal = 22.dp, vertical = 24.dp),
            ) {
                Text(
                    if (registerMode) "创建账号" else "欢迎回来",
                    style = MaterialTheme.typography.headlineMedium,
                    color = MindFlowText,
                )
                Spacer(Modifier.height(4.dp))
                Text(
                    if (registerMode) {
                        "注册后，对话与长期记忆会安全地保存在你的账号里。"
                    } else {
                        "登录后继续你的对话、任务与长期记忆。"
                    },
                    fontSize = 11.sp,
                    lineHeight = 16.sp,
                    color = MindFlowTextTertiary,
                )

                Spacer(Modifier.height(20.dp))

                AuthField(
                    value = username,
                    onValueChange = { username = it },
                    label = "用户名",
                    placeholder = "3–30 个字符",
                )
                Spacer(Modifier.height(14.dp))
                AuthField(
                    value = password,
                    onValueChange = { password = it },
                    label = "密码",
                    placeholder = if (registerMode) "至少 8 个字符" else "输入密码",
                    password = true,
                )

                if (registerMode) {
                    Spacer(Modifier.height(14.dp))
                    AuthField(
                        value = passwordConfirm,
                        onValueChange = { passwordConfirm = it },
                        label = "确认密码",
                        placeholder = "再次输入密码",
                        password = true,
                    )
                    Spacer(Modifier.height(14.dp))
                    AuthField(
                        value = displayName,
                        onValueChange = { displayName = it },
                        label = "显示名称（可选）",
                        placeholder = "默认使用用户名",
                    )
                    Spacer(Modifier.height(14.dp))
                    AuthField(
                        value = email,
                        onValueChange = { email = it },
                        label = "邮箱（可选）",
                        placeholder = "name@example.com",
                    )
                }

                if (!errorText.isNullOrBlank()) {
                    Spacer(Modifier.height(12.dp))
                    Text(
                        errorText,
                        color = MindFlowRed,
                        fontSize = 11.sp,
                        lineHeight = 15.sp,
                        modifier = Modifier
                            .fillMaxWidth()
                            .background(MindFlowRed.copy(alpha = 0.09f), RoundedCornerShape(12.dp))
                            .padding(horizontal = 12.dp, vertical = 9.dp),
                    )
                }

                Spacer(Modifier.height(20.dp))

                Button(
                    onClick = { submit() },
                    enabled = !authBusy,
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(52.dp),
                    shape = RoundedCornerShape(18.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = MindFlowMint,
                        contentColor = Color.White,
                        disabledContainerColor = MindFlowMint.copy(alpha = 0.35f),
                        disabledContentColor = Color.White.copy(alpha = 0.7f),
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

                Spacer(Modifier.height(6.dp))

                TextButton(
                    onClick = { switchMode() },
                    enabled = !authBusy,
                    modifier = Modifier.align(Alignment.CenterHorizontally),
                ) {
                    Text(
                        if (registerMode) "已有账号？去登录" else "还没有账号？创建一个",
                        color = MindFlowTextSecondary,
                        fontSize = 12.sp,
                    )
                }
            }

            Spacer(Modifier.height(18.dp))
            Text(
                "密码只发送到 MindFlow 后端；\n令牌使用 Android Keystore 加密保存在本机。",
                color = MindFlowTextTertiary,
                fontSize = 10.sp,
                lineHeight = 15.sp,
                textAlign = TextAlign.Center,
            )
        }
    }
}

@Composable
private fun AuthField(
    value: String,
    onValueChange: (String) -> Unit,
    label: String,
    placeholder: String,
    password: Boolean = false,
) {
    var revealed by remember { mutableStateOf(false) }
    Column {
        Text(label, color = MindFlowTextSecondary, fontSize = 11.sp, fontWeight = FontWeight.Medium)
        Spacer(Modifier.height(6.dp))
        OutlinedTextField(
            value = value,
            onValueChange = onValueChange,
            modifier = Modifier.fillMaxWidth(),
            placeholder = { Text(placeholder, color = MindFlowTextTertiary, fontSize = 12.sp) },
            singleLine = true,
            visualTransformation = if (password && !revealed) {
                PasswordVisualTransformation()
            } else {
                VisualTransformation.None
            },
            trailingIcon = if (password) {
                {
                    IconButton(onClick = { revealed = !revealed }) {
                        Icon(
                            if (revealed) Icons.Outlined.VisibilityOff else Icons.Outlined.Visibility,
                            contentDescription = if (revealed) "隐藏密码" else "显示密码",
                            tint = MindFlowTextTertiary,
                            modifier = Modifier.size(18.dp),
                        )
                    }
                }
            } else {
                null
            },
            shape = RoundedCornerShape(16.dp),
            colors = OutlinedTextFieldDefaults.colors(
                focusedBorderColor = MindFlowMint,
                unfocusedBorderColor = Color(0xFFD5E1DE),
                focusedContainerColor = Color.White.copy(alpha = 0.95f),
                unfocusedContainerColor = Color.White.copy(alpha = 0.78f),
                cursorColor = MindFlowMint,
                focusedTextColor = MindFlowText,
                unfocusedTextColor = MindFlowText,
            ),
        )
    }
}
