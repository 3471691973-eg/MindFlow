package com.mindflow.app

import android.app.Application
import androidx.room.Room
import com.mindflow.app.data.dws.DwsGatewayFactory
import com.mindflow.app.data.local.MIGRATION_1_2
import com.mindflow.app.data.local.MIGRATION_2_3
import com.mindflow.app.data.local.MIGRATION_3_4
import com.mindflow.app.data.local.MindFlowDatabase
import com.mindflow.app.data.remote.ApiFactory
import com.mindflow.app.data.remote.TokenStore
import com.mindflow.app.data.repository.AgentRepository
import com.mindflow.app.data.repository.DwsSyncRepository
import com.mindflow.app.data.repository.IntelligenceRepository
import com.mindflow.app.data.repository.MindFlowRepository

class MindFlowApplication : Application() {

    lateinit var repository: MindFlowRepository
        private set

    lateinit var dwsRepository: DwsSyncRepository
        private set

    lateinit var intelligenceRepository: IntelligenceRepository
        private set

    lateinit var agentRepository: AgentRepository
        private set

    override fun onCreate() {
        super.onCreate()

        val database = Room.databaseBuilder(
            applicationContext,
            MindFlowDatabase::class.java,
            "mindflow.db",
        )
            .addMigrations(MIGRATION_1_2, MIGRATION_2_3, MIGRATION_3_4)
            .build()

        val tokenStore = TokenStore(applicationContext)
        val apis = ApiFactory.create(BuildConfig.API_BASE_URL, tokenStore)
        repository = MindFlowRepository(
            dao = database.cachedItemDao(),
            api = apis,
        )
        dwsRepository = DwsSyncRepository(
            database = database,
            api = apis,
            gateway = DwsGatewayFactory.create(applicationContext),
        )
        intelligenceRepository = IntelligenceRepository(api = apis)
        agentRepository = AgentRepository(api = apis)
        com.mindflow.app.service.DwsUploadWorker.schedule(applicationContext)
    }
}
