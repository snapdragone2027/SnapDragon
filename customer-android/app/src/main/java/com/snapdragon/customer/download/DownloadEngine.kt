package com.snapdragon.customer.download

import android.app.DownloadManager
import android.content.Context
import android.net.Uri
import android.os.Environment
import com.snapdragon.customer.extractor.MediaCandidate

class DownloadEngine(context: Context) {
    private val manager = context.getSystemService(DownloadManager::class.java)

    fun enqueue(candidate: MediaCandidate): Long {
        require(candidate.mediaUrl.startsWith("https://") || candidate.mediaUrl.startsWith("http://")) {
            "Only HTTP(S) media URLs can be queued"
        }
        require(!candidate.isHls) { "HLS needs the segmented-download pipeline; it is not a single file" }
        val request = DownloadManager.Request(Uri.parse(candidate.mediaUrl))
            .setTitle(candidate.title)
            .setDescription("SnapDragon download")
            .addRequestHeader("Referer", candidate.headers["Referer"] ?: candidate.pageUrl)
            .addRequestHeader("User-Agent", "SnapDragon/1.0 Android")
            .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
            .setAllowedOverMetered(true)
            .setAllowedOverRoaming(false)
            .setDestinationInExternalPublicDir(
                Environment.DIRECTORY_DOWNLOADS, safeName(candidate.title, candidate.mimeType)
            )
        return manager.enqueue(request)
    }

    private fun safeName(value: String, mimeType: String?): String {
        val extension = when (mimeType?.lowercase()) {
            "video/webm" -> "webm"
            "video/3gpp" -> "3gp"
            "video/quicktime" -> "mov"
            else -> "mp4"
        }
        val base = value.replace(Regex("[^A-Za-z0-9._ -]"), "_")
            .trim().take(80).ifBlank { "SnapDragon_video" }
        return if (base.substringAfterLast('.', "").length in 2..5) base else "$base.$extension"
    }
}
