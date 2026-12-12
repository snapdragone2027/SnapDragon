package com.snapdragon.customer.download

import android.app.Notification
import androidx.media3.common.util.UnstableApi
import androidx.media3.exoplayer.offline.Download
import androidx.media3.exoplayer.offline.DownloadManager
import androidx.media3.exoplayer.offline.DownloadNotificationHelper
import androidx.media3.exoplayer.offline.DownloadService
import androidx.media3.exoplayer.scheduler.Scheduler
import com.snapdragon.customer.data.SnapDatabase

@UnstableApi
class SnapDownloadService:DownloadService(NOTIFICATION_ID,DEFAULT_FOREGROUND_NOTIFICATION_UPDATE_INTERVAL,CHANNEL_ID,androidx.media3.exoplayer.R.string.exo_download_notification_channel_name,0) {
    override fun getDownloadManager():DownloadManager {
        val manager=AdaptiveMediaStore.downloadManager(this)
        manager.addListener(object:DownloadManager.Listener {
            private val records=SnapDatabase(applicationContext)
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
        return manager
    }
    override fun getScheduler():Scheduler?=null
    override fun getForegroundNotification(downloads:List<Download>,notMetRequirements:Int):Notification=
        notificationHelper().buildProgressNotification(this,android.R.drawable.stat_sys_download,null,null,downloads,notMetRequirements)

    private fun notificationHelper():DownloadNotificationHelper =
        DownloadNotificationHelper(applicationContext,CHANNEL_ID)

    companion object {
        private const val NOTIFICATION_ID=7101
        private const val CHANNEL_ID="snapdragon_adaptive_downloads"
    }
}
