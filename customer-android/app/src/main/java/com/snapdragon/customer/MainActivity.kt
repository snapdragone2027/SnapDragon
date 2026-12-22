package com.snapdragon.customer

import android.os.Bundle
import android.os.Build
import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.ContextCompat
import android.content.Intent
import android.net.Uri
import android.webkit.WebChromeClient
import android.webkit.CookieManager
import android.webkit.WebView
import androidx.activity.ComponentActivity
import androidx.media3.common.util.UnstableApi
import androidx.activity.compose.setContent
import androidx.compose.foundation.clickable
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
import coil.compose.AsyncImage
import com.snapdragon.customer.browser.BrowserPolicy
import com.snapdragon.customer.data.SnapDatabase
import com.snapdragon.customer.download.DownloadEngine
import com.snapdragon.customer.download.DownloadStatusRepository
import com.snapdragon.customer.extractor.ExtractorCoordinator
import com.snapdragon.customer.extractor.MediaCandidate
import com.snapdragon.customer.player.VideoPlayer
import com.snapdragon.customer.search.SearchHit
import com.snapdragon.customer.search.WebSearch
import com.snapdragon.customer.search.YouTubeSearch
import com.snapdragon.customer.remote.AdPlacement
import com.snapdragon.customer.remote.AppRemoteConfig
import com.snapdragon.customer.remote.RemoteAdSlot
import com.snapdragon.customer.remote.RemoteInterstitialGate
import com.snapdragon.customer.remote.RemoteRelease
import com.snapdragon.customer.remote.RemoteNotification
import com.snapdragon.customer.remote.SnapDragonApi
import com.snapdragon.customer.remote.SnapDragonVideoApi
import kotlinx.coroutines.launch
import kotlinx.coroutines.delay

private val Ink = Color(0xFF101114)
private val Panel = Color(0xFF1B1D22)
private val DragonRed = Color(0xFFE53935)

