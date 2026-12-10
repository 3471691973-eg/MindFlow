package com.mindflow.app.core.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable

private val LightColors = lightColorScheme(
    primary = MindFlowBlue,
    secondary = MindFlowTeal,
    surface = MindFlowSurface,
)

private val DarkColors = darkColorScheme(
    primary = MindFlowBlueDark,
    secondary = MindFlowTealDark,
    surface = MindFlowSurfaceDark,
)

@Composable
fun MindFlowTheme(
    darkTheme: Boolean = isSystemInDarkTheme(),
    content: @Composable () -> Unit,
) {
    MaterialTheme(
        colorScheme = if (darkTheme) DarkColors else LightColors,
        typography = MindFlowTypography,
        content = content,
    )
}
