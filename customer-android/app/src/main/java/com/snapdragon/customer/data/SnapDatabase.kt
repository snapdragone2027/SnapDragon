package com.snapdragon.customer.data

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper

data class DownloadRecord(val id: Long,val downloadManagerId: Long,val title: String,val sourceUrl: String,val mediaUrl: String,val createdAt: Long,val status: String,val localUri: String?)
data class BookmarkRecord(val url:String,val title:String,val createdAt:Long)
data class AdaptiveDownloadRecord(val id: String,val title: String,val mediaUrl: String,val createdAt: Long,val status: String,val percent: Float,val bytes: Long)

class SnapDatabase(context: Context) : SQLiteOpenHelper(context,"snapdragon.db",null,5) {
    private val urlVault = UrlVault()
    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL("CREATE TABLE downloads (id INTEGER PRIMARY KEY AUTOINCREMENT,manager_id INTEGER NOT NULL UNIQUE,title TEXT NOT NULL,source_url TEXT NOT NULL,media_url TEXT NOT NULL,created_at INTEGER NOT NULL,status TEXT NOT NULL,local_uri TEXT)")
        db.execSQL("CREATE INDEX downloads_created_at ON downloads(created_at DESC)")
        db.execSQL("CREATE TABLE history (id INTEGER PRIMARY KEY AUTOINCREMENT,url TEXT NOT NULL,url_key TEXT NOT NULL UNIQUE,title TEXT NOT NULL,visited_at INTEGER NOT NULL)")
        createAdaptiveTable(db)
        createBookmarksTable(db)
    }
    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
        if(oldVersion<2) createAdaptiveTable(db)
        if(oldVersion<3) createBookmarksTable(db)
        if(oldVersion<4) encryptExistingUrls(db)
        if(oldVersion<5) addUrlKeys(db)
    }
    private fun addUrlKeys(db:SQLiteDatabase) {
        if (!hasColumn(db,"history","url_key")) db.execSQL("ALTER TABLE history ADD COLUMN url_key TEXT")
        if (!hasColumn(db,"bookmarks","url_key")) db.execSQL("ALTER TABLE bookmarks ADD COLUMN url_key TEXT")
        fillUrlKeys(db,"history")
        fillUrlKeys(db,"bookmarks")
        db.execSQL("CREATE UNIQUE INDEX IF NOT EXISTS idx_history_url_key ON history(url_key)")
        db.execSQL("CREATE UNIQUE INDEX IF NOT EXISTS idx_bookmarks_url_key ON bookmarks(url_key)")
    }
    private fun hasColumn(db:SQLiteDatabase,table:String,column:String):Boolean {
        db.rawQuery("PRAGMA table_info($table)",null).use { c ->
            val nameIndex=c.getColumnIndexOrThrow("name")
            while(c.moveToNext()) if(c.getString(nameIndex)==column) return true
        }
        return false
    }
    private fun fillUrlKeys(db:SQLiteDatabase,table:String) {
        val rows=mutableListOf<Pair<Long,String>>()
        db.rawQuery("SELECT rowid,url FROM $table WHERE url_key IS NULL OR url_key=''",null).use { c ->
            while(c.moveToNext()) rows+=c.getLong(0) to urlVault.decrypt(c.getString(1))
        }
        rows.forEach { (rowId,url) ->
            val values=ContentValues().apply { put("url_key",urlKey(url)) }
            db.update(table,values,"rowid=?",arrayOf(rowId.toString()))
        }
    }
    private fun urlKey(url:String):String =
        java.security.MessageDigest.getInstance("SHA-256").digest(url.toByteArray(Charsets.UTF_8))
            .joinToString("") { "%02x".format(it.toInt() and 0xff) }

    private fun encryptExistingUrls(db:SQLiteDatabase) {
        encryptColumn(db,"downloads","source_url")
        encryptColumn(db,"downloads","media_url")
        encryptColumn(db,"adaptive_downloads","media_url")
        encryptColumn(db,"history","url")
        encryptColumn(db,"bookmarks","url")
    }
    private fun encryptColumn(db:SQLiteDatabase,table:String,column:String) {
        val rows=mutableListOf<Pair<Long,String>>()
        db.rawQuery("SELECT rowid,$column FROM $table WHERE $column NOT LIKE 'enc:v1:%'",null).use { c ->
            while(c.moveToNext()) rows+=c.getLong(0) to c.getString(1)
        }
        rows.forEach { (rowId,value) ->
            val values=ContentValues().apply { put(column,urlVault.encrypt(value)) }
            db.update(table,values,"rowid=?",arrayOf(rowId.toString()))
        }
    }
    private fun createBookmarksTable(db:SQLiteDatabase) {
        db.execSQL("CREATE TABLE IF NOT EXISTS bookmarks (url TEXT NOT NULL,url_key TEXT NOT NULL UNIQUE,title TEXT NOT NULL,created_at INTEGER NOT NULL)")
    }
    private fun createAdaptiveTable(db: SQLiteDatabase) {
        db.execSQL("CREATE TABLE IF NOT EXISTS adaptive_downloads (id TEXT PRIMARY KEY,title TEXT NOT NULL,media_url TEXT NOT NULL,created_at INTEGER NOT NULL,status TEXT NOT NULL,percent REAL NOT NULL DEFAULT 0,bytes INTEGER NOT NULL DEFAULT 0)")
    }
    fun addDownload(managerId:Long,title:String,sourceUrl:String,mediaUrl:String):Long {
        val v=ContentValues().apply { put("manager_id",managerId);put("title",title);put("source_url",urlVault.encrypt(sourceUrl));put("media_url",urlVault.encrypt(mediaUrl));put("created_at",System.currentTimeMillis());put("status","QUEUED") }
        return writableDatabase.insertWithOnConflict("downloads",null,v,SQLiteDatabase.CONFLICT_REPLACE)
    }
    fun downloads():List<DownloadRecord> {
        val out=mutableListOf<DownloadRecord>()
        readableDatabase.query("downloads",null,null,null,null,null,"created_at DESC").use { c ->
            while(c.moveToNext()) { val ix=c.getColumnIndexOrThrow("local_uri");out+=DownloadRecord(c.getLong(c.getColumnIndexOrThrow("id")),c.getLong(c.getColumnIndexOrThrow("manager_id")),c.getString(c.getColumnIndexOrThrow("title")),urlVault.decrypt(c.getString(c.getColumnIndexOrThrow("source_url"))),urlVault.decrypt(c.getString(c.getColumnIndexOrThrow("media_url"))),c.getLong(c.getColumnIndexOrThrow("created_at")),c.getString(c.getColumnIndexOrThrow("status")),if(c.isNull(ix)) null else c.getString(ix)) }
        };return out
    }
    fun updateDownload(id:Long,status:String,uri:String?=null) { val v=ContentValues().apply { put("status",status);if(uri!=null)put("local_uri",uri) };writableDatabase.update("downloads",v,"manager_id=?",arrayOf(id.toString())) }
    fun addAdaptiveDownload(id:String,title:String,url:String) {
        val v=ContentValues().apply { put("id",id);put("title",title);put("media_url",urlVault.encrypt(url));put("created_at",System.currentTimeMillis());put("status","QUEUED");put("percent",0f);put("bytes",0L) }
        writableDatabase.insertWithOnConflict("adaptive_downloads",null,v,SQLiteDatabase.CONFLICT_REPLACE)
    }
    fun updateAdaptiveDownload(id:String,status:String,percent:Float,bytes:Long) {
        val v=ContentValues().apply { put("status",status);put("percent",percent);put("bytes",bytes) }
        writableDatabase.update("adaptive_downloads",v,"id=?",arrayOf(id))
    }
    fun adaptiveDownloads():List<AdaptiveDownloadRecord> {
        val out=mutableListOf<AdaptiveDownloadRecord>()
        readableDatabase.query("adaptive_downloads",null,null,null,null,null,"created_at DESC").use { c ->
            while(c.moveToNext()) out+=AdaptiveDownloadRecord(c.getString(c.getColumnIndexOrThrow("id")),c.getString(c.getColumnIndexOrThrow("title")),urlVault.decrypt(c.getString(c.getColumnIndexOrThrow("media_url"))),c.getLong(c.getColumnIndexOrThrow("created_at")),c.getString(c.getColumnIndexOrThrow("status")),c.getFloat(c.getColumnIndexOrThrow("percent")),c.getLong(c.getColumnIndexOrThrow("bytes")))
        };return out
    }
    fun addBookmark(url:String,title:String) {
        val v=ContentValues().apply { put("url",urlVault.encrypt(url));put("url_key",urlKey(url));put("title",title);put("created_at",System.currentTimeMillis()) }
        writableDatabase.insertWithOnConflict("bookmarks",null,v,SQLiteDatabase.CONFLICT_REPLACE)
    }
    fun removeBookmark(url:String) { writableDatabase.delete("bookmarks","url_key=?",arrayOf(urlKey(url))) }
    fun bookmarks():List<BookmarkRecord> {
        val out=mutableListOf<BookmarkRecord>()
        readableDatabase.query("bookmarks",null,null,null,null,null,"created_at DESC").use { c ->
            while(c.moveToNext()) out+=BookmarkRecord(urlVault.decrypt(c.getString(c.getColumnIndexOrThrow("url"))),c.getString(c.getColumnIndexOrThrow("title")),c.getLong(c.getColumnIndexOrThrow("created_at")))
        }
        return out
    }
    fun addHistory(url:String,title:String) {
        val v=ContentValues().apply { put("url",urlVault.encrypt(url));put("url_key",urlKey(url));put("title",title);put("visited_at",System.currentTimeMillis()) }
        writableDatabase.insertWithOnConflict("history",null,v,SQLiteDatabase.CONFLICT_REPLACE)
    }
    fun history():List<Pair<String,String>> {
        val out=mutableListOf<Pair<String,String>>()
        readableDatabase.query("history",arrayOf("url","title"),null,null,null,null,"visited_at DESC","100").use { c -> while(c.moveToNext())out+=urlVault.decrypt(c.getString(0)) to c.getString(1) }
        return out
    }
}
