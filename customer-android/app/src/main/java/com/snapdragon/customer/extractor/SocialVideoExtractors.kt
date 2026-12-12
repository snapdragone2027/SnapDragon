package com.snapdragon.customer.extractor

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import org.jsoup.Jsoup
import java.net.URI

class InstagramPageExtractor(private val client:OkHttpClient=OkHttpClient.Builder().followRedirects(true).build()):SiteExtractor {
    override val id="instagram-public-page"
    override fun supports(page:URI):Boolean {
        val host=page.host?.lowercase()?:return false
        return host=="instagram.com" || host.endsWith(".instagram.com") || host=="instagr.am"
    }
    override suspend fun extract(pageUrl:String):List<MediaCandidate> = extractPublicPage(pageUrl)
    private suspend fun extractPublicPage(pageUrl:String):List<MediaCandidate> = withContext(Dispatchers.IO) {
        val request=Request.Builder().url(pageUrl)
            .header("User-Agent","Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36")
            .header("Accept-Language","en-US,en;q=0.9").build()
        client.newCall(request).execute().use { response ->
            require(response.isSuccessful) { "Instagram page request failed: HTTP ${response.code}" }
            val finalUrl=response.request.url.toString()
            val html=response.body?.string().orEmpty()
            val normalizedHtml=html.replace("\\/", "/").replace("\\u0026", "&")
            val doc=Jsoup.parse(html,finalUrl)
            val title=doc.selectFirst("meta[property=og:title]")?.attr("content")?.ifBlank { doc.title() }?:"Instagram video"
            val image=doc.selectFirst("meta[property=og:image]")?.attr("content")
            val found=linkedMapOf<String,MediaCandidate>()
            fun add(raw:String?,mime:String?=null) {
                if(raw.isNullOrBlank())return
                val url=raw.replace("\\/","/").replace("&amp;","&").replace("\\u0026","&")
                val uri=runCatching{URI(url)}.getOrNull()?:return
                if(uri.scheme !in setOf("https","http"))return
                val host=uri.host.orEmpty().lowercase()
                if(!host.contains("cdninstagram.com") && !host.contains("fbcdn.net") && !host.contains("instagram"))return
                val clean=url.substringBefore('?').lowercase()
                val hls=clean.endsWith(".m3u8")
                found.putIfAbsent(url,MediaCandidate(finalUrl,url,title,mime?:if(hls)"application/x-mpegURL" else "video/mp4",
                    id,mapOf("Referer" to finalUrl),isHls=hls,thumbnailUrl=image))
            }
            doc.select("meta[property=og:video],meta[property=og:video:url],meta[name=twitter:player:stream]").forEach { add(it.absUrl("content").ifBlank { it.attr("content") }) }
            val pattern=Regex("""https?:/{2}[^"'\s<>]+?\.(?:mp4|m3u8)(?:\?[^"'\s<>]*)?""",RegexOption.IGNORE_CASE)
            pattern.findAll(normalizedHtml).forEach { add(it.value) }
            found.values.toList()
        }
    }
}

class FacebookPageExtractor(private val client:OkHttpClient=OkHttpClient.Builder().followRedirects(true).build()):SiteExtractor {
    override val id="facebook-public-page"
    override fun supports(page:URI):Boolean {
        val host=page.host?.lowercase()?:return false
        return host=="facebook.com" || host.endsWith(".facebook.com") || host=="fb.watch"
    }
    override suspend fun extract(pageUrl:String):List<MediaCandidate> = withContext(Dispatchers.IO) {
        val request=Request.Builder().url(pageUrl)
            .header("User-Agent","Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36")
            .header("Accept-Language","en-US,en;q=0.9").build()
        client.newCall(request).execute().use { response ->
            require(response.isSuccessful) { "Facebook page request failed: HTTP ${response.code}" }
            val finalUrl=response.request.url.toString()
            val html=response.body?.string().orEmpty()
            val normalizedHtml=html.replace("\\/", "/").replace("\\u0026", "&")
            val doc=Jsoup.parse(html,finalUrl)
            val title=doc.selectFirst("meta[property=og:title]")?.attr("content")?.ifBlank { doc.title() }?:"Facebook video"
            val image=doc.selectFirst("meta[property=og:image]")?.attr("content")
            val found=linkedMapOf<String,MediaCandidate>()
            fun add(raw:String?) {
                if(raw.isNullOrBlank())return
                val url=raw.replace("\\/","/").replace("&amp;","&").replace("\\u0026","&")
                val uri=runCatching{URI(url)}.getOrNull()?:return
                if(uri.scheme !in setOf("https","http"))return
                val host=uri.host.orEmpty().lowercase()
                if(!host.contains("fbcdn.net") && !host.contains("fbsbx.com") && !host.contains("facebook.com"))return
                val clean=url.substringBefore('?').lowercase()
                val hls=clean.endsWith(".m3u8")
                found.putIfAbsent(url,MediaCandidate(finalUrl,url,title,if(hls)"application/x-mpegURL" else "video/mp4",
                    id,mapOf("Referer" to finalUrl),isHls=hls,thumbnailUrl=image))
            }
            doc.select("meta[property=og:video],meta[property=og:video:url],meta[name=twitter:player:stream]").forEach { add(it.absUrl("content").ifBlank { it.attr("content") }) }
            val pattern=Regex("""https?:/{2}[^"'\s<>]+?\.(?:mp4|m3u8)(?:\?[^"'\s<>]*)?""",RegexOption.IGNORE_CASE)
            pattern.findAll(normalizedHtml).forEach { add(it.value) }
            found.values.toList()
        }
    }
}