@UnstableApi
class MainActivity : ComponentActivity() {
    private val notificationPermission = registerForActivityResult(ActivityResultContracts.RequestPermission()) { }
    private val storagePermission = registerForActivityResult(ActivityResultContracts.RequestPermission()) { }
    private var sharedUrl by mutableStateOf("")

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            notificationPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
        if (Build.VERSION.SDK_INT in 23..28 &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.WRITE_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED) {
            storagePermission.launch(Manifest.permission.WRITE_EXTERNAL_STORAGE)
        }
        sharedUrl = extractSharedUrl(intent)
        setContent { SnapDragonApp(sharedUrl) }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        sharedUrl = extractSharedUrl(intent)
    }

    private fun extractSharedUrl(intent: Intent?): String {
        val text = when (intent?.action) {
            Intent.ACTION_SEND -> intent.getStringExtra(Intent.EXTRA_TEXT)
            Intent.ACTION_VIEW -> intent.dataString
            else -> null
        }.orEmpty()
        return Regex("https?://[^\\s]+", RegexOption.IGNORE_CASE)
            .find(text)?.value?.trimEnd(')', ']', '}', ',', '.') ?: ""
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@UnstableApi
@Composable
private fun SnapDragonApp(initialSharedUrl: String = "") {
    var tab by remember { mutableStateOf("Home") }
    var address by remember { mutableStateOf("") }
    var page by remember { mutableStateOf("https://www.google.com") }
    var query by remember { mutableStateOf("") }
    var searchMode by remember { mutableStateOf("YouTube") }
    var libraryMode by remember { mutableStateOf("History") }
    var libraryRefresh by remember { mutableIntStateOf(0) }
    var pageTitle by remember { mutableStateOf("New page") }
    var candidates by remember { mutableStateOf<List<MediaCandidate>>(emptyList()) }
    var hits by remember { mutableStateOf<List<SearchHit>>(emptyList()) }
    var playing by remember { mutableStateOf<String?>(null) }
    var pendingCandidate by remember { mutableStateOf<MediaCandidate?>(null) }
    var status by remember { mutableStateOf("Paste a public video page URL to inspect exposed media.") }
    var busy by remember { mutableStateOf(false) }
    var refreshDownloads by remember { mutableIntStateOf(0) }
    var remoteConfig by remember { mutableStateOf(AppRemoteConfig(adsEnabled = false)) }
    var remoteRelease by remember { mutableStateOf<RemoteRelease?>(null) }
    var remoteNotifications by remember { mutableStateOf<List<RemoteNotification>>(emptyList()) }
    var updateStatus by remember { mutableStateOf("Not checked") }
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val extractor = remember { ExtractorCoordinator() }
    val search = remember { WebSearch() }
    val youtubeSearch = remember { YouTubeSearch() }
    val downloads = remember { DownloadEngine(context) }
    val downloadStatus = remember { DownloadStatusRepository(context) }
    val database = remember { SnapDatabase(context) }
    LaunchedEffect(Unit) {
        remoteConfig = runCatching { SnapDragonApi.config() }.getOrDefault(AppRemoteConfig(adsEnabled = false))
        remoteNotifications = runCatching { SnapDragonApi.notifications() }.getOrDefault(emptyList())
        if (remoteConfig.forceUpdate) remoteRelease = runCatching { SnapDragonApi.release() }.getOrNull()
    }
    LaunchedEffect(initialSharedUrl) {
        val shared = initialSharedUrl.trim()
        if (shared.startsWith("https://") || shared.startsWith("http://")) {
            address = shared
            tab = "Home"
            busy = true
            status = "Extracting shared link…"
            runCatching { extractor.extract(shared) }
                .onSuccess {
                    candidates = it
                    status = if (it.isEmpty()) "No media formats returned for this link." else "${it.size} media option(s) found."
                }
                .onFailure { status = it.message ?: "Extraction failed." }
            busy = false
        }
    }
    LaunchedEffect(tab) {
        if (tab == "Downloads") while (true) {
            refreshDownloads++
            delay(1500)
        }
    }

    MaterialTheme(colorScheme = darkColorScheme(primary = DragonRed, background = Ink, surface = Panel)) {
        if (remoteConfig.forceUpdate && remoteRelease != null) {
            AlertDialog(
                onDismissRequest = {},
                title = { Text("Update required") },
                text = { Text("A new SnapDragon version is required to continue.") },
                confirmButton = {
                    TextButton(onClick = {
                        remoteRelease?.apkUrl?.let { url ->
                            runCatching { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url))) }
                        }
                    }) { Text("Update now") }
                }
            )
        }
        Scaffold(containerColor = Ink, topBar = {
            TopAppBar(
                title = { Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Default.ArrowDownward, null, tint = DragonRed)
                    Spacer(Modifier.width(8.dp)); Text("SnapDragon", fontWeight = FontWeight.Bold)
                } },
                navigationIcon = { if (playing != null) IconButton(onClick = { playing = null }) {
                    Icon(Icons.Default.ArrowBack, "Back", tint = Color.White)
                } },
                actions = {
                    IconButton(onClick = { playing = null; tab = "Browser" }) {
                        Icon(Icons.Default.Language, "Open browser", tint = Color.White)
                    }
                    IconButton(onClick = { playing = null; tab = "Settings" }) {
                        Icon(Icons.Default.Settings, "Settings", tint = Color.White)
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(containerColor = Ink, titleContentColor = Color.White)
            )
        }, bottomBar = {
            NavigationBar(containerColor = Panel) {
                listOf("Home" to Icons.Default.Home, "Search" to Icons.Default.Search,
                    "Downloads" to Icons.Default.Download, "Library" to Icons.Default.VideoLibrary)
                    .forEach { (name, icon) ->
                        NavigationBarItem(selected = tab == name, onClick = { playing = null; tab = name },
                            icon = { Icon(icon, contentDescription = name) }, label = { Text(name) })
                    }
            }
        }) { padding ->
            if (playing != null) {
                Column(Modifier.fillMaxSize().padding(padding)) {
                    RemoteAdSlot(AdPlacement.NATIVE_YOUTUBE_DETAILS_TOP_BANNER, remoteConfig.adsEnabled)
                    Text("Now playing", color = Color.White, modifier = Modifier.padding(16.dp))
                    VideoPlayer(playing!!, Modifier.fillMaxWidth().weight(1f))
                    RemoteAdSlot(AdPlacement.NATIVE_YOUTUBE_DETAILS_BANNER, remoteConfig.adsEnabled)
                    RemoteAdSlot(AdPlacement.BANNER_VIDEO_INFO, remoteConfig.adsEnabled)
                    RemoteAdSlot(AdPlacement.AUDIO_PREVIEW, remoteConfig.adsEnabled)
                }
            } else Column(Modifier.fillMaxSize().padding(padding).padding(16.dp)) {
                when (tab) {
                    "Home" -> {
                        LazyColumn(
                            modifier = Modifier.fillMaxSize(),
                            verticalArrangement = Arrangement.spacedBy(14.dp)
                        ) {
                            item {
                                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                    Text("Discover", style = MaterialTheme.typography.headlineMedium,
                                        color = Color.White, fontWeight = FontWeight.Bold)
                                    Text("Videos, music and downloads in one place.",
                                        color = Color.LightGray, style = MaterialTheme.typography.bodyMedium)
                                }
                            }
                            item {
                                Card(
                                    colors = CardDefaults.cardColors(containerColor = Panel),
                                    modifier = Modifier.fillMaxWidth()
                                ) {
                                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                                        Row(verticalAlignment = Alignment.CenterVertically) {
                                            Column(Modifier.weight(1f)) {
                                                Text("Download media", color = Color.White,
                                                    style = MaterialTheme.typography.titleLarge,
                                                    fontWeight = FontWeight.Bold)
                                                Text("Paste a video link to find available formats.",
                                                    color = Color.LightGray, style = MaterialTheme.typography.bodySmall)
                                            }
                                            Icon(Icons.Default.Downloading, null, tint = DragonRed,
                                                modifier = Modifier.size(34.dp))
                                        }
                                        OutlinedTextField(
                                            value = address,
                                            onValueChange = { address = it },
                                            modifier = Modifier.fillMaxWidth(),
                                            label = { Text("Paste video link") },
                                            placeholder = { Text("https://…") },
                                            singleLine = true,
                                            leadingIcon = { Icon(Icons.Default.Link, null) }
                                        )
                                        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                            Button(
                                                onClick = {
                                                    val target = address.trim()
                                                    scope.launch {
                                                        busy = true
                                                        status = "Inspecting page…"
                                                        candidates = emptyList()
                                                        runCatching { extractor.extract(target) }
                                                            .onSuccess {
                                                                candidates = it
                                                                status = if (it.isEmpty()) "No media formats found for this link."
                                                                    else "${it.size} media option(s) found."
                                                            }
                                                            .onFailure { status = it.message ?: "Extraction failed." }
                                                        busy = false
                                                    }
                                                },
                                                enabled = !busy && (address.startsWith("https://") || address.startsWith("http://")),
                                                modifier = Modifier.weight(1f)
                                            ) {
                                                if (busy) CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
                                                else Icon(Icons.Default.Download, null)
                                                Spacer(Modifier.width(7.dp))
                                                Text("Find media")
                                            }
                                            OutlinedButton(
                                                onClick = { page = "https://www.google.com"; tab = "Browser" }
                                            ) {
                                                Icon(Icons.Default.Language, null)
                                                Spacer(Modifier.width(6.dp))
                                                Text("Browser")
                                            }
                                        }
                                        Text(status, color = Color.LightGray, style = MaterialTheme.typography.bodySmall)
                                    }
                                }
                            }
                            item {
                                Text("Quick access", color = Color.White,
                                    style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                                Row(horizontalArrangement = Arrangement.spacedBy(9.dp)) {
                                    listOf(
                                        Triple("Search", Icons.Default.Search, "Search"),
                                        Triple("Downloads", Icons.Default.Download, "Downloads"),
                                        Triple("Library", Icons.Default.VideoLibrary, "Library")
                                    ).forEach { (label, icon, destination) ->
                                        Card(
                                            onClick = { tab = destination },
                                            colors = CardDefaults.cardColors(containerColor = Panel),
                                            modifier = Modifier.weight(1f)
                                        ) {
                                            Column(
                                                Modifier.fillMaxWidth().padding(vertical = 14.dp),
                                                horizontalAlignment = Alignment.CenterHorizontally,
                                                verticalArrangement = Arrangement.spacedBy(6.dp)
                                            ) {
                                                Icon(icon, null, tint = DragonRed)
                                                Text(label, color = Color.White, style = MaterialTheme.typography.labelMedium)
                                            }
                                        }
                                    }
                                }
                            }
                            item {
                                Text("Supported platforms", color = Color.White,
                                    style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                                Row(horizontalArrangement = Arrangement.spacedBy(7.dp)) {
                                    listOf("YouTube", "TikTok", "Instagram", "Facebook", "Vimeo").forEach { platform ->
                                        Surface(color = Panel, shape = MaterialTheme.shapes.large) {
                                            Text(platform, color = Color.LightGray,
                                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 7.dp),
                                                style = MaterialTheme.typography.labelSmall)
                                        }
                                    }
                                }
                            }
                            if (remoteConfig.maintenanceMode) {
                                item {
                                    Text(remoteConfig.maintenanceMessage.ifBlank { "Service maintenance is active." },
                                        color = Color(0xFFFFC46B))
                                }
                            }
                            item { RemoteAdSlot(AdPlacement.NATIVE_MYFILE_ALL_PLAY_LIST, remoteConfig.adsEnabled) }
                            if (candidates.isNotEmpty()) {
                                item {
                                    Text("Available formats", color = Color.White,
                                        style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                                }
                                items(candidates) { item ->
                                    CandidateCard(item, onPlay = { playing = item.mediaUrl },
                                        onDownload = { pendingCandidate = item })
                                }
                            }
                        }
                    }
                    "Search" -> {
                        Text("Search the web", color = Color.White, style = MaterialTheme.typography.headlineSmall)
                        SingleChoiceSegmentedButtonRow {
                            listOf("YouTube", "Web").forEachIndexed { index, mode ->
                                SegmentedButton(selected = searchMode == mode, onClick = { searchMode = mode },
                                    shape = SegmentedButtonDefaults.itemShape(index, 2)) { Text(mode) }
                            }
                        }
                        OutlinedTextField(value = query, onValueChange = { query = it }, modifier = Modifier.fillMaxWidth(),
                            label = { Text("Search videos, channels or the web") }, singleLine = true)
                        Button(onClick = {
                            scope.launch {
                                busy = true; status = "Searching…"; hits = emptyList()
                                runCatching { if (searchMode == "YouTube") youtubeSearch.search(query) else search.search(query) }
                                    .onSuccess { hits = it; status = "${it.size} results" }
                                    .onFailure { status = it.message ?: "Search failed." }
                                busy = false
                            }
                        }, enabled = query.isNotBlank() && !busy, modifier = Modifier.fillMaxWidth()) { Text("Search") }
                        Text(status, color = Color.LightGray)
                        RemoteAdSlot(AdPlacement.SEARCH_VIDEO_RESULT, remoteConfig.adsEnabled)
                        RemoteAdSlot(AdPlacement.NATIVE_YOUTUBE_FEEDSTREAM, remoteConfig.adsEnabled)
                        LazyColumn {
                            items(hits) { hit ->
                                Column(Modifier.fillMaxWidth().clickable { page = hit.url; address = hit.url; tab = "Browser" }.padding(vertical = 12.dp)) {
                                    hit.thumbnailUrl?.let { AsyncImage(model = it, contentDescription = hit.title,
                                        modifier = Modifier.fillMaxWidth().height(170.dp)) }
                                    Text(hit.title, color = Color.White, fontWeight = FontWeight.SemiBold)
                                    Text(hit.url, color = DragonRed, style = MaterialTheme.typography.bodySmall)
                                    Text(hit.snippet, color = Color.LightGray)
                                    Divider(color = Panel)
                                }
                            }
                        }
                    }
                    "Browser" -> {
                        OutlinedTextField(value = address, onValueChange = { address = it }, modifier = Modifier.fillMaxWidth(),
                            label = { Text("Address or URL") }, singleLine = true)
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Button(onClick = {
                                val raw = address.trim()
                                page = if (raw.startsWith("http://") || raw.startsWith("https://")) raw
                                    else "https://www.google.com/search?q=" + java.net.URLEncoder.encode(raw, "UTF-8")
                            }, modifier = Modifier.weight(1f)) { Text("Go") }
                            OutlinedButton(onClick = { database.addBookmark(page, pageTitle); libraryRefresh++ }) {
                                Icon(Icons.Default.BookmarkAdd, contentDescription = "Save bookmark")
                            }
                        }
                        RemoteAdSlot(AdPlacement.NATIVE_BROWSER_BANNER, remoteConfig.adsEnabled)
                        Spacer(Modifier.height(8.dp))
                        AndroidView(factory = { ctx ->
                            WebView(ctx).apply {
                                settings.javaScriptEnabled = true
                                settings.domStorageEnabled = true
                                settings.allowFileAccess = false
                                settings.allowContentAccess = false
                                settings.mixedContentMode = android.webkit.WebSettings.MIXED_CONTENT_NEVER_ALLOW
                                if (Build.VERSION.SDK_INT >= 26) settings.safeBrowsingEnabled = true
                                CookieManager.getInstance().setAcceptThirdPartyCookies(this, false)
                                webChromeClient = WebChromeClient()
                                webViewClient = BrowserPolicy(
                                    onPage = { url, title -> pageTitle = title; database.addHistory(url, title) },
                                    onMediaUrl = { media ->
                                        val clean = media.substringBefore('?').lowercase()
                                        val isHls = clean.endsWith(".m3u8")
                                        val isDash = clean.endsWith(".mpd")
                                        val type = when {
                                            isHls -> "application/vnd.apple.mpegurl"
                                            isDash -> "application/dash+xml"
                                            clean.endsWith(".webm") -> "video/webm"
                                            else -> "video/mp4"
                                        }
                                        val item = MediaCandidate(page, media, "Browser media", type,
                                            "webview-resource", mapOf("Referer" to page), isHls, isDash)
                                        candidates = (candidates + item).distinctBy { it.mediaUrl }
                                    }
                                )
                                loadUrl(page)
                            }
                        }, update = { if (it.url != page) it.loadUrl(page) }, modifier = Modifier.weight(1f).fillMaxWidth())
                        LazyColumn(modifier = Modifier.heightIn(max = 220.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            items(candidates) { item -> CandidateCard(item, onPlay = { playing = item.mediaUrl }, onDownload = {
                                pendingCandidate = item
                            }) }
                        }
                    }
                    "Downloads" -> {
                        Text("Download manager", color = Color.White, style = MaterialTheme.typography.headlineSmall)
                        Text("Live transfer state from Android, with local history.", color = Color.LightGray)
                        RemoteAdSlot(AdPlacement.MY_FILE_TASK, remoteConfig.adsEnabled)
                        RemoteAdSlot(AdPlacement.BATCH_DOWNLOAD_REWARD, remoteConfig.adsEnabled)
                        RemoteAdSlot(AdPlacement.DOWNLOAD_OUTSIDE_REWARD, remoteConfig.adsEnabled)
                        val records = remember(refreshDownloads, tab) { downloadStatus.all() }
                        val adaptiveRecords = remember(refreshDownloads, tab) { database.adaptiveDownloads() }
                        LazyColumn {
                            items(adaptiveRecords) { record ->
                                Column(Modifier.fillMaxWidth().padding(vertical = 12.dp)) {
                                    Text(record.title, color = Color.White, fontWeight = FontWeight.SemiBold)
                                    Text("${record.status} · ${record.percent.toInt()}% · ${record.bytes / 1_048_576} MB",
                                        color = if (record.status == "COMPLETED") Color(0xFF81C784) else Color.LightGray)
                                    Text(record.mediaUrl, color = Color.Gray, style = MaterialTheme.typography.bodySmall, maxLines = 1)
                                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                                        if (record.status == "COMPLETED") {
                                            TextButton(onClick = { playing = record.mediaUrl }) { Text("Play offline") }
                                        } else if (record.status != "FAILED" && record.status != "REMOVED") {
                                            TextButton(onClick = {
                                                runCatching {
                                                    if (record.status == "PAUSED") {
                                                        com.snapdragon.customer.download.AdaptiveDownloadEngine.resume(context, record.id)
                                                    } else {
                                                        com.snapdragon.customer.download.AdaptiveDownloadEngine.pause(context, record.id)
                                                    }
                                                }.onSuccess { refreshDownloads++ }
                                                    .onFailure { status = it.message ?: "Could not update download." }
                                            }) { Text(if (record.status == "PAUSED") "Resume" else "Pause") }
                                        }
                                        if (record.status != "REMOVED") TextButton(onClick = {
                                            runCatching { com.snapdragon.customer.download.AdaptiveDownloadEngine.remove(context, record.id) }
                                                .onSuccess { refreshDownloads++ }
                                                .onFailure { status = it.message ?: "Could not remove download." }
                                        }) { Text("Remove") }
                                    }
                                    Divider(color = Panel)
                                }
                            }
                            items(records) { record ->
                                Column(Modifier.fillMaxWidth().padding(vertical = 12.dp)) {
                                    Text(record.title, color = Color.White, fontWeight = FontWeight.SemiBold)
                                    Text(record.status, color = if (record.status == "COMPLETED") Color(0xFF81C784) else Color.LightGray)
                                    Text(record.sourceUrl, color = Color.Gray, style = MaterialTheme.typography.bodySmall, maxLines = 1)
                                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                                        if (record.status == "COMPLETED" && record.localUri != null) {
                                            TextButton(onClick = {
                                                runCatching {
                                                    context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(record.localUri))
                                                        .setDataAndType(Uri.parse(record.localUri), "*/*")
                                                        .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))
                                                }
                                            }) { Text("Open file") }
                                        }
                                        if (record.status != "REMOVED") TextButton(onClick = {
                                            runCatching { downloadStatus.remove(record.downloadManagerId) }
                                                .onSuccess { refreshDownloads++ }
                                                .onFailure { status = it.message ?: "Could not remove download." }
                                        }) { Text("Cancel / remove") }
                                    }
                                    Divider(color = Panel)
                                }
                            }
                        }
                    }
                    "Library" -> {
                        Text("Your library", color = Color.White, style = MaterialTheme.typography.headlineSmall)
                        SingleChoiceSegmentedButtonRow {
                            listOf("History", "Saved").forEachIndexed { index, mode ->
                                SegmentedButton(selected = libraryMode == mode, onClick = { libraryMode = mode },
                                    shape = SegmentedButtonDefaults.itemShape(index, 2)) { Text(mode) }
                            }
                        }
                        val historyRows = remember(libraryRefresh, libraryMode) { database.history() }
                        val bookmarkRows = remember(libraryRefresh, libraryMode) { database.bookmarks() }
                        LazyColumn {
                            if (libraryMode == "History") {
                                items(historyRows) { (url, title) ->
                                    Column(Modifier.fillMaxWidth().clickable { page = url; address = url; tab = "Browser" }.padding(vertical = 12.dp)) {
                                        Text(title.ifBlank { url }, color = Color.White)
                                        Text(url, color = Color.LightGray, style = MaterialTheme.typography.bodySmall)
                                        Divider(color = Panel)
                                    }
                                }
                            } else {
                                items(bookmarkRows) { bookmark ->
                                    Row(Modifier.fillMaxWidth().padding(vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                                        Column(Modifier.weight(1f).clickable { page = bookmark.url; address = bookmark.url; tab = "Browser" }) {
                                            Text(bookmark.title.ifBlank { bookmark.url }, color = Color.White)
                                            Text(bookmark.url, color = Color.LightGray, style = MaterialTheme.typography.bodySmall)
                                        }
                                        IconButton(onClick = { database.removeBookmark(bookmark.url); libraryRefresh++ }) {
                                            Icon(Icons.Default.DeleteOutline, contentDescription = "Remove bookmark", tint = Color.LightGray)
                                        }
                                    }
                                    Divider(color = Panel)
                                }
                            }
                        }
                    }
                    else -> {
                        Text("Settings", color = Color.White, style = MaterialTheme.typography.headlineSmall)
                        Text("This build uses first-party SnapDragon configuration, update and notification services. Customer sign-in is not connected yet.", color = Color.LightGray)
                        Spacer(Modifier.height(12.dp))
                        Text("App version: ${com.snapdragon.customer.BuildConfig.VERSION_NAME}", color = Color.LightGray)
                        Button(onClick = {
                            scope.launch {
                                updateStatus = "Checking…"
                                runCatching { SnapDragonApi.release() }
                                    .onSuccess { remoteRelease = it; updateStatus = "Available: ${it.version}" }
                                    .onFailure { updateStatus = it.message ?: "Update service unavailable" }
                            }
                        }) { Text("Check for updates") }
                        Text(updateStatus, color = Color.LightGray)
                        remoteRelease?.let { release ->
                            Text(release.notes, color = Color.LightGray)
                            Button(onClick = {
                                runCatching { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(release.apkUrl))) }
                            }) { Text("Download ${release.version}") }
                        }
                        Button(onClick = {
                            scope.launch {
                                remoteNotifications = runCatching { SnapDragonApi.notifications() }.getOrDefault(emptyList())
                            }
                        }) { Text("Refresh notifications") }
                        remoteNotifications.forEach { notification ->
                            Card(colors = CardDefaults.cardColors(containerColor = Panel), modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp)) {
                                Column(Modifier.padding(12.dp)) {
                                    Text(notification.title, color = Color.White, fontWeight = FontWeight.SemiBold)
                                    Text(notification.body, color = Color.LightGray)
                                }
                            }
                        }
                    }
                }
            }
        }
        pendingCandidate?.let { candidate ->
            RemoteInterstitialGate(
                placement = AdPlacement.START_DOWNLOAD_INTERSTITIAL,
                enabled = remoteConfig.adsEnabled,
                onContinue = {
                    pendingCandidate = null
                    scope.launch {
                        status = "Preparing download…"
                        try {
                            val queuedCandidate = if (candidate.source.startsWith("snapdragon-first-party-ytdlp:")) {
                                val formatId = candidate.source.substringAfterLast(':')
                                val signedUrl = SnapDragonVideoApi.downloadUrlString(
                                    candidate.pageUrl,
                                    formatId,
                                    candidate.audioOnly
                                )
                                candidate.copy(
                                    mediaUrl = signedUrl,
                                    mimeType = if (candidate.audioOnly) "audio/mpeg" else "video/mp4",
                                    isHls = false,
                                    isDash = false
                                )
                            } else {
                                candidate
                            }
                            if (queuedCandidate.isAdaptive) {
                                com.snapdragon.customer.download.AdaptiveDownloadEngine.enqueue(context, queuedCandidate)
                            } else {
                                downloads.enqueue(queuedCandidate)
                            }
                            status = "Download queued."
                            refreshDownloads++
                        } catch (error: Exception) {
                            status = error.message ?: "Queue failed."
                        }
                    }
                },
                onCancel = { pendingCandidate = null }
            )
        }
    }
}

@Composable
private fun CandidateCard(item: MediaCandidate, onPlay: () -> Unit, onDownload: () -> Unit) {
    Card(colors = CardDefaults.cardColors(containerColor = Panel)) {
        Column(Modifier.padding(14.dp)) {
            Text(item.title, color = Color.White, fontWeight = FontWeight.SemiBold)
            Text(when { item.isHls -> "HLS adaptive stream"; item.isDash -> "DASH adaptive stream"; item.audioOnly -> "Audio · ${item.qualityLabel ?: "best available"}"; else -> item.qualityLabel ?: item.height?.let { "${it}p direct media" } ?: "Direct media" }, color = Color.LightGray)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = onPlay) { Icon(Icons.Default.PlayArrow, null); Text("Play") }
                Button(onClick = onDownload) {
                    Icon(Icons.Default.Download, null); Text(if (item.isAdaptive) "Download stream" else "Download")
                }
            }
        }
    }
}
