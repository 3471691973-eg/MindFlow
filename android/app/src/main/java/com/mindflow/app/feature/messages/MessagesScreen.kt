package com.mindflow.app.feature.messages

import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import com.mindflow.app.R
import com.mindflow.app.core.ui.components.PageScaffold
import com.mindflow.app.core.ui.components.PlaceholderCard

@Composable
fun MessagesScreen(modifier: Modifier = Modifier) {
    PageScaffold(
        title = stringResource(R.string.messages_title),
        subtitle = stringResource(R.string.messages_subtitle),
        modifier = modifier,
    ) {
        PlaceholderCard()
    }
}
