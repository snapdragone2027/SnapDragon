package com.snapdragon.customer.download

import android.app.DownloadManager
import android.content.Context
import android.net.Uri
import android.os.Environment
import com.snapdragon.customer.data.SnapDatabase
import com.snapdragon.customer.extractor.MediaCandidate

class DownloadEngine(context: Context) {
    private val appContext = context.applicationContext
    private val manager = appContext.getSystemService(DownloadManager::class.java)
    private val database = SnapDatabase(appContext)

    fun enqueue(candidate: MediaCandidate): Long {
        require(candidate.mediaUrl.startsWith("https://") || candidate.mediaUrl.startsWith("http://")) {
            "Only HTTP(S) media URLs can be queued"
        }
        require(!candidate.isHls) { "HLS requires the segmented media pipeline and cannot be queued as one file." }
        val request = DownloadManager.Request(Uri.parse(candidate.mediaUrl))
            .setTitle(candidate.title)
            .setDescription("SnapDragon download")
            .addRequestHeader("Referer", candidate.headers["Referer"] ?: candidate.pageUrl)
            .addRequestHeader("User-Agent", "SnapDragon/1.0 Android")
            .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
            .setAllowedOverMetered(true)
            .setAllowedOverRoaming(false)
            .setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, safeName(candidate.title, candidate.mimeType))
        val id = manager.enqueue(request)
        database.addDownload(id, candidate.title, candidate.pageUrl, candidate.mediaUrl)
        return id
    }

    private fun safeName(value: String, mimeType: String?): String {
        val extension = when (mimeType?.substringBefore(';')?.lowercase()) {
            "video/webm" -> "webm"
            "video/3gpp" -> "3gp"
            "video/quicktime" -> "mov"
            "video/mp4" -> "mp4"
            else -> "mp4"
        }
        val base = value.replace(Regex("[^A-Za-z0-9._ -]"), "_").trim().take(80).ifBlank { "SnapDragon_video" }
        val existing = base.substringAfterLast('.', "").lowercase()
        return if (existing in setOf("mp4", "webm", "3gp", "mov", "mkv")) base else "$base.$extension"
    }
}
