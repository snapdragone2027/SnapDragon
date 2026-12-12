package com.snapdragon.customer.download

import android.app.DownloadManager
import android.content.Context
import com.snapdragon.customer.data.DownloadRecord
import com.snapdragon.customer.data.SnapDatabase

class DownloadStatusRepository(context: Context) {
    private val manager = context.getSystemService(DownloadManager::class.java)
    private val database = SnapDatabase(context)
    fun all(): List<DownloadRecord> = database.downloads().map { row ->
        manager.query(DownloadManager.Query().setFilterById(row.downloadManagerId)).use { c ->
            if (c != null && c.moveToFirst()) {
                val status = c.getInt(c.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS))
                val reason = c.getInt(c.getColumnIndexOrThrow(DownloadManager.COLUMN_REASON))
                val local = c.getString(c.getColumnIndexOrThrow(DownloadManager.COLUMN_LOCAL_URI))
                val label = when (status) {
                    DownloadManager.STATUS_PENDING -> "PENDING"
                    DownloadManager.STATUS_RUNNING -> "RUNNING"
                    DownloadManager.STATUS_PAUSED -> "PAUSED"
                    DownloadManager.STATUS_SUCCESSFUL -> "COMPLETED"
                    DownloadManager.STATUS_FAILED -> "FAILED ($reason)"
                    else -> "UNKNOWN"
                }
                database.updateDownload(row.downloadManagerId, label, local)
                row.copy(status = label, localUri = local ?: row.localUri)
            } else row
        }
    }
    fun remove(managerId: Long) {
        manager.remove(managerId)
        database.updateDownload(managerId, "REMOVED")
    }
}
