package com.snapdragon.customer.extractor

import android.net.Uri
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONObject
import org.jsoup.Jsoup
import java.net.URI
import java.net.URLDecoder
import java.nio.charset.StandardCharsets

class YouTubePageExtractor(
    private val client:OkHttpClient=OkHttpClient.Builder().followRedirects(true).build()
):SiteExtractor {
    override val id="youtube-public-player-response"
    override fun supports(page:URI):Boolean {
        val host=page.host?.lowercase()?:return false
        return host=="youtu.be" || host=="youtube.com" || host.endsWith(".youtube.com") || host=="youtube-nocookie.com"
    }

    override suspend fun extract(pageUrl:String):List<MediaCandidate> = withContext(Dispatchers.IO) {
        val request=Request.Builder().url(pageUrl)
            .header("User-Agent","Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36")
            .header("Accept-Language","en-US,en;q=0.9").build()
        client.newCall(request).execute().use { response ->
            require(response.isSuccessful) { "YouTube page request failed: HTTP ${response.code}" }
            val finalUrl=response.request.url.toString()
            val html=response.body?.string().orEmpty()
            val doc=Jsoup.parse(html,finalUrl)
            val root=findPlayerResponse(html)?:return@use emptyList()
            val details=root.optJSONObject("videoDetails")?:JSONObject()
            val title=details.optString("title").ifBlank {
                doc.selectFirst("meta[property=og:title]")?.attr("content")?.ifBlank { doc.title() } ?: "YouTube video"
            }
            val author=details.optString("author")
            val thumbs=details.optJSONObject("thumbnail")?.optJSONArray("thumbnails")
            val thumbnail=thumbs?.optJSONObject((thumbs.length()-1).coerceAtLeast(0))?.optString("url")
            val streaming=root.optJSONObject("streamingData")?:return@use emptyList()
            val out=linkedMapOf<String,MediaCandidate>()
            fun add(url:String?,mime:String?,quality:String?,width:Int?,height:Int?,bitrate:Long?,hls:Boolean=false,dash:Boolean=false,audioOnly:Boolean=false) {
                if(url.isNullOrBlank() || (!url.startsWith("https://") && !url.startsWith("http://"))) return
                out.putIfAbsent(url,MediaCandidate(finalUrl,url,title,mime,id,
                    mapOf("Referer" to "https://www.youtube.com/","User-Agent" to request.header("User-Agent").orEmpty()),
                    hls,dash,thumbnail,quality,width,height,bitrate,audioOnly))
            }
            listOf("formats","adaptiveFormats").forEach { key ->
                val formats=streaming.optJSONArray(key)?:return@forEach
                for(i in 0 until formats.length()) {
                    val format=formats.optJSONObject(i)?:continue
                    val url=directFormatUrl(format)
                    val mime=format.optString("mimeType").substringBefore(';').takeIf(String::isNotBlank)
                    add(url,mime,format.optString("qualityLabel").takeIf(String::isNotBlank),
                        format.optInt("width").takeIf{it>0},format.optInt("height").takeIf{it>0},
                        format.optLong("bitrate").takeIf{it>0},audioOnly=mime?.startsWith("audio/")==true)
                }
            }
            add(streaming.optString("hlsManifestUrl").takeIf(String::isNotBlank),
                "application/x-mpegURL","HLS",null,null,null,hls=true)
            add(streaming.optString("dashManifestUrl").takeIf(String::isNotBlank),
                "application/dash+xml","DASH",null,null,null,dash=true)
            out.values.toList()
        }
    }

    private fun directFormatUrl(format:JSONObject):String? {
        format.optString("url").takeIf(String::isNotBlank)?.let{return it}
        val cipher=format.optString("signatureCipher").ifBlank { format.optString("cipher") }
        if(cipher.isBlank()) return null
        val values=cipher.split("&").mapNotNull { part ->
            val index=part.indexOf('=')
            if(index<0)null else URLDecoder.decode(part.substring(0,index),StandardCharsets.UTF_8.name()) to
                URLDecoder.decode(part.substring(index+1),StandardCharsets.UTF_8.name())
        }.toMap()
        val url=values["url"]?:return null
        // An encrypted 's' signature requires the player JavaScript decipher function and is not guessed.
        if(!values["s"].isNullOrBlank()) return null
        val signature=values["sig"]?:values["signature"]
        if(signature.isNullOrBlank()) return url
        val parameter=values["sp"]?.takeIf(String::isNotBlank)?:"signature"
        return Uri.parse(url).buildUpon().appendQueryParameter(parameter,signature).build().toString()
    }

    private fun findPlayerResponse(html:String):JSONObject? {
        val marker=html.indexOf("ytInitialPlayerResponse")
        if(marker<0)return null
        val start=html.indexOf('{',marker)
        if(start<0)return null
        var depth=0
        var quoted=false
        var escaped=false
        for(i in start until html.length) {
            val ch=html[i]
            if(quoted) {
                if(escaped) escaped=false
                else if(ch=='\\') escaped=true
                else if(ch=='"') quoted=false
            } else {
                when(ch) {
                    '"' -> quoted=true
                    '{' -> depth++
                    '}' -> {
                        depth--
                        if(depth==0)return runCatching { JSONObject(html.substring(start,i+1)) }.getOrNull()
                    }
                }
            }
        }
        return null
    }
}
