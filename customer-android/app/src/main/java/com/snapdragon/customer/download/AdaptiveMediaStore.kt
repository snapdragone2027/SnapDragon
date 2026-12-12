package com.snapdragon.customer.download

import android.content.Context
import androidx.media3.common.util.UnstableApi
import androidx.media3.database.StandaloneDatabaseProvider
import androidx.media3.datasource.DefaultDataSource
import androidx.media3.datasource.DefaultHttpDataSource
import androidx.media3.datasource.cache.CacheDataSource
import androidx.media3.datasource.cache.NoOpCacheEvictor
import androidx.media3.datasource.cache.SimpleCache
import androidx.media3.exoplayer.offline.DownloadManager
import androidx.media3.exoplayer.offline.Download
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import java.io.File
import java.util.concurrent.Executors
import com.snapdragon.customer.data.SnapDatabase

@UnstableApi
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
            Executors.newFixedThreadPool(3)).also { created ->
            created.maxParallelDownloads = 3
            created.addListener(object : DownloadManager.Listener {
                private val records = SnapDatabase(app)
                override fun onDownloadChanged(manager: DownloadManager, download: Download, finalException: Exception?) {
                    val state = when (download.state) {
                        Download.STATE_QUEUED -> "QUEUED"
                        Download.STATE_STOPPED -> "PAUSED"
                        Download.STATE_DOWNLOADING -> "DOWNLOADING"
                        Download.STATE_COMPLETED -> "COMPLETED"
                        Download.STATE_FAILED -> "FAILED"
                        Download.STATE_REMOVING -> "REMOVING"
                        Download.STATE_RESTARTING -> "RESTARTING"
                        else -> "UNKNOWN"
                    }
                    records.updateAdaptiveDownload(download.request.id, state, download.percentDownloaded, download.bytesDownloaded)
                }
                override fun onDownloadRemoved(manager: DownloadManager, download: Download) {
                    records.updateAdaptiveDownload(download.request.id, "REMOVED", download.percentDownloaded, download.bytesDownloaded)
                }
            })
            manager = created
        }
    }

    fun mediaSourceFactory(context: Context): DefaultMediaSourceFactory {
        val app = context.applicationContext
        val upstream = DefaultDataSource.Factory(app, DefaultHttpDataSource.Factory().setUserAgent("SnapDragon/1.0 Android"))
        val cached = CacheDataSource.Factory().setCache(cache(app)).setUpstreamDataSourceFactory(upstream)
        return DefaultMediaSourceFactory(cached)
    }
}
