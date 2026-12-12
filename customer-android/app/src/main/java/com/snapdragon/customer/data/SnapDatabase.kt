package com.snapdragon.customer.data

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper

data class DownloadRecord(
    val id: Long, val downloadManagerId: Long, val title: String, val sourceUrl: String,
    val mediaUrl: String, val createdAt: Long, val status: String, val localUri: String?
)

class SnapDatabase(context: Context) : SQLiteOpenHelper(context, "snapdragon.db", null, 1) {
    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL("""CREATE TABLE downloads (
            id INTEGER PRIMARY KEY AUTOINCREMENT, manager_id INTEGER NOT NULL UNIQUE,
            title TEXT NOT NULL, source_url TEXT NOT NULL, media_url TEXT NOT NULL,
            created_at INTEGER NOT NULL, status TEXT NOT NULL, local_uri TEXT
        )""".trimIndent())
        db.execSQL("CREATE INDEX downloads_created_at ON downloads(created_at DESC)")
        db.execSQL("""CREATE TABLE history (
            id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL, visited_at INTEGER NOT NULL
        )""".trimIndent())
    }
    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) = Unit

    fun addDownload(managerId: Long, title: String, sourceUrl: String, mediaUrl: String): Long {
        val v = ContentValues().apply {
            put("manager_id", managerId); put("title", title); put("source_url", sourceUrl)
            put("media_url", mediaUrl); put("created_at", System.currentTimeMillis()); put("status", "QUEUED")
        }
        return writableDatabase.insertWithOnConflict("downloads", null, v, SQLiteDatabase.CONFLICT_REPLACE)
    }
    fun downloads(): List<DownloadRecord> {
        val out = mutableListOf<DownloadRecord>()
        readableDatabase.query("downloads", null, null, null, null, null, "created_at DESC").use { c ->
            while (c.moveToNext()) {
                val uriIndex = c.getColumnIndexOrThrow("local_uri")
                out += DownloadRecord(c.getLong(c.getColumnIndexOrThrow("id")),
                    c.getLong(c.getColumnIndexOrThrow("manager_id")),
                    c.getString(c.getColumnIndexOrThrow("title")),
                    c.getString(c.getColumnIndexOrThrow("source_url")),
                    c.getString(c.getColumnIndexOrThrow("media_url")),
                    c.getLong(c.getColumnIndexOrThrow("created_at")),
                    c.getString(c.getColumnIndexOrThrow("status")),
                    if (c.isNull(uriIndex)) null else c.getString(uriIndex))
            }
        }
        return out
    }
    fun updateDownload(managerId: Long, status: String, localUri: String? = null) {
        val v = ContentValues().apply { put("status", status); if (localUri != null) put("local_uri", localUri) }
        writableDatabase.update("downloads", v, "manager_id=?", arrayOf(managerId.toString()))
    }
    fun addHistory(url: String, title: String) {
        val v = ContentValues().apply { put("url", url); put("title", title); put("visited_at", System.currentTimeMillis()) }
        writableDatabase.insertWithOnConflict("history", null, v, SQLiteDatabase.CONFLICT_REPLACE)
    }
    fun history(): List<Pair<String, String>> {
        val out = mutableListOf<Pair<String, String>>()
        readableDatabase.query("history", arrayOf("url", "title"), null, null, null, null, "visited_at DESC", "100").use { c ->
            while (c.moveToNext()) out += c.getString(0) to c.getString(1)
        }
        return out
    }
}
