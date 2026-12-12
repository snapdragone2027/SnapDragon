package com.snapdragon.customer.download

import android.content.Context
import android.net.Uri
import androidx.media3.common.util.UnstableApi
import androidx.media3.exoplayer.offline.DownloadRequest
import androidx.media3.exoplayer.offline.DownloadService
import com.snapdragon.customer.data.SnapDatabase
import com.snapdragon.customer.extractor.MediaCandidate
import java.util.UUID

@UnstableApi
object AdaptiveDownloadEngine {
    fun enqueue(context:Context,candidate:MediaCandidate):String {
        require(candidate.isAdaptive) { "An HLS or DASH manifest is required." }
        require(candidate.mediaUrl.startsWith("https://") || candidate.mediaUrl.startsWith("http://")) { "Only HTTP(S) manifests can be downloaded." }
        val id=UUID.randomUUID().toString()
        val request=DownloadRequest.Builder(id,Uri.parse(candidate.mediaUrl))
            .setMimeType(candidate.mimeType ?: if(candidate.isHls) "application/x-mpegURL" else "application/dash+xml").build()
        SnapDatabase(context.applicationContext).addAdaptiveDownload(id,candidate.title,candidate.mediaUrl)
        DownloadService.sendAddDownload(context,SnapDownloadService::class.java,request,false)
        return id
    }

    fun pause(context:Context,id:String) {
        AdaptiveMediaStore.downloadManager(context).setStopReason(id,1)
    }

    fun resume(context:Context,id:String) {
        AdaptiveMediaStore.downloadManager(context).setStopReason(id,0)
    }

    fun remove(context:Context,id:String) {
        AdaptiveMediaStore.downloadManager(context).removeDownload(id)
        SnapDatabase(context.applicationContext).updateAdaptiveDownload(id,"REMOVED",0f,0L)
    }
}
