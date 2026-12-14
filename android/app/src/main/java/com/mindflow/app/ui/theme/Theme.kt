package com.mindflow.app.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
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

@Composable
fun MindFlowTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = MindFlowColors,
        typography = MindFlowTypography,
        content = content,
    )
}
