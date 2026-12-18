package com.mindflow.app.ui.theme

import androidx.compose.foundation.LocalIndication
import androidx.compose.material.ripple.RippleAlpha
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.LocalRippleConfiguration
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RippleConfiguration
import androidx.compose.material3.lightColorScheme
import androidx.compose.material3.ripple
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.graphics.Color

private val MindFlowColors = lightColorScheme(
    primary = MindFlowMint,
    onPrimary = Color.White,
    primaryContainer = MindFlowSurfaceHigh,
    onPrimaryContainer = MindFlowText,
    secondary = MindFlowAccent,
    onSecondary = Color.White,
    tertiary = MindFlowMint,
    onTertiary = Color.White,
    background = MindFlowBg,
    onBackground = MindFlowText,
    surface = MindFlowSurface,
    onSurface = MindFlowText,
    surfaceVariant = MindFlowSurfaceHigh,
    onSurfaceVariant = MindFlowTextSecondary,
    outline = MindFlowLine,
    outlineVariant = MindFlowLineSoft,
    error = MindFlowRed,
    onError = Color.White,
)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun MindFlowTheme(content: @Composable () -> Unit) {
    // 点击反馈：很淡的品牌薄荷色水波纹，替代默认灰色水波纹
    val mintRipple = ripple()
    val mintRippleConfig = RippleConfiguration(
        color = MindFlowMint,
        rippleAlpha = RippleAlpha(
            draggedAlpha = 0.08f,
            focusedAlpha = 0.10f,
            hoveredAlpha = 0.06f,
            pressedAlpha = 0.16f,
        ),
    )
    CompositionLocalProvider(
        LocalIndication provides mintRipple,
        LocalRippleConfiguration provides mintRippleConfig,
    ) {
        MaterialTheme(
            colorScheme = MindFlowColors,
            typography = MindFlowTypography,
            content = content,
        )
    }
}
