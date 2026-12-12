package com.snapdragon.customer.download

import android.app.Notification
import android.content.Context
import androidx.media3.common.util.UnstableApi
import androidx.media3.database.StandaloneDatabaseProvider
import androidx.media3.datasource.DefaultHttpDataSource
import androidx.media3.exoplayer.offline.Download
import androidx.media3.exoplayer.offline.DownloadManager
import androidx.media3.exoplayer.offline.DownloadNotificationHelper
import androidx.media3.exoplayer.offline.DownloadService
import androidx.media3.exoplayer.scheduler.Scheduler
import androidx.media3.exoplayer.scheduler.Requirements
import androidx.media3.exoplayer.upstream.cache.NoOpCacheEvictor
import androidx.media3.exoplayer.upstream.cache.SimpleCache
import java.io.File
import java.util.concurrent.Executors

@UnstableApi
class SnapDownloadService : DownloadService(
    NOTIFICATION_ID,
    DEFAULT_FOREGROUND_NOTIFICATION_UPDATE_INTERVAL,
    CHANNEL_ID,
    androidx.media3.exoplayer.R.string.exo_download_notification_channel_name,
    0
) {
    override fun getDownloadManager(): DownloadManager = Holder.manager(this)
    override fun getScheduler(): Scheduler? = null
    override fun getForegroundNotification(
        downloads: MutableList<Download>,
        notMetRequirements: Int
    ): Notification = Holder.notifications(this).buildProgressNotification(
        this, android.R.drawable.stat_sys_download, null, null, downloads, notMetRequirements
    )

    private object Holder {
        @Volatile private var manager: DownloadManager? = null
        @Volatile private var cache: SimpleCache? = null
        @Volatile private var database: StandaloneDatabaseProvider? = null
        @Volatile private var notificationHelper: DownloadNotificationHelper? = null

        @Synchronized fun manager(context: Context): DownloadManager {
            manager?.let { return it }
            val app = context.applicationContext
            val db = database ?: StandaloneDatabaseProvider(app).also { database = it }
            val directory = File(app.getExternalFilesDir(null) ?: app.filesDir, "adaptive-media-cache")
            val mediaCache = cache ?: SimpleCache(directory, NoOpCacheEvictor(), db).also { cache = it }
            return DownloadManager(
                app, db, mediaCache, DefaultHttpDataSource.Factory(),
                Executors.newFixedThreadPool(3)
            ).also {
                it.maxParallelDownloads = 3
                manager = it
            }
        }

        @Synchronized fun notifications(context: Context): DownloadNotificationHelper =
            notificationHelper ?: DownloadNotificationHelper(context.applicationContext, CHANNEL_ID)
                .also { notificationHelper = it }
    }

    companion object {
        private const val NOTIFICATION_ID = 7101
        private const val CHANNEL_ID = "snapdragon_adaptive_downloads"
    }
}
