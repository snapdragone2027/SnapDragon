package com.snapdragon.customer.browser

import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import java.net.URI

class BrowserPolicy(
    private val onPage: (String, String) -> Unit,
    private val onMediaUrl: (String) -> Unit,
) : WebViewClient() {
    override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
        val uri = runCatching { URI(request.url.toString()) }.getOrNull() ?: return true
        return uri.scheme !in setOf("http", "https")
    }
    override fun onPageFinished(view: WebView, url: String) = onPage(url, view.title.orEmpty())
    override fun onLoadResource(view: WebView, url: String) {
        val clean = url.substringBefore('?').lowercase()
        if (listOf(".mp4", ".webm", ".m3u8", ".mpd", ".m4v").any(clean::endsWith)) onMediaUrl(url)
    }
}
