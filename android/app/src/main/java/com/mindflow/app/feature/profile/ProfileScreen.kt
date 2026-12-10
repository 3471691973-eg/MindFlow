package com.mindflow.app.feature.profile

import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import com.mindflow.app.R
import com.mindflow.app.core.ui.components.PageScaffold
import com.mindflow.app.core.ui.components.PlaceholderCard

@Composable
fun ProfileScreen(modifier: Modifier = Modifier) {
    PageScaffold(
        title = stringResource(R.string.profile_title),
        subtitle = stringResource(R.string.profile_subtitle),
        modifier = modifier,
    ) {
        PlaceholderCard()
    }
}
