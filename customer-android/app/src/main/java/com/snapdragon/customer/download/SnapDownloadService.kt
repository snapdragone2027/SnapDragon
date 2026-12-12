package com.snapdragon.customer.download

import android.app.Notification
import androidx.media3.common.util.UnstableApi
import androidx.media3.exoplayer.offline.Download
import androidx.media3.exoplayer.offline.DownloadManager
import androidx.media3.exoplayer.offline.DownloadNotificationHelper
import androidx.media3.exoplayer.offline.DownloadService
import androidx.media3.exoplayer.scheduler.Scheduler

@UnstableApi
class SnapDownloadService:DownloadService(NOTIFICATION_ID,DEFAULT_FOREGROUND_NOTIFICATION_UPDATE_INTERVAL,CHANNEL_ID,androidx.media3.exoplayer.R.string.exo_download_notification_channel_name,0) {
    override fun getDownloadManager():DownloadManager=AdaptiveMediaStore.downloadManager(this)
    override fun getScheduler():Scheduler?=null
    override fun getForegroundNotification(downloads:List<Download>,notMetRequirements:Int):Notification=
        DownloadNotificationHelper(applicationContext,CHANNEL_ID).buildProgressNotification(
            this,android.R.drawable.stat_sys_download,null,null,downloads,notMetRequirements
        )
    companion object {
        private const val NOTIFICATION_ID=7101
        private const val CHANNEL_ID="snapdragon_adaptive_downloads"
    }
}
