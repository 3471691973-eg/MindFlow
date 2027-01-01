package com.mindflow.app.ui.theme

import androidx.compose.ui.graphics.Color

// 苹果式极简：浅灰底 + 纯白卡 + 墨色文字，深薄荷主强调，珊瑚辅助（品牌色不变）
val MindFlowBg = Color(0xFFF5F5F7)
val MindFlowSurface = Color(0xFFFFFFFF)
val MindFlowSurfaceHigh = Color(0xFFECECF0)
val MindFlowLine = Color(0xFFD2D2D7)
val MindFlowLineSoft = Color(0xFFE8E8ED)
val MindFlowText = Color(0xFF1D1D1F)
val MindFlowTextSecondary = Color(0xFF6E6E73)
val MindFlowTextTertiary = Color(0xFF5F5F66) // v3: 加深小灰字对比度（验收清单 #6）

// v4 克制玻璃 token：近白半透明 + 浅灰细描边，只在卡片/底栏保留一点玻璃感
val GlassFill = Color(0xF2FFFFFF)        // 卡片填充 ~95% 白，干净不透色
val GlassFillSoft = Color(0xD9FFFFFF)    // 次级填充 ~85% 白
val GlassBorder = Color(0xFFE3E3E8)      // 浅灰细描边（白描边在浅底上看不见）
val GlassBorderSoft = Color(0xFFECECF0)
// v4 分段 Tab：浅灰轨道 + 纯白选中块，黑白灰为主
val SegmentTrack = Color(0xFFECECF0)
val SegmentSelected = Color(0xFFFFFFFF)
val GlassShadow = Color(0xFF1D3A36)

val MindFlowInk = Color(0xFF0B0B0C)
val MindFlowPaper = Color(0xFFF5F5F0)
val MindFlowMint = Color(0xFF0E7C72)
val MindFlowMintSoft = Color(0xFFA9EDE2)
val MindFlowAccent = Color(0xFFFF7A59)
val MindFlowGreen = Color(0xFF0E7C72)
val MindFlowWarmGrey = Color(0xFF808A86)

// 品牌 logo 色板：白底 + 深薄荷主形 + 珊瑚确认点
val MindFlowBrandCanvas = Color(0xFFFFFFFF)
val MindFlowBrandMint = Color(0xFF0E7C72)
val MindFlowBrandCoral = Color(0xFFFF7A59)

// 兼容旧命名：主色/成功统一为薄荷绿，警示/失败为珊瑚橙
val MindFlowCyan = MindFlowMint
val MindFlowTeal = MindFlowMint
val MindFlowBlue = MindFlowWarmGrey
val MindFlowViolet = MindFlowWarmGrey
val MindFlowAmber = MindFlowAccent
val MindFlowRed = Color(0xFFFF6B6B)
