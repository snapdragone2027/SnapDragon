package com.snapdragon.customer.search

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONObject
import java.net.URLEncoder
import java.nio.charset.StandardCharsets

class YouTubeSearch(private val client:OkHttpClient=OkHttpClient.Builder().followRedirects(true).build()) {
    suspend fun search(query:String):List<SearchHit> = withContext(Dispatchers.IO) {
        require(query.isNotBlank()) { "Enter a search query." }
        val encoded=URLEncoder.encode(query.trim(),StandardCharsets.UTF_8.name())
        val request=Request.Builder().url("https://www.youtube.com/results?search_query=$encoded")
            .header("User-Agent","Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36")
            .header("Accept-Language","en-US,en;q=0.9").build()
        client.newCall(request).execute().use { response ->
            require(response.isSuccessful) { "YouTube search failed: HTTP ${response.code}" }
            val html=response.body?.string().orEmpty()
            val root=findJson(html,"ytInitialData")?:return@use emptyList()
            val out=linkedMapOf<String,SearchHit>()
            walk(root,0) { obj ->
                val video=obj.optJSONObject("videoRenderer")?:return@walk
                val id=video.optString("videoId").takeIf(String::isNotBlank)?:return@walk
                val title=readText(video.optJSONObject("title")).ifBlank { "YouTube video" }
                val channel=readText(video.optJSONObject("ownerText"))
                val duration=readText(video.optJSONObject("lengthText"))
                val views=readText(video.optJSONObject("viewCountText"))
                val thumb=video.optJSONObject("thumbnail")?.optJSONArray("thumbnails")
                val image=thumb?.optJSONObject((thumb.length()-1).coerceAtLeast(0))?.optString("url").orEmpty()
                val snippet=listOf(channel,duration,views).filter(String::isNotBlank).joinToString(" · ")
                out[id]=SearchHit(title,"https://www.youtube.com/watch?v=$id",snippet,image.takeIf(String::isNotBlank))
            }
            out.values.toList()
        }
    }
    private fun readText(value:JSONObject?):String {
        if(value==null)return ""
        value.optString("simpleText").takeIf(String::isNotBlank)?.let{return it}
        val runs=value.optJSONArray("runs")?:return ""
        return (0 until runs.length()).mapNotNull { runs.optJSONObject(it)?.optString("text") }.joinToString("")
    }
    private fun findJson(html:String,marker:String):JSONObject? {
        val markerIndex=html.indexOf(marker);if(markerIndex<0)return null
        val start=html.indexOf('{',markerIndex);if(start<0)return null
        var depth=0;var quoted=false;var escaped=false
        for(i in start until html.length) {
            val ch=html[i]
            if(quoted) { if(escaped)escaped=false else if(ch=='\\')escaped=true else if(ch=='"')quoted=false }
            else when(ch) {
                '"'->quoted=true
                '{'->depth++
                '}'->{depth--;if(depth==0)return runCatching{JSONObject(html.substring(start,i+1))}.getOrNull()}
            }
        }
        return null
    }
    private fun walk(value:Any?,depth:Int,visit:(JSONObject)->Unit) {
        if(depth>22)return
        when(value) {
            is JSONObject->{visit(value);val keys=value.keys();while(keys.hasNext())walk(value.opt(keys.next()),depth+1,visit)}
            is org.json.JSONArray->for(i in 0 until value.length())walk(value.opt(i),depth+1,visit)
        }
    }
}
