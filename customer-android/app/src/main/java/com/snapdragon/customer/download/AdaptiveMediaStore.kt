package com.snapdragon.customer.download

import android.content.Context
import androidx.media3.database.StandaloneDatabaseProvider
import androidx.media3.datasource.DefaultDataSource
import androidx.media3.datasource.DefaultHttpDataSource
import androidx.media3.datasource.cache.CacheDataSource
import androidx.media3.datasource.cache.NoOpCacheEvictor
import androidx.media3.datasource.cache.SimpleCache
import androidx.media3.exoplayer.offline.DownloadManager
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import java.io.File
import java.util.concurrent.Executors

object AdaptiveMediaStore {
    @Volatile private var databaseProvider: StandaloneDatabaseProvider? = null
    @Volatile private var mediaCache: SimpleCache? = null
    @Volatile private var manager: DownloadManager? = null

    @Synchronized private fun cache(context: Context): SimpleCache {
        mediaCache?.let { return it }
        val app = context.applicationContext
        val db = databaseProvider ?: StandaloneDatabaseProvider(app).also { databaseProvider = it }
        val directory = File(app.getExternalFilesDir(null) ?: app.filesDir, "adaptive-media-cache")
        return SimpleCache(directory, NoOpCacheEvictor(), db).also { mediaCache = it }
    }

    @Synchronized fun downloadManager(context: Context): DownloadManager {
        manager?.let { return it }
        val app = context.applicationContext
        val db = databaseProvider ?: StandaloneDatabaseProvider(app).also { databaseProvider = it }
        return DownloadManager(app, db, cache(app), DefaultHttpDataSource.Factory().setUserAgent("SnapDragon/1.0 Android"),
            Executors.newFixedThreadPool(3)).also {
            it.maxParallelDownloads = 3
            manager = it
        }
    }

    fun mediaSourceFactory(context: Context): DefaultMediaSourceFactory {
        val app = context.applicationContext
        val upstream = DefaultDataSource.Factory(app, DefaultHttpDataSource.Factory())
        val cached = CacheDataSource.Factory().setCache(cache(app)).setUpstreamDataSourceFactory(upstream)
        return DefaultMediaSourceFactory(cached)
    }
}
