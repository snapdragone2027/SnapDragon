package com.snapdragon.customer.download

import android.app.Notification
import android.content.Context
import androidx.media3.common.util.UnstableApi
import androidx.media3.database.StandaloneDatabaseProvider
import androidx.media3.datasource.DefaultHttpDataSource
import androidx.media3.datasource.cache.NoOpCacheEvictor
import androidx.media3.datasource.cache.SimpleCache
import androidx.media3.exoplayer.offline.Download
import androidx.media3.exoplayer.offline.DownloadManager
import androidx.media3.exoplayer.offline.DownloadNotificationHelper
import androidx.media3.exoplayer.offline.DownloadService
import androidx.media3.exoplayer.scheduler.Scheduler
import com.snapdragon.customer.data.SnapDatabase
import java.io.File
import java.util.concurrent.Executors

@UnstableApi
class SnapDownloadService:DownloadService(NOTIFICATION_ID,DEFAULT_FOREGROUND_NOTIFICATION_UPDATE_INTERVAL,CHANNEL_ID,androidx.media3.exoplayer.R.string.exo_download_notification_channel_name,0) {
    override fun getDownloadManager():DownloadManager=Holder.manager(this)
    override fun getScheduler():Scheduler?=null
    override fun getForegroundNotification(downloads:List<Download>,notMetRequirements:Int):Notification=
        Holder.notifications(this).buildProgressNotification(this,android.R.drawable.stat_sys_download,null,null,downloads,notMetRequirements)

    private object Holder {
        @Volatile private var manager:DownloadManager?=null
        @Volatile private var cache:SimpleCache?=null
        @Volatile private var database:StandaloneDatabaseProvider?=null
        @Volatile private var helper:DownloadNotificationHelper?=null
        @Synchronized fun manager(context:Context):DownloadManager {
            manager?.let{return it}
            val app=context.applicationContext
            val db=database?:StandaloneDatabaseProvider(app).also{database=it}
            val dir=File(app.getExternalFilesDir(null)?:app.filesDir,"adaptive-media-cache")
            val c=cache?:SimpleCache(dir,NoOpCacheEvictor(),db).also{cache=it}
            return DownloadManager(app,db,c,DefaultHttpDataSource.Factory(),Executors.newFixedThreadPool(3)).also { created ->
                created.maxParallelDownloads=3
                created.addListener(object:DownloadManager.Listener {
                    private val records=SnapDatabase(app)
                    override fun onDownloadChanged(manager:DownloadManager,download:Download,finalException:Exception?) {
                        val state=when(download.state) {
                            Download.STATE_QUEUED->"QUEUED";Download.STATE_STOPPED->"PAUSED";Download.STATE_DOWNLOADING->"DOWNLOADING"
                            Download.STATE_COMPLETED->"COMPLETED";Download.STATE_FAILED->"FAILED";Download.STATE_REMOVING->"REMOVING"
                            Download.STATE_RESTARTING->"RESTARTING";else->"UNKNOWN"
                        }
                        records.updateAdaptiveDownload(download.request.id,state,download.percentDownloaded,download.bytesDownloaded)
                    }
                    override fun onDownloadRemoved(manager:DownloadManager,download:Download) {
                        records.updateAdaptiveDownload(download.request.id,"REMOVED",download.percentDownloaded,download.bytesDownloaded)
                    }
                })
                manager=created
            }
        }
        @Synchronized fun notifications(context:Context):DownloadNotificationHelper=
            helper?:DownloadNotificationHelper(context.applicationContext,CHANNEL_ID).also{helper=it}
    }
    companion object { private const val NOTIFICATION_ID=7101;private const val CHANNEL_ID="snapdragon_adaptive_downloads" }
}
