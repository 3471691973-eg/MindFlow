package com.mindflow.app.navigation

import androidx.annotation.StringRes
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Email
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.Star
import androidx.compose.ui.graphics.vector.ImageVector
import com.mindflow.app.R

data class TopLevelDestination(
    val route: Any,
    @param:StringRes val labelRes: Int,
    val icon: ImageVector,
)

val topLevelDestinations = listOf(
    TopLevelDestination(HomeDestination, R.string.nav_home, Icons.Filled.Home),
    TopLevelDestination(MessagesDestination, R.string.nav_messages, Icons.Filled.Email),
    TopLevelDestination(ChatDestination, R.string.nav_chat, Icons.Filled.Star),
    TopLevelDestination(TasksDestination, R.string.nav_tasks, Icons.Filled.Check),
    TopLevelDestination(ProfileDestination, R.string.nav_profile, Icons.Filled.Person),
)
