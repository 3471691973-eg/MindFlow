package com.mindflow.app

import android.app.Application
import androidx.room.Room
import com.mindflow.app.data.local.MindFlowDatabase
import com.mindflow.app.data.remote.ApiFactory
import com.mindflow.app.data.remote.TokenStore
import com.mindflow.app.data.repository.MindFlowRepository

class MindFlowApplication : Application() {

    lateinit var repository: MindFlowRepository
        private set

    override fun onCreate() {
        super.onCreate()

        val database = Room.databaseBuilder(
            applicationContext,
            MindFlowDatabase::class.java,
            "mindflow.db",
        )
            .fallbackToDestructiveMigration()
            .build()

        val tokenStore = TokenStore(applicationContext)
        repository = MindFlowRepository(
            dao = database.cachedItemDao(),
            api = ApiFactory.create(BuildConfig.API_BASE_URL, tokenStore),
        )
    }
}
