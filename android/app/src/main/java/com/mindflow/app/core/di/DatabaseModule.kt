package com.mindflow.app.core.di

import android.content.Context
import androidx.room.Room
import com.mindflow.app.core.database.CachedMessageDao
import com.mindflow.app.core.database.MindFlowDatabase
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.android.qualifiers.ApplicationContext
import dagger.hilt.components.SingletonComponent
import javax.inject.Singleton

@Module
@InstallIn(SingletonComponent::class)
object DatabaseModule {
    @Provides
    @Singleton
    fun provideDatabase(@ApplicationContext context: Context): MindFlowDatabase =
        Room.databaseBuilder(context, MindFlowDatabase::class.java, "mindflow.db").build()

    @Provides
    fun provideCachedMessageDao(database: MindFlowDatabase): CachedMessageDao =
        database.cachedMessageDao()
}
