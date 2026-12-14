package com.mindflow.app.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.EnterTransition
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material.icons.outlined.Assignment
import androidx.compose.material.icons.outlined.AutoAwesome
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.Description
import androidx.compose.material.icons.outlined.Folder
import androidx.compose.material.icons.outlined.Home
import androidx.compose.material.icons.outlined.Link
import androidx.compose.material.icons.outlined.Memory
import androidx.compose.material.icons.outlined.Menu
import androidx.compose.material.icons.outlined.Notifications
import androidx.compose.material.icons.outlined.Person
import androidx.compose.material.icons.outlined.PlayArrow
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material.icons.outlined.VerifiedUser
import androidx.compose.material3.DrawerValue
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalDrawerSheet
import androidx.compose.material3.ModalNavigationDrawer
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.rememberDrawerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import com.mindflow.app.data.model.SessionState
import com.mindflow.app.data.model.UserProfile
import com.mindflow.app.ui.screens.ApprovalsScreen
import com.mindflow.app.ui.screens.AssistantScreen
import com.mindflow.app.ui.screens.DailyBriefScreen
import com.mindflow.app.ui.screens.DeliveryScreen
import com.mindflow.app.ui.screens.DevicesScreen
import com.mindflow.app.ui.screens.ExecutionScreen
import com.mindflow.app.ui.screens.LoginScreen
import com.mindflow.app.ui.screens.MemoryScreen
import com.mindflow.app.ui.screens.MessagesScreen
import com.mindflow.app.ui.screens.ProfileScreen
import com.mindflow.app.ui.screens.ProjectsScreen
import com.mindflow.app.ui.screens.TaskDetailScreen
import com.mindflow.app.ui.screens.TasksScreen
import com.mindflow.app.ui.screens.WelcomeScreen
import com.mindflow.app.ui.components.BrandLogo
import com.mindflow.app.ui.components.FlowSplash
import com.mindflow.app.ui.theme.MindFlowBg
import com.mindflow.app.ui.theme.MindFlowGreen
import com.mindflow.app.ui.theme.MindFlowInk
import com.mindflow.app.ui.theme.MindFlowLine
import com.mindflow.app.ui.theme.MindFlowMint
import com.mindflow.app.ui.theme.MindFlowSurface
import com.mindflow.app.ui.theme.MindFlowText
import com.mindflow.app.ui.theme.MindFlowTextSecondary
import com.mindflow.app.ui.theme.MindFlowTextTertiary
import kotlinx.coroutines.launch

object Routes {
    const val ASSISTANT = "assistant"
    const val MESSAGES = "messages"
    const val TASKS = "tasks"
    const val PROFILE = "profile"

    const val TASK_DETAIL = "task/{taskId}"
    const val MEMORY = "memory"
    const val PROJECTS = "projects"
    const val BRIEF = "brief"
    const val CONNECTIONS = "connections"
    const val APPROVALS = "approvals"
    const val EXECUTION = "execution"
    const val DELIVERY = "delivery"

    fun taskDetail(taskId: String) = "task/$taskId"
}

private data class DrawerEntry(
    val route: String,
    val label: String,
    val icon: ImageVector,
)

private val drawerGroups = listOf(
    "工作区" to listOf(
        DrawerEntry(Routes.ASSISTANT, "AI 助手", Icons.Outlined.AutoAwesome),
        DrawerEntry(Routes.MESSAGES, "消息", Icons.Outlined.Notifications),
        DrawerEntry(Routes.TASKS, "任务", Icons.Outlined.Assignment),
        DrawerEntry(Routes.PROFILE, "我的", Icons.Outlined.Person),
        DrawerEntry(Routes.MEMORY, "记忆中心", Icons.Outlined.Memory),
        DrawerEntry(Routes.PROJECTS, "项目管理", Icons.Outlined.Folder),
    ),
    "运行与连接" to listOf(
        DrawerEntry(Routes.BRIEF, "每日总结", Icons.Outlined.Description),
        DrawerEntry(Routes.CONNECTIONS, "连接管理", Icons.Outlined.Link),
        DrawerEntry(Routes.APPROVALS, "待你决定", Icons.Outlined.VerifiedUser),
        DrawerEntry(Routes.EXECUTION, "执行跟踪", Icons.Outlined.PlayArrow),
        DrawerEntry(Routes.DELIVERY, "结果审核", Icons.Outlined.CheckCircle),
    ),
)

@Composable
fun MindFlowApp() {
    var splashDone by rememberSaveable { mutableStateOf(false) }

    Box(Modifier.fillMaxSize().background(MindFlowBg)) {
        if (splashDone) {
            MindFlowContent()
        }
        AnimatedVisibility(
            visible = !splashDone,
            enter = EnterTransition.None,
            exit = fadeOut(tween(durationMillis = 220)),
        ) {
            FlowSplash(onFinished = { splashDone = true })
        }
    }
}

