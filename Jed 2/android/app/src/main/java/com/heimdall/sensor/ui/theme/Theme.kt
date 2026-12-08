package com.heimdall.sensor.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

// Jed brand palette
val BrandBlue = Color(0xFF2732C7)
val BrandAmber = Color(0xFFF5761C)
val BrandRed = Color(0xFFF01000)
val BrandGreen = Color(0xFF26B549)
val BrandNavy = Color(0xFF0B1B2B)
val BrandNavySurface = Color(0xFF12263A)

private val DarkColors = darkColorScheme(
    primary = BrandBlue,
    onPrimary = Color.White,
    secondary = BrandAmber,
    onSecondary = Color.White,
    tertiary = BrandGreen,
    error = BrandRed,
    background = BrandNavy,
    onBackground = Color(0xFFE6ECF2),
    surface = BrandNavySurface,
    onSurface = Color(0xFFE6ECF2),
    surfaceVariant = Color(0xFF1C3550),
    onSurfaceVariant = Color(0xFFAEC0D2),
)

private val LightColors = lightColorScheme(
    primary = BrandBlue,
    onPrimary = Color.White,
    secondary = BrandAmber,
    onSecondary = Color.White,
    tertiary = BrandGreen,
    error = BrandRed,
    background = Color(0xFFF6F8FA),
    onBackground = BrandNavy,
    surface = Color.White,
    onSurface = BrandNavy,
)

@Composable
fun HeimdallTheme(
    darkTheme: Boolean = isSystemInDarkTheme(),
    content: @Composable () -> Unit,
) {
    MaterialTheme(
        colorScheme = if (darkTheme) DarkColors else LightColors,
        content = content,
    )
}
