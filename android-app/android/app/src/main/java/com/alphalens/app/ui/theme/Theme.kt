package com.alphalens.app.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val AlphaColors = darkColorScheme(
    primary = Color(0xFF5B9DFF),
    onPrimary = Color.White,
    secondary = Color(0xFFA78BFA),
    background = Color(0xFF0B1220),
    onBackground = Color(0xFFEAF1FF),
    surface = Color(0xFF111B2D),
    onSurface = Color(0xFFEAF1FF),
    surfaceVariant = Color(0xFF15223A),
    onSurfaceVariant = Color(0xFF9FB0CA),
    error = Color(0xFFFF5C5C),
)

@Composable
fun AlphaLensTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = AlphaColors, content = content)
}
