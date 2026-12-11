package com.mindflow.app.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable

private val MindFlowColors = darkColorScheme(
    primary = MindFlowMint,
    onPrimary = MindFlowInk,
    primaryContainer = MindFlowSurfaceHigh,
    onPrimaryContainer = MindFlowText,
    secondary = MindFlowAccent,
    onSecondary = MindFlowInk,
    tertiary = MindFlowMint,
    onTertiary = MindFlowInk,
    background = MindFlowBg,
    onBackground = MindFlowText,
    surface = MindFlowSurface,
    onSurface = MindFlowText,
    surfaceVariant = MindFlowSurfaceHigh,
    onSurfaceVariant = MindFlowTextSecondary,
    outline = MindFlowLine,
    outlineVariant = MindFlowLineSoft,
    error = MindFlowRed,
    onError = MindFlowInk,
)

@Composable
fun MindFlowTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = MindFlowColors,
        typography = MindFlowTypography,
        content = content,
    )
}
