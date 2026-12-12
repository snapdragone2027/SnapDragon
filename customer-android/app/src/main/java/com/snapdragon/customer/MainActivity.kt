package com.snapdragon.customer

import android.os.Bundle
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import com.snapdragon.customer.download.DownloadEngine
import com.snapdragon.customer.extractor.HtmlMediaExtractor
import com.snapdragon.customer.extractor.MediaCandidate
import kotlinx.coroutines.launch

private val Ink = Color(0xFF101114)
private val Panel = Color(0xFF1B1D22)
private val DragonRed = Color(0xFFE53935)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { SnapDragonApp() }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun SnapDragonApp() {
    var tab by remember { mutableStateOf("Home") }
    var address by remember { mutableStateOf("https://") }
    var page by remember { mutableStateOf("https://www.google.com") }
    var candidates by remember { mutableStateOf<List<MediaCandidate>>(emptyList()) }
    var status by remember { mutableStateOf("Paste a public video page URL to inspect available media.") }
    var busy by remember { mutableStateOf(false) }
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val extractor = remember { HtmlMediaExtractor() }
    val downloads = remember { DownloadEngine(context) }

    MaterialTheme(colorScheme = darkColorScheme(primary = DragonRed, background = Ink, surface = Panel)) {
        Scaffold(
            containerColor = Ink,
            topBar = {
                TopAppBar(
                    title = { Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Default.ArrowDownward, null, tint = DragonRed)
                        Spacer(Modifier.width(8.dp))
                        Text("SnapDragon", fontWeight = FontWeight.Bold)
                    } },
                    colors = TopAppBarDefaults.topAppBarColors(containerColor = Ink, titleContentColor = Color.White)
                )
            },
            bottomBar = {
                NavigationBar(containerColor = Panel) {
                    listOf("Home" to Icons.Default.Home, "Browser" to Icons.Default.Language,
                        "Downloads" to Icons.Default.Download, "Library" to Icons.Default.VideoLibrary,
                        "Settings" to Icons.Default.Settings).forEach { (name, icon) ->
                        NavigationBarItem(selected = tab == name, onClick = { tab = name },
                            icon = { Icon(icon, contentDescription = name) }, label = { Text(name) })
                    }
                }
            }
        ) { padding ->
            Column(Modifier.fillMaxSize().padding(padding).padding(16.dp)) {
                when (tab) {
                    "Home" -> {
                        Text("Discover and save", style = MaterialTheme.typography.headlineSmall,
                            color = Color.White, fontWeight = FontWeight.Bold)
                        Spacer(Modifier.height(8.dp))
                        Text("An independent video browser and download workspace.", color = Color.LightGray)
                        Spacer(Modifier.height(20.dp))
                        OutlinedTextField(value = address, onValueChange = { address = it },
                            modifier = Modifier.fillMaxWidth(), label = { Text("Video page URL") }, singleLine = true)
                        Spacer(Modifier.height(10.dp))
                        Button(onClick = {
                            val target = address.trim()
                            scope.launch {
                                busy = true
                                status = "Inspecting page…"
                                candidates = emptyList()
                                runCatching { extractor.extract(target) }
                                    .onSuccess {
                                        candidates = it
                                        status = if (it.isEmpty()) "No directly exposed media was found."
                                            else it.size.toString() + " media option(s) found."
                                    }
                                    .onFailure { status = it.message ?: "Extraction failed." }
                                busy = false
                            }
                        }, enabled = !busy && address.startsWith("http"), modifier = Modifier.fillMaxWidth()) {
                            if (busy) CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
                            else Icon(Icons.Default.Search, null)
                            Spacer(Modifier.width(8.dp)); Text("Find media")
                        }
                        Spacer(Modifier.height(12.dp))
                        Text(status, color = Color.LightGray)
                        Spacer(Modifier.height(12.dp))
                        LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                            items(candidates) { item ->
                                Card(colors = CardDefaults.cardColors(containerColor = Panel)) {
                                    Column(Modifier.padding(14.dp)) {
                                        Text(item.title, color = Color.White, fontWeight = FontWeight.SemiBold)
                                        Text(if (item.isHls) "HLS stream" else "Direct media", color = Color.LightGray)
                                        Spacer(Modifier.height(8.dp))
                                        Button(onClick = {
                                            runCatching { downloads.enqueue(item) }
                                                .onSuccess { status = "Download queued (#" + it + ")." }
                                                .onFailure { status = it.message ?: "Queue failed." }
                                        }, enabled = !item.isHls) {
                                            Icon(Icons.Default.Download, null)
                                            Spacer(Modifier.width(6.dp))
                                            Text(if (item.isHls) "HLS pipeline pending" else "Download")
                                        }
                                    }
                                }
                            }
                        }
                    }
                    "Browser" -> {
                        OutlinedTextField(value = address, onValueChange = { address = it },
                            modifier = Modifier.fillMaxWidth(), label = { Text("Address") }, singleLine = true)
                        Button(onClick = { page = address }, modifier = Modifier.fillMaxWidth()) { Text("Go") }
                        Spacer(Modifier.height(8.dp))
                        AndroidView(factory = { ctx -> WebView(ctx).apply {
                            settings.javaScriptEnabled = false
                            settings.domStorageEnabled = false
                            webViewClient = WebViewClient()
                            loadUrl(page)
                        } }, update = { if (it.url != page) it.loadUrl(page) },
                            modifier = Modifier.weight(1f).fillMaxWidth())
                    }
                    "Downloads" -> EmptyPanel("Downloads", "Direct-file transfers are managed by Android Download Manager.")
                    "Library" -> EmptyPanel("Your library", "Saved videos and playlists will appear here.")
                    else -> EmptyPanel("Settings", "Independent app settings and privacy controls.")
                }
            }
        }
    }
}

@Composable
private fun EmptyPanel(title: String, description: String) {
    Column(Modifier.fillMaxSize(), verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally) {
        Icon(Icons.Default.VideoLibrary, null, tint = DragonRed, modifier = Modifier.size(42.dp))
        Spacer(Modifier.height(12.dp))
        Text(title, color = Color.White, style = MaterialTheme.typography.titleLarge)
        Text(description, color = Color.LightGray)
    }
}
