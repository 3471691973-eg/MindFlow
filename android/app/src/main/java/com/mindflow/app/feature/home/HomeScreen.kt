package com.mindflow.app.feature.home

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.mindflow.app.BuildConfig
import com.mindflow.app.R
import com.mindflow.app.core.ui.components.PageScaffold

@Composable
fun HomeRoute(viewModel: HomeViewModel = hiltViewModel()) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    HomeScreen(
        uiState = uiState,
        onCheckConnection = viewModel::checkConnection,
    )
}

@Composable
fun HomeScreen(
    uiState: HomeUiState,
    onCheckConnection: () -> Unit,
    modifier: Modifier = Modifier,
) {
    PageScaffold(
        title = stringResource(R.string.home_title),
        subtitle = stringResource(R.string.home_subtitle),
        modifier = modifier,
    ) {
        ApiInfoCard()
        Spacer(modifier = Modifier.height(16.dp))
        Button(
            onClick = onCheckConnection,
            enabled = uiState !is HomeUiState.Loading,
            modifier = Modifier.fillMaxWidth(),
        ) {
            if (uiState is HomeUiState.Loading) {
                CircularProgressIndicator(
                    modifier = Modifier.size(18.dp),
                    strokeWidth = 2.dp,
                    color = MaterialTheme.colorScheme.onPrimary,
                )
                Spacer(modifier = Modifier.width(8.dp))
            }
            Text(
                text = stringResource(
                    if (uiState is HomeUiState.Loading) R.string.checking_backend
                    else R.string.check_backend,
                ),
            )
        }
        Spacer(modifier = Modifier.height(16.dp))
        ConnectionStatusCard(uiState)
    }
}

@Composable
private fun ApiInfoCard() {
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(modifier = Modifier.padding(20.dp)) {
            Text(
                text = stringResource(R.string.api_info_title),
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.SemiBold,
            )
            Spacer(modifier = Modifier.height(8.dp))
            Text(
                text = stringResource(R.string.api_environment, BuildConfig.BUILD_ENV),
                style = MaterialTheme.typography.bodySmall,
            )
            Text(
                text = stringResource(R.string.api_base_url, BuildConfig.API_BASE_URL),
                style = MaterialTheme.typography.bodySmall,
            )
            if (BuildConfig.DEBUG) {
                Spacer(modifier = Modifier.height(8.dp))
                Text(
                    text = stringResource(R.string.dev_api_note),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}

@Composable
private fun ConnectionStatusCard(uiState: HomeUiState) {
    val isError = uiState is HomeUiState.ConnectionFailed ||
        uiState is HomeUiState.ServiceUnavailable ||
        uiState is HomeUiState.Error
    val containerColor = when {
        uiState is HomeUiState.Success -> MaterialTheme.colorScheme.primaryContainer
        isError -> MaterialTheme.colorScheme.errorContainer
        else -> MaterialTheme.colorScheme.surfaceVariant
    }

    Card(
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = containerColor),
    ) {
        Column(modifier = Modifier.padding(20.dp)) {
            Text(
                text = when (uiState) {
                    HomeUiState.Idle -> stringResource(R.string.status_idle_title)
                    HomeUiState.Loading -> stringResource(R.string.status_checking_title)
                    is HomeUiState.Success -> stringResource(R.string.status_success)
                    is HomeUiState.ConnectionFailed -> stringResource(R.string.status_connection_failed)
                    is HomeUiState.ServiceUnavailable -> stringResource(R.string.status_service_unavailable)
                    is HomeUiState.Error -> stringResource(R.string.status_error)
                },
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.SemiBold,
            )
            Spacer(modifier = Modifier.height(8.dp))
            when (uiState) {
                HomeUiState.Idle -> Text(
                    text = stringResource(R.string.status_idle),
                    style = MaterialTheme.typography.bodyMedium,
                )
                HomeUiState.Loading -> Row {
                    CircularProgressIndicator(
                        modifier = Modifier.size(18.dp),
                        strokeWidth = 2.dp,
                    )
                    Spacer(modifier = Modifier.width(8.dp))
                    Text(
                        text = stringResource(R.string.status_checking),
                        style = MaterialTheme.typography.bodyMedium,
                    )
                }
                is HomeUiState.Success -> Column {
                    Text(
                        text = stringResource(R.string.backend_version, uiState.version),
                        style = MaterialTheme.typography.bodyMedium,
                    )
                    Text(
                        text = stringResource(R.string.backend_environment, uiState.environment),
                        style = MaterialTheme.typography.bodyMedium,
                    )
                    Text(
                        text = stringResource(R.string.backend_database, uiState.database),
                        style = MaterialTheme.typography.bodyMedium,
                    )
                }
                is HomeUiState.ConnectionFailed -> Text(uiState.message)
                is HomeUiState.ServiceUnavailable -> Text(uiState.message)
                is HomeUiState.Error -> Text(uiState.message)
            }
        }
    }
}
