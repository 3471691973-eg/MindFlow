package com.mindflow.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.mindflow.app.ui.MindFlowViewModel
import com.mindflow.app.ui.theme.MindFlowInk
import com.mindflow.app.ui.theme.MindFlowLineSoft
import com.mindflow.app.ui.theme.MindFlowMint
import com.mindflow.app.ui.theme.MindFlowRed
import com.mindflow.app.ui.theme.MindFlowSurface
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

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(
                Brush.verticalGradient(listOf(Color(0xFF0B0B0C), Color(0xFF07110F))),
            )
            .statusBarsPadding()
            .navigationBarsPadding()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 24.dp, vertical = 32.dp),
        verticalArrangement = Arrangement.Center,
    ) {
        Box(
            Modifier
                .size(52.dp)
                .background(MindFlowMint, RoundedCornerShape(15.dp)),
            contentAlignment = Alignment.Center,
        ) {
            Text("M", color = MindFlowInk, fontWeight = FontWeight.Bold, fontSize = 20.sp)
        }
        Spacer(Modifier.height(18.dp))
        Text(
            if (registerMode) "创建 MindFlow 账号" else "登录 MindFlow",
            style = MaterialTheme.typography.headlineLarge,
            color = MindFlowText,
        )
        Spacer(Modifier.height(6.dp))
        Text(
            "登录后，AI 对话与长期记忆由后端保存并按账号隔离。",
            style = MaterialTheme.typography.bodySmall,
            color = MindFlowTextTertiary,
        )

        Spacer(Modifier.height(26.dp))

        AuthField(
            value = username,
            onValueChange = { username = it },
            label = "用户名",
            placeholder = "3–30 个字符",
        )
        Spacer(Modifier.height(12.dp))
        AuthField(
            value = password,
            onValueChange = { password = it },
            label = "密码",
            placeholder = if (registerMode) "至少 8 个字符" else "输入密码",
            password = true,
        )

        if (registerMode) {
            Spacer(Modifier.height(12.dp))
            AuthField(
                value = passwordConfirm,
                onValueChange = { passwordConfirm = it },
                label = "确认密码",
                placeholder = "再次输入密码",
                password = true,
            )
            Spacer(Modifier.height(12.dp))
            AuthField(
                value = displayName,
                onValueChange = { displayName = it },
                label = "显示名称（可选）",
                placeholder = "默认使用用户名",
            )
            Spacer(Modifier.height(12.dp))
            AuthField(
                value = email,
                onValueChange = { email = it },
                label = "邮箱（可选）",
                placeholder = "name@example.com",
            )
        }

        if (!errorText.isNullOrBlank()) {
            Spacer(Modifier.height(14.dp))
            Text(
                errorText,
                color = MindFlowRed,
                fontSize = 12.sp,
                modifier = Modifier
                    .fillMaxWidth()
                    .background(MindFlowRed.copy(alpha = 0.10f), RoundedCornerShape(10.dp))
                    .padding(horizontal = 12.dp, vertical = 9.dp),
            )
        }

        Spacer(Modifier.height(22.dp))

        Button(
            onClick = { submit() },
            enabled = !authBusy,
            modifier = Modifier
                .fillMaxWidth()
                .height(50.dp),
            shape = RoundedCornerShape(16.dp),
            colors = ButtonDefaults.buttonColors(
                containerColor = MindFlowMint,
                contentColor = MindFlowInk,
                disabledContainerColor = MindFlowMint.copy(alpha = 0.4f),
                disabledContentColor = MindFlowInk.copy(alpha = 0.5f),
            ),
        ) {
            if (authBusy) {
                CircularProgressIndicator(
                    modifier = Modifier.size(18.dp),
                    strokeWidth = 2.dp,
                    color = MindFlowInk,
                )
                Spacer(Modifier.size(8.dp))
                Text("请稍候…")
            } else {
                Text(if (registerMode) "注册并登录" else "登录", fontWeight = FontWeight.SemiBold)
            }
        }

        Spacer(Modifier.height(10.dp))

        TextButton(
            onClick = { switchMode() },
            enabled = !authBusy,
            modifier = Modifier.align(Alignment.CenterHorizontally),
        ) {
            Text(
                if (registerMode) "已有账号？返回登录" else "还没有账号？创建账号",
                color = MindFlowTextSecondary,
                fontSize = 12.sp,
            )
        }

        Spacer(Modifier.height(28.dp))
        Text(
            "密码只发送到 MindFlow 后端；access / refresh 令牌使用 Android Keystore 加密保存。",
            color = MindFlowTextTertiary,
            fontSize = 10.sp,
            lineHeight = 16.sp,
        )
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
    Column {
        Text(label, color = MindFlowTextSecondary, fontSize = 11.sp)
        Spacer(Modifier.height(5.dp))
        OutlinedTextField(
            value = value,
            onValueChange = onValueChange,
            modifier = Modifier.fillMaxWidth(),
            placeholder = { Text(placeholder, color = MindFlowTextTertiary, fontSize = 12.sp) },
            singleLine = true,
            visualTransformation = if (password) PasswordVisualTransformation() else androidx.compose.ui.text.input.VisualTransformation.None,
            shape = RoundedCornerShape(14.dp),
            colors = OutlinedTextFieldDefaults.colors(
                focusedBorderColor = MindFlowMint,
                unfocusedBorderColor = MindFlowLineSoft,
                focusedContainerColor = MindFlowSurface,
                unfocusedContainerColor = MindFlowSurface,
                cursorColor = MindFlowMint,
                focusedTextColor = MindFlowText,
                unfocusedTextColor = MindFlowText,
            ),
        )
    }
}
