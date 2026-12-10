package com.mindflow.app.feature.home.di

import com.mindflow.app.feature.home.data.DefaultHealthRepository
import com.mindflow.app.feature.home.data.HealthRepository
import dagger.Binds
import dagger.Module
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import javax.inject.Singleton

@Module
@InstallIn(SingletonComponent::class)
abstract class HomeModule {
    @Binds
    @Singleton
    abstract fun bindHealthRepository(repository: DefaultHealthRepository): HealthRepository
}
