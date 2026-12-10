package com.mindflow.app.feature.chat

import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import com.mindflow.app.R
import com.mindflow.app.core.ui.components.PageScaffold
import com.mindflow.app.core.ui.components.PlaceholderCard

@Composable
fun ChatScreen(modifier: Modifier = Modifier) {
    PageScaffold(
        title = stringResource(R.string.chat_title),
        subtitle = stringResource(R.string.chat_subtitle),
        modifier = modifier,
    ) {
        PlaceholderCard()
    }
}