@Composable
private fun MindFlowContent() {
    val navController = rememberNavController()
    val viewModel: MindFlowViewModel = viewModel()
    val session by viewModel.session.collectAsStateWithLifecycle()

    when (session) {
        SessionState.Checking -> {
            SessionLoading()
            return
        }

        SessionState.LoggedOut -> {
            LoginScreen(viewModel = viewModel)
            return
        }

        is SessionState.LoggedIn -> Unit
    }

    val user = (session as SessionState.LoggedIn).user
    val backStackEntry by navController.currentBackStackEntryAsState()
    val route = backStackEntry?.destination?.route ?: Routes.ASSISTANT
    val drawerState = rememberDrawerState(DrawerValue.Closed)
    val scope = rememberCoroutineScope()
    var entered by rememberSaveable(user.id) { mutableStateOf(false) }

    val openDrawer: () -> Unit = { scope.launch { drawerState.open() } }
    val closeDrawer: () -> Unit = { scope.launch { drawerState.close() } }

    val navigate: (String) -> Unit = { target ->
        closeDrawer()
        if (target == Routes.ASSISTANT) {
            // AI 对话作为根页面保留，返回时状态不丢
            navController.popBackStack(Routes.ASSISTANT, inclusive = false)
        } else {
            navController.navigate(target) {
                popUpTo(Routes.ASSISTANT)
                launchSingleTop = true
            }
        }
    }

    val openTask: (String) -> Unit = { taskId ->
        navController.navigate(Routes.taskDetail(taskId))
    }

    if (!entered) {
        WelcomeScreen(
            viewModel = viewModel,
            userName = user.displayName,
            onEnter = { entered = true },
        )
        return
    }

    ModalNavigationDrawer(
        drawerState = drawerState,
        drawerContent = {
            ModalDrawerSheet(
                drawerContainerColor = MindFlowSurface,
                drawerContentColor = MindFlowText,
                modifier = Modifier
                    .width(300.dp)
                    .fillMaxHeight(),
            ) {
                DrawerContent(
                    currentRoute = route,
                    user = user,
                    onNavigate = navigate,
                    onClose = closeDrawer,
                )
            }
        },
    ) {
        Scaffold(
            containerColor = MindFlowBg,
            topBar = {
                MindFlowTopBar(
                    title = titleFor(route),
                    initial = user.displayInitial,
                    showBack = route == Routes.TASK_DETAIL,
                    onBack = { navController.popBackStack() },
                    onMenu = openDrawer,
                    onSearch = { navigate(Routes.MESSAGES) },
                )
            },
        ) { padding ->
            NavHost(
                navController = navController,
                startDestination = Routes.ASSISTANT,
                modifier = Modifier.padding(padding),
            ) {
                composable(Routes.ASSISTANT) {
                    AssistantScreen(viewModel = viewModel, onOpenTask = openTask, onNavigate = navigate)
                }
                composable(Routes.MESSAGES) {
                    MessagesScreen(viewModel = viewModel, onOpenTask = openTask, onNavigate = navigate)
                }
                composable(Routes.TASKS) {
                    TasksScreen(viewModel = viewModel, onOpenTask = openTask)
                }
                composable(Routes.PROFILE) {
                    ProfileScreen(viewModel = viewModel, onNavigate = navigate)
                }
                composable(Routes.TASK_DETAIL) { entry ->
                    TaskDetailScreen(
                        taskId = entry.arguments?.getString("taskId").orEmpty(),
                        viewModel = viewModel,
                    )
                }
                composable(Routes.MEMORY) { MemoryScreen(viewModel = viewModel) }
                composable(Routes.PROJECTS) { ProjectsScreen(viewModel = viewModel, onOpenTask = openTask) }
                composable(Routes.BRIEF) { DailyBriefScreen(viewModel = viewModel, onOpenTask = openTask) }
                composable(Routes.CONNECTIONS) { DevicesScreen(viewModel = viewModel) }
                composable(Routes.APPROVALS) { ApprovalsScreen(viewModel = viewModel, onOpenTask = openTask) }
                composable(Routes.EXECUTION) { ExecutionScreen(viewModel = viewModel, onOpenTask = openTask) }
                composable(Routes.DELIVERY) { DeliveryScreen(viewModel = viewModel, onOpenTask = openTask) }
            }
        }
    }
}

