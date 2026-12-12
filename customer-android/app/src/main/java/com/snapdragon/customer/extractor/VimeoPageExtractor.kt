package com.snapdragon.customer.extractor

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONObject
import java.net.URI

class VimeoPageExtractor(private val client:OkHttpClient=OkHttpClient.Builder().followRedirects(true).build()):SiteExtractor {
    override val id="vimeo-public-player-config"
    override fun supports(page:URI):Boolean {
        val host=page.host?.lowercase()?:return false
        return host=="vimeo.com" || host.endsWith(".vimeo.com")
    }
    override suspend fun extract(pageUrl:String):List<MediaCandidate> = withContext(Dispatchers.IO) {
        val pageRequest=Request.Builder().url(pageUrl).header("User-Agent","SnapDragon/1.0 Android").build()
        client.newCall(pageRequest).execute().use { pageResponse ->
            require(pageResponse.isSuccessful) { "Vimeo page request failed: HTTP ${pageResponse.code}" }
            val finalUrl=pageResponse.request.url.toString()
            val path=runCatching { URI(finalUrl).path.orEmpty() }.getOrDefault("")
            val id=Regex("(?:video/)?(\\d{5,})").find(path)?.groupValues?.get(1)
                ?:return@use emptyList()
            val configRequest=Request.Builder().url("https://player.vimeo.com/video/$id/config")
                .header("Referer",finalUrl).header("User-Agent","SnapDragon/1.0 Android").build()
            client.newCall(configRequest).execute().use { configResponse ->
                require(configResponse.isSuccessful) { "Vimeo player config unavailable: HTTP ${configResponse.code}" }
                val root=JSONObject(configResponse.body?.string().orEmpty())
                val video=root.optJSONObject("video")?:JSONObject()
                val title=video.optString("title").ifBlank { "Vimeo video" }
                val thumbs=video.optJSONObject("thumbs")
                val thumbnail=thumbs?.optString("base")
                val request=root.optJSONObject("request")?:JSONObject()
                val files=request.optJSONObject("files")?:JSONObject()
                val out=linkedMapOf<String,MediaCandidate>()
                val progressive=files.optJSONArray("progressive")
                if(progressive!=null) for(i in 0 until progressive.length()) {
                    val item=progressive.optJSONObject(i)?:continue
                    val url=item.optString("url")
                    if(!url.startsWith("https://"))continue
                    val height=item.optInt("height").takeIf{it>0}
                    out[url]=MediaCandidate(finalUrl,url,title,"video/mp4",id,mapOf("Referer" to finalUrl),
                        thumbnailUrl=thumbnail,qualityLabel=item.optString("quality").takeIf(String::isNotBlank)?:height?.let{"${it}p"},
                        width=item.optInt("width").takeIf{it>0},height=height,bitrate=item.optLong("bitrate").takeIf{it>0})
                }
                val hls=files.optJSONObject("hls")?.optJSONObject("cdns")
                val hlsUrl=hls?.keys()?.asSequence()?.mapNotNull { hls.optJSONObject(it)?.optString("url") }
                    ?.firstOrNull { it.startsWith("https://") }
                if(hlsUrl!=null)out[hlsUrl]=MediaCandidate(finalUrl,hlsUrl,title,"application/x-mpegURL",id,
                    mapOf("Referer" to finalUrl),isHls=true,thumbnailUrl=thumbnail)
                val dash=files.optJSONObject("dash")?.optJSONObject("cdns")
                val dashUrl=dash?.keys()?.asSequence()?.mapNotNull { dash.optJSONObject(it)?.optString("url") }
                    ?.firstOrNull { it.startsWith("https://") }
                if(dashUrl!=null)out[dashUrl]=MediaCandidate(finalUrl,dashUrl,title,"application/dash+xml",id,
                    mapOf("Referer" to finalUrl),isDash=true,thumbnailUrl=thumbnail)
                out.values.toList()
            }
        }
    }
}
