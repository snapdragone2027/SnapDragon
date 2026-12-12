package com.snapdragon.customer.data

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper

data class DownloadRecord(val id: Long,val downloadManagerId: Long,val title: String,val sourceUrl: String,val mediaUrl: String,val createdAt: Long,val status: String,val localUri: String?)
data class BookmarkRecord(val url:String,val title:String,val createdAt:Long)
data class AdaptiveDownloadRecord(val id: String,val title: String,val mediaUrl: String,val createdAt: Long,val status: String,val percent: Float,val bytes: Long)

class SnapDatabase(context: Context) : SQLiteOpenHelper(context,"snapdragon.db",null,3) {
    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL("CREATE TABLE downloads (id INTEGER PRIMARY KEY AUTOINCREMENT,manager_id INTEGER NOT NULL UNIQUE,title TEXT NOT NULL,source_url TEXT NOT NULL,media_url TEXT NOT NULL,created_at INTEGER NOT NULL,status TEXT NOT NULL,local_uri TEXT)")
        db.execSQL("CREATE INDEX downloads_created_at ON downloads(created_at DESC)")
        db.execSQL("CREATE TABLE history (id INTEGER PRIMARY KEY AUTOINCREMENT,url TEXT NOT NULL UNIQUE,title TEXT NOT NULL,visited_at INTEGER NOT NULL)")
        createAdaptiveTable(db)
        createBookmarksTable(db)
    }
    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
        if(oldVersion<2) createAdaptiveTable(db)
        if(oldVersion<3) createBookmarksTable(db)
    }
    private fun createBookmarksTable(db:SQLiteDatabase) {
        db.execSQL("CREATE TABLE IF NOT EXISTS bookmarks (url TEXT PRIMARY KEY,title TEXT NOT NULL,created_at INTEGER NOT NULL)")
    }
    private fun createAdaptiveTable(db: SQLiteDatabase) {
        db.execSQL("CREATE TABLE IF NOT EXISTS adaptive_downloads (id TEXT PRIMARY KEY,title TEXT NOT NULL,media_url TEXT NOT NULL,created_at INTEGER NOT NULL,status TEXT NOT NULL,percent REAL NOT NULL DEFAULT 0,bytes INTEGER NOT NULL DEFAULT 0)")
    }
    fun addDownload(managerId:Long,title:String,sourceUrl:String,mediaUrl:String):Long {
        val v=ContentValues().apply { put("manager_id",managerId);put("title",title);put("source_url",sourceUrl);put("media_url",mediaUrl);put("created_at",System.currentTimeMillis());put("status","QUEUED") }
        return writableDatabase.insertWithOnConflict("downloads",null,v,SQLiteDatabase.CONFLICT_REPLACE)
    }
    fun downloads():List<DownloadRecord> {
        val out=mutableListOf<DownloadRecord>()
        readableDatabase.query("downloads",null,null,null,null,null,"created_at DESC").use { c ->
            while(c.moveToNext()) { val ix=c.getColumnIndexOrThrow("local_uri");out+=DownloadRecord(c.getLong(c.getColumnIndexOrThrow("id")),c.getLong(c.getColumnIndexOrThrow("manager_id")),c.getString(c.getColumnIndexOrThrow("title")),c.getString(c.getColumnIndexOrThrow("source_url")),c.getString(c.getColumnIndexOrThrow("media_url")),c.getLong(c.getColumnIndexOrThrow("created_at")),c.getString(c.getColumnIndexOrThrow("status")),if(c.isNull(ix)) null else c.getString(ix)) }
        };return out
    }
    fun updateDownload(id:Long,status:String,uri:String?=null) { val v=ContentValues().apply { put("status",status);if(uri!=null)put("local_uri",uri) };writableDatabase.update("downloads",v,"manager_id=?",arrayOf(id.toString())) }
    fun addAdaptiveDownload(id:String,title:String,url:String) {
        val v=ContentValues().apply { put("id",id);put("title",title);put("media_url",url);put("created_at",System.currentTimeMillis());put("status","QUEUED");put("percent",0f);put("bytes",0L) }
        writableDatabase.insertWithOnConflict("adaptive_downloads",null,v,SQLiteDatabase.CONFLICT_REPLACE)
    }
    fun updateAdaptiveDownload(id:String,status:String,percent:Float,bytes:Long) {
        val v=ContentValues().apply { put("status",status);put("percent",percent);put("bytes",bytes) }
        writableDatabase.update("adaptive_downloads",v,"id=?",arrayOf(id))
    }
    fun adaptiveDownloads():List<AdaptiveDownloadRecord> {
        val out=mutableListOf<AdaptiveDownloadRecord>()
        readableDatabase.query("adaptive_downloads",null,null,null,null,null,"created_at DESC").use { c ->
            while(c.moveToNext()) out+=AdaptiveDownloadRecord(c.getString(c.getColumnIndexOrThrow("id")),c.getString(c.getColumnIndexOrThrow("title")),c.getString(c.getColumnIndexOrThrow("media_url")),c.getLong(c.getColumnIndexOrThrow("created_at")),c.getString(c.getColumnIndexOrThrow("status")),c.getFloat(c.getColumnIndexOrThrow("percent")),c.getLong(c.getColumnIndexOrThrow("bytes")))
        };return out
    }
    fun addBookmark(url:String,title:String) {
        val v=ContentValues().apply { put("url",url);put("title",title);put("created_at",System.currentTimeMillis()) }
        writableDatabase.insertWithOnConflict("bookmarks",null,v,SQLiteDatabase.CONFLICT_REPLACE)
    }
    fun removeBookmark(url:String) { writableDatabase.delete("bookmarks","url=?",arrayOf(url)) }
    fun bookmarks():List<BookmarkRecord> {
        val out=mutableListOf<BookmarkRecord>()
        readableDatabase.query("bookmarks",null,null,null,null,null,"created_at DESC").use { c ->
            while(c.moveToNext()) out+=BookmarkRecord(c.getString(c.getColumnIndexOrThrow("url")),c.getString(c.getColumnIndexOrThrow("title")),c.getLong(c.getColumnIndexOrThrow("created_at")))
        }
        return out
    }
    fun addHistory(url:String,title:String) {
        val v=ContentValues().apply { put("url",url);put("title",title);put("visited_at",System.currentTimeMillis()) }
        writableDatabase.insertWithOnConflict("history",null,v,SQLiteDatabase.CONFLICT_REPLACE)
    }
    fun history():List<Pair<String,String>> {
        val out=mutableListOf<Pair<String,String>>()
        readableDatabase.query("history",arrayOf("url","title"),null,null,null,null,"visited_at DESC","100").use { c -> while(c.moveToNext())out+=c.getString(0) to c.getString(1) }
        return out
    }
}