@Composable
private fun DrawerContent(
    currentRoute: String,
    user: UserProfile,
    onNavigate: (String) -> Unit,
    onClose: () -> Unit,
) {
    Column(Modifier.fillMaxSize().padding(18.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            BrandLogo(Modifier.size(36.dp))
            Spacer(Modifier.width(10.dp))
            Column(Modifier.weight(1f)) {
                Text("MindFlow", style = MaterialTheme.typography.titleMedium, color = MindFlowText)
                Text("个人 AI 助手", style = MaterialTheme.typography.labelSmall, color = MindFlowTextTertiary)
            }
            IconButton(onClick = onClose) {
                Icon(
                    Icons.Outlined.Close,
                    contentDescription = "关闭菜单",
                    tint = MindFlowTextTertiary,
                )
            }
        }
        Spacer(Modifier.height(22.dp))

        drawerGroups.forEach { (group, entries) ->
            Text(
                group,
                style = MaterialTheme.typography.labelSmall,
                color = MindFlowTextTertiary,
                modifier = Modifier.padding(start = 10.dp, bottom = 8.dp),
            )
            entries.forEach { entry ->
                val selected = currentRoute == entry.route
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(
                            if (selected) MindFlowMint else MindFlowSurface,
                            RoundedCornerShape(999.dp),
                        )
                        .clickable { onNavigate(entry.route) }
                        .padding(horizontal = 12.dp, vertical = 11.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Icon(
                        entry.icon,
                        contentDescription = entry.label,
                        tint = if (selected) MindFlowInk else MindFlowTextSecondary,
                        modifier = Modifier.size(18.dp),
                    )
                    Spacer(Modifier.width(10.dp))
                    Text(
                        entry.label,
                        color = if (selected) MindFlowInk else MindFlowTextSecondary,
                        fontSize = 13.sp,
                        fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal,
                    )
                    if (entry.route == Routes.ASSISTANT) {
                        Spacer(Modifier.weight(1f))
                        Text(
                            "当前",
                            color = MindFlowInk.copy(alpha = 0.55f),
                            fontSize = 9.sp,
                        )
                    }
                }
                Spacer(Modifier.height(3.dp))
            }
            Spacer(Modifier.height(14.dp))
        }

        Spacer(Modifier.weight(1f))
        HorizontalDivider(color = MindFlowLine)
        Spacer(Modifier.height(12.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(6.dp).background(MindFlowGreen, CircleShape))
            Spacer(Modifier.width(6.dp))
            Text("3 台设备已同步", color = MindFlowTextTertiary, fontSize = 10.sp)
        }
        Spacer(Modifier.height(10.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(
                Modifier.size(32.dp).background(MindFlowMint, CircleShape),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    user.displayInitial,
                    color = MindFlowInk,
                    fontWeight = FontWeight.Bold,
                    fontSize = 12.sp,
                )
            }
            Spacer(Modifier.width(8.dp))
            Column {
                Text(
                    user.displayName,
                    color = MindFlowText,
                    fontSize = 12.sp,
                    fontWeight = FontWeight.Medium,
                )
                Text(
                    "个人版 · ${user.timezone}",
                    color = MindFlowTextTertiary,
                    fontSize = 9.sp,
                )
            }
        }
    }
}

@Composable
private fun MindFlowTopBar(
    title: String,
    initial: String,
    showBack: Boolean,
    onBack: () -> Unit,
    onMenu: () -> Unit,
    onSearch: () -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .background(MindFlowBg.copy(alpha = 0.96f))
            .statusBarsPadding()
            .height(56.dp)
            .padding(horizontal = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        IconButton(onClick = if (showBack) onBack else onMenu) {
            Icon(
                if (showBack) Icons.AutoMirrored.Outlined.ArrowBack else Icons.Outlined.Menu,
                contentDescription = if (showBack) "返回" else "打开菜单",
                tint = MindFlowTextSecondary,
            )
        }
        Column {
            Text(
                title,
                style = MaterialTheme.typography.titleMedium,
                color = MindFlowText,
                fontWeight = FontWeight.SemiBold,
            )
            Text(
                "MindFlow · 个人 AI 助手",
                style = MaterialTheme.typography.labelSmall,
                color = MindFlowTextTertiary,
            )
        }
        Spacer(Modifier.weight(1f))
        IconButton(onClick = onSearch) {
            Icon(
                Icons.Outlined.Search,
                contentDescription = "搜索消息",
                tint = MindFlowTextSecondary,
                modifier = Modifier.size(19.dp),
            )
        }
        Box(
            Modifier
                .size(30.dp)
                .background(MindFlowMint, CircleShape),
            contentAlignment = Alignment.Center,
        ) {
            Text(initial, color = MindFlowInk, fontWeight = FontWeight.Bold, fontSize = 11.sp)
        }
        Spacer(Modifier.width(6.dp))
    }
}

@Composable
private fun SessionLoading() {
    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(MindFlowBg),
        contentAlignment = Alignment.Center,
    ) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            CircularProgressIndicator(
                modifier = Modifier.size(28.dp),
                strokeWidth = 2.dp,
                color = MindFlowMint,
            )
            Spacer(Modifier.height(12.dp))
            Text("正在恢复登录状态…", color = MindFlowTextTertiary, fontSize = 11.sp)
        }
    }
}

private fun titleFor(route: String): String = when (route) {
    Routes.ASSISTANT -> "MindFlow"
    Routes.MESSAGES -> "消息"
    Routes.TASKS -> "任务"
    Routes.PROFILE -> "我的"
    Routes.TASK_DETAIL -> "任务详情"
    Routes.MEMORY -> "记忆中心"
    Routes.PROJECTS -> "项目管理"
    Routes.BRIEF -> "每日总结"
    Routes.CONNECTIONS -> "连接管理"
    Routes.APPROVALS -> "待你决定"
    Routes.EXECUTION -> "执行跟踪"
    Routes.DELIVERY -> "结果审核"
    else -> "MindFlow"
}
