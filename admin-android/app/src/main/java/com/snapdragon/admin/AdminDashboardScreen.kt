package com.snapdragon.admin

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.unit.dp
import com.snapdragon.admin.network.AdminApiException
import com.snapdragon.admin.network.AdminAuditApi
import com.snapdragon.admin.network.AdminControlApi
import kotlinx.coroutines.launch

private val Navy = Color(0xFF101B36)
private val NavySoft = Color(0xFF1B2A4A)
private val Accent = Color(0xFF4D7CFE)
private val Mint = Color(0xFF28C7A5)
private val Canvas = Color(0xFFF4F6FB)
private val Ink = Color(0xFF17233D)
private val Muted = Color(0xFF7D879B)

@Composable
fun AdminDashboardScreen(
    sessionId: String,
    deviceId: String,
    accessToken: String,
    recoveryCodes: List<String>,
    onLogout: suspend () -> Unit
) {
    var tab by remember { mutableStateOf("home") }
    var services by remember { mutableStateOf<List<AdminControlApi.Service>>(emptyList()) }
    var deployments by remember { mutableStateOf<List<AdminControlApi.Deployment>>(emptyList()) }
    var events by remember { mutableStateOf<List<AdminAuditApi.AuditEvent>>(emptyList()) }
    var cursor by remember { mutableStateOf<AdminAuditApi.AuditCursor?>(null) }
    var loading by remember { mutableStateOf(false) }
    var auditLoading by remember { mutableStateOf(false) }
    var securityStatus by remember { mutableStateOf<AdminControlApi.SecurityStatus?>(null) }
    var securityLoading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var notice by remember { mutableStateOf<String?>(null) }
    var signingOut by remember { mutableStateOf(false) }
    val api = remember { AdminControlApi() }
    val auditApi = remember { AdminAuditApi() }
    val scope = rememberCoroutineScope()

    fun refreshCore() {
        if (loading) return
        loading = true
        error = null
        scope.launch {
            try {
                services = api.listServices(accessToken)
                deployments = api.listDeployments(accessToken)
                notice = "تم تحديث بيانات المنصة"
            } catch (e: Exception) {
                error = if (e is AdminApiException && e.httpStatus == 401) "انتهت جلسة الإدارة. سجّل الدخول مرة أخرى." else "تعذر الاتصال بسيرفر SnapDragon. حاول مرة أخرى."
            } finally { loading = false }
        }
    }

    fun loadSecurity() {
        if (securityLoading) return
        securityLoading = true
        error = null
        scope.launch {
            try { securityStatus = api.getSecurityStatus(accessToken, deviceId) }
            catch (e: Exception) { error = if (e is AdminApiException && e.httpStatus == 401) "انتهت جلسة الإدارة. سجّل الدخول مرة أخرى." else "تعذر تحميل حالة أمان الجهاز." }
            finally { securityLoading = false }
        }
    }

    fun loadAudit() {
        if (auditLoading || (events.isNotEmpty() && cursor == null)) return
        auditLoading = true
        error = null
        scope.launch {
            try {
                val page = auditApi.listEvents(accessToken, 40, cursor)
                events = events + page.events
                cursor = page.nextCursor
            } catch (e: Exception) {
                error = if (e is AdminApiException && e.httpStatus == 401) "انتهت جلسة الإدارة. سجّل الدخول مرة أخرى." else "تعذر تحميل سجل العمليات."
            } finally { auditLoading = false }
        }
    }

    LaunchedEffect(Unit) { refreshCore(); loadSecurity() }

    CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Rtl) {
        MaterialTheme(
            colorScheme = lightColorScheme(
                primary = Accent, onPrimary = Color.White, secondary = Mint,
                background = Canvas, surface = Color.White, onSurface = Ink,
                onBackground = Ink, error = Color(0xFFD94B63)
            )
        ) {
            Scaffold(
                containerColor = Canvas,
                bottomBar = {
                    NavigationBar(containerColor = Color.White, tonalElevation = 8.dp) {
                        NavigationBarItem(selected = tab == "home", onClick = { tab = "home" }, icon = { Icon(Icons.Filled.Dashboard, null) }, label = { Text("الرئيسية") })
                        NavigationBarItem(selected = tab == "services", onClick = { tab = "services"; if (services.isEmpty()) refreshCore() }, icon = { Icon(Icons.Filled.Dns, null) }, label = { Text("الخدمات") })
                        NavigationBarItem(selected = tab == "deployments", onClick = { tab = "deployments"; if (deployments.isEmpty()) refreshCore() }, icon = { Icon(Icons.Filled.RocketLaunch, null) }, label = { Text("النشر") })
                        NavigationBarItem(selected = tab == "audit", onClick = { tab = "audit"; if (events.isEmpty()) loadAudit() }, icon = { Icon(Icons.Filled.History, null) }, label = { Text("السجل") })
                        NavigationBarItem(selected = tab == "security", onClick = { tab = "security"; if (securityStatus == null) loadSecurity() }, icon = { Icon(Icons.Filled.Security, null) }, label = { Text("الأمان") })
                    }
                }
            ) { padding ->
                Column(Modifier.fillMaxSize().padding(padding)) {
                    HeaderBar(onRefresh = { refreshCore(); if (tab == "audit") loadAudit(); if (tab == "security") loadSecurity() }, onLogout = {
                        signingOut = true
                        scope.launch { try { onLogout() } finally { signingOut = false } }
                    }, signingOut = signingOut)
                    Column(
                        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 18.dp),
                        verticalArrangement = Arrangement.spacedBy(14.dp)
                    ) {
                        Spacer(Modifier.height(2.dp))
                        when (tab) {
                            "home" -> HomeContent(
                                services = services, deployments = deployments, events = events,
                                loading = loading, sessionId = sessionId, recoveryCodes = recoveryCodes,
                                onServices = { tab = "services" }, onDeployments = { tab = "deployments" },
                                onAudit = { tab = "audit"; if (events.isEmpty()) loadAudit() },
                                onRefresh = { refreshCore() }
                            )
                            "services" -> ServicesContent(services, loading, onRefresh = { refreshCore() })
                            "deployments" -> DeploymentsContent(deployments, loading, onRefresh = { refreshCore() })
                            "audit" -> AuditContent(events, auditLoading, cursor != null, onLoad = { loadAudit() })
                            "security" -> SecurityContent(securityStatus, securityLoading, sessionId, deviceId, onRefresh = { loadSecurity() })
                        }
                        error?.let { MessageCard(it, true) }
                        notice?.let { MessageCard(it, false) }
                        Spacer(Modifier.height(12.dp))
                    }
                }
            }
        }
    }
}

@Composable
private fun HeaderBar(onRefresh: () -> Unit, onLogout: () -> Unit, signingOut: Boolean) {
    Row(
        Modifier.fillMaxWidth().background(Navy).padding(start = 18.dp, end = 14.dp, top = 16.dp, bottom = 17.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Box(Modifier.size(44.dp).clip(RoundedCornerShape(14.dp)).background(Color.White.copy(alpha = .12f)), contentAlignment = Alignment.Center) {
            Icon(Icons.Filled.Bolt, null, tint = Color(0xFF79A0FF), modifier = Modifier.size(27.dp))
        }
        Column(Modifier.weight(1f).padding(horizontal = 11.dp)) {
            Text("SNAPDRAGON", color = Color.White, fontWeight = FontWeight.ExtraBold, style = MaterialTheme.typography.titleMedium)
            Text("مركز التحكم والإدارة", color = Color(0xFFB8C5DD), style = MaterialTheme.typography.labelMedium)
        }
        IconButton(onClick = onRefresh) { Icon(Icons.Filled.Refresh, "تحديث", tint = Color.White) }
        IconButton(onClick = onLogout, enabled = !signingOut) { if (signingOut) CircularProgressIndicator(Modifier.size(19.dp), color = Color.White, strokeWidth = 2.dp) else Icon(Icons.Filled.Logout, "خروج", tint = Color(0xFFFFB7C0)) }
    }
}

@Composable
private fun HomeContent(
    services: List<AdminControlApi.Service>, deployments: List<AdminControlApi.Deployment>,
    events: List<AdminAuditApi.AuditEvent>, loading: Boolean, sessionId: String,
    recoveryCodes: List<String>, onServices: () -> Unit, onDeployments: () -> Unit,
    onAudit: () -> Unit, onRefresh: () -> Unit
) {
    Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
        Column {
            Text("أهلاً بك في لوحة الإدارة", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.ExtraBold, color = Ink)
            Text("كل أدوات منصة SnapDragon في مكان واحد", color = Muted, style = MaterialTheme.typography.bodyMedium)
        }
        Box(Modifier.fillMaxWidth().clip(RoundedCornerShape(24.dp)).background(Navy).padding(20.dp)) {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text("حالة مركز التحكم", color = Color(0xFFB8C5DD), style = MaterialTheme.typography.labelLarge)
                        Text(if (loading) "جارٍ المزامنة..." else "جاهز للمتابعة", color = Color.White, style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
                    }
                    Box(Modifier.size(48.dp).clip(CircleShape).background(Mint.copy(alpha = .18f)), contentAlignment = Alignment.Center) {
                        Icon(Icons.Filled.Shield, null, tint = Mint, modifier = Modifier.size(27.dp))
                    }
                }
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.size(8.dp).clip(CircleShape).background(Mint))
                    Text(" اتصال آمن • جلسة إدارية محمية", color = Color(0xFFD4E2F8), style = MaterialTheme.typography.bodySmall)
                }
                Text("معرّف الجلسة: ${sessionId.take(12)}…", color = Color(0xFF9EACC7), style = MaterialTheme.typography.labelSmall)
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            StatCard("الخدمات", services.size.toString(), Icons.Filled.Dns, Accent, Modifier.weight(1f), onServices)
            StatCard("عمليات النشر", deployments.size.toString(), Icons.Filled.RocketLaunch, Mint, Modifier.weight(1f), onDeployments)
            StatCard("سجل النشاط", events.size.toString(), Icons.Filled.History, Color(0xFFE4A64B), Modifier.weight(1f), onAudit)
        }
        SectionHeading("الوصول السريع", "انتقل إلى أدوات الإدارة")
        ActionTile(Icons.Filled.Dns, "الخدمات المتصلة", "عرض الخدمات وحالتها وروابطها", Accent, onServices)
        ActionTile(Icons.Filled.RocketLaunch, "عمليات النشر", "متابعة آخر عمليات النشر وحالتها", Mint, onDeployments)
        ActionTile(Icons.Filled.ManageSearch, "سجل النشاط الإداري", "مراجعة الأحداث المسجلة على المنصة", Color(0xFFE4A64B), onAudit)
        if (recoveryCodes.isNotEmpty()) {
            Card(colors = CardDefaults.cardColors(containerColor = Color(0xFFFFF7E8)), shape = RoundedCornerShape(18.dp)) {
                Column(Modifier.padding(16.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Filled.Key, null, tint = Color(0xFFB7791F))
                        Text("رموز الاسترداد", Modifier.padding(start = 8.dp), fontWeight = FontWeight.Bold, color = Color(0xFF805719))
                    }
                    Text("احفظ الرموز التالية في مكان آمن خارج الهاتف؛ لن تظهر مرة أخرى.", color = Color(0xFF805719), style = MaterialTheme.typography.bodySmall)
                    recoveryCodes.forEach { Text(it, color = Ink, fontWeight = FontWeight.SemiBold) }
                }
            }
        }
        OutlinedButton(onClick = onRefresh, modifier = Modifier.fillMaxWidth(), shape = RoundedCornerShape(14.dp)) {
            Icon(Icons.Filled.Sync, null, modifier = Modifier.size(18.dp)); Spacer(Modifier.width(8.dp)); Text("مزامنة بيانات المنصة")
        }
    }
}

@Composable
private fun StatCard(label: String, value: String, icon: androidx.compose.ui.graphics.vector.ImageVector, tint: Color, modifier: Modifier, onClick: () -> Unit) {
    Card(onClick = onClick, modifier = modifier, shape = RoundedCornerShape(18.dp), colors = CardDefaults.cardColors(containerColor = Color.White), elevation = CardDefaults.cardElevation(1.dp)) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Icon(icon, null, tint = tint, modifier = Modifier.size(22.dp))
            Text(value, color = Ink, style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.ExtraBold)
            Text(label, color = Muted, style = MaterialTheme.typography.labelSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
    }
}

@Composable
private fun SectionHeading(title: String, subtitle: String) {
    Column {
        Text(title, color = Ink, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
        Text(subtitle, color = Muted, style = MaterialTheme.typography.bodySmall)
    }
}

@Composable
private fun ActionTile(icon: androidx.compose.ui.graphics.vector.ImageVector, title: String, subtitle: String, tint: Color, onClick: () -> Unit) {
    Card(onClick = onClick, modifier = Modifier.fillMaxWidth(), shape = RoundedCornerShape(18.dp), colors = CardDefaults.cardColors(containerColor = Color.White), elevation = CardDefaults.cardElevation(1.dp)) {
        Row(Modifier.fillMaxWidth().padding(15.dp), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(46.dp).clip(RoundedCornerShape(14.dp)).background(tint.copy(alpha = .12f)), contentAlignment = Alignment.Center) {
                Icon(icon, null, tint = tint, modifier = Modifier.size(24.dp))
            }
            Column(Modifier.weight(1f).padding(horizontal = 12.dp)) {
                Text(title, color = Ink, fontWeight = FontWeight.Bold)
                Text(subtitle, color = Muted, style = MaterialTheme.typography.bodySmall)
            }
            Icon(Icons.Filled.ChevronLeft, null, tint = Muted)
        }
    }
}

@Composable
private fun ServicesContent(items: List<AdminControlApi.Service>, loading: Boolean, onRefresh: () -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        SectionHeading("الخدمات", "الخدمات المسجلة في منصة SnapDragon")
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("${items.size} خدمة", Modifier.weight(1f), color = Muted, style = MaterialTheme.typography.bodySmall)
            TextButton(onClick = onRefresh) { Icon(Icons.Filled.Refresh, null, modifier = Modifier.size(16.dp)); Text("تحديث") }
        }
        if (loading && items.isEmpty()) LoadingCard()
        if (!loading && items.isEmpty()) EmptyCard("لا توجد خدمات لعرضها", "اسحب للتحديث أو تحقق من اتصال السيرفر.", Icons.Filled.Dns)
        items.forEach { service ->
            Card(shape = RoundedCornerShape(18.dp), colors = CardDefaults.cardColors(containerColor = Color.White)) {
                Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(7.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Box(Modifier.size(38.dp).clip(RoundedCornerShape(12.dp)).background(Accent.copy(alpha = .1f)), contentAlignment = Alignment.Center) { Icon(Icons.Filled.Cloud, null, tint = Accent) }
                        Column(Modifier.weight(1f).padding(horizontal = 10.dp)) {
                            Text(service.name, color = Ink, fontWeight = FontWeight.Bold)
                            Text(service.kind, color = Muted, style = MaterialTheme.typography.labelSmall)
                        }
                        StatusPill(service.status)
                    }
                    service.repository?.let { InfoLine("المستودع", it, Icons.Filled.Code) }
                    service.publicUrl?.let { InfoLine("الرابط", it, Icons.Filled.Link) }
                    Text("المعرّف: ${service.id}", color = Muted, style = MaterialTheme.typography.labelSmall)
                }
            }
        }
    }
}

@Composable
private fun DeploymentsContent(items: List<AdminControlApi.Deployment>, loading: Boolean, onRefresh: () -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        SectionHeading("عمليات النشر", "متابعة سجل نشر خدمات المنصة")
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("${items.size} عملية معروضة", Modifier.weight(1f), color = Muted, style = MaterialTheme.typography.bodySmall)
            TextButton(onClick = onRefresh) { Icon(Icons.Filled.Refresh, null, modifier = Modifier.size(16.dp)); Text("تحديث") }
        }
        if (loading && items.isEmpty()) LoadingCard()
        if (!loading && items.isEmpty()) EmptyCard("لا توجد عمليات نشر", "ستظهر هنا العمليات التي يسجلها السيرفر.", Icons.Filled.RocketLaunch)
        items.forEach { deployment ->
            Card(shape = RoundedCornerShape(18.dp), colors = CardDefaults.cardColors(containerColor = Color.White)) {
                Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Filled.RocketLaunch, null, tint = Accent)
                        Text(deployment.serviceName, Modifier.weight(1f).padding(horizontal = 10.dp), color = Ink, fontWeight = FontWeight.Bold)
                        StatusPill(deployment.status)
                    }
                    InfoLine("وقت البدء", deployment.startedAt ?: deployment.createdAt, Icons.Filled.Schedule)
                    deployment.revision?.let { InfoLine("الإصدار", it, Icons.Filled.Commit) }
                    Text("رقم العملية: ${deployment.id}", color = Muted, style = MaterialTheme.typography.labelSmall)
                }
            }
        }
    }
}

@Composable
private fun AuditContent(items: List<AdminAuditApi.AuditEvent>, loading: Boolean, hasMore: Boolean, onLoad: () -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        SectionHeading("سجل النشاط", "سجل مراجعة العمليات الإدارية")
        if (loading && items.isEmpty()) LoadingCard()
        if (!loading && items.isEmpty()) EmptyCard("السجل فارغ", "لا توجد أحداث مسجلة للعرض حاليًا.", Icons.Filled.History)
        items.forEach { event ->
            Card(shape = RoundedCornerShape(16.dp), colors = CardDefaults.cardColors(containerColor = Color.White)) {
                Row(Modifier.fillMaxWidth().padding(15.dp), verticalAlignment = Alignment.Top) {
                    Box(Modifier.size(38.dp).clip(RoundedCornerShape(12.dp)).background(Accent.copy(alpha = .1f)), contentAlignment = Alignment.Center) { Icon(Icons.Filled.FactCheck, null, tint = Accent) }
                    Column(Modifier.weight(1f).padding(start = 11.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text(event.action, color = Ink, fontWeight = FontWeight.Bold)
                        Text("${event.resourceType} • ${event.outcome}", color = Muted, style = MaterialTheme.typography.bodySmall)
                        Text(event.occurredAt, color = Muted, style = MaterialTheme.typography.labelSmall)
                    }
                }
            }
        }
        if (hasMore) Button(onClick = onLoad, enabled = !loading, modifier = Modifier.fillMaxWidth(), shape = RoundedCornerShape(14.dp)) {
            if (loading) CircularProgressIndicator(Modifier.size(18.dp), color = Color.White, strokeWidth = 2.dp) else Text("تحميل المزيد")
        } else if (items.isNotEmpty()) Text("تم عرض جميع الأحداث المتاحة", Modifier.align(Alignment.CenterHorizontally), color = Muted, style = MaterialTheme.typography.labelSmall)
    }
}

@Composable
private fun SecurityContent(
    status: AdminControlApi.SecurityStatus?,
    loading: Boolean,
    sessionId: String,
    deviceId: String,
    onRefresh: () -> Unit
) {
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        SectionHeading("الأمان والجهاز", "حالة المصادقة وحماية جلسة الإدارة")
        if (loading && status == null) LoadingCard()
        if (status != null) {
            Card(shape = RoundedCornerShape(20.dp), colors = CardDefaults.cardColors(containerColor = Color.White)) {
                Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Filled.VerifiedUser, null, tint = if (status.mfaEnabled) Mint else Color(0xFFD94B63), modifier = Modifier.size(25.dp))
                        Column(Modifier.weight(1f).padding(horizontal = 10.dp)) {
                            Text("المصادقة الثنائية", color = Ink, fontWeight = FontWeight.Bold)
                            Text(if (status.mfaEnabled) "مفعّلة على الحساب" else "غير مفعّلة", color = Muted, style = MaterialTheme.typography.bodySmall)
                        }
                        StatusPill(if (status.mfaEnabled) "مفعّلة" else "غير مفعّلة")
                    }
                    Divider(color = Canvas)
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Filled.PhonelinkLock, null, tint = Accent, modifier = Modifier.size(25.dp))
                        Column(Modifier.weight(1f).padding(horizontal = 10.dp)) {
                            Text("توثيق هذا الجهاز", color = Ink, fontWeight = FontWeight.Bold)
                            Text(if (status.deviceRegistered) "الجهاز مسجّل ومصرّح به" else "الجهاز غير مسجّل", color = Muted, style = MaterialTheme.typography.bodySmall)
                        }
                        StatusPill(if (status.deviceRegistered) "مسجّل" else "غير مسجّل")
                    }
                }
            }
        } else if (!loading) {
            EmptyCard("تعذر قراءة حالة الأمان", "اضغط تحديث لإعادة المحاولة.", Icons.Filled.Security)
        }
        Card(shape = RoundedCornerShape(18.dp), colors = CardDefaults.cardColors(containerColor = Color.White)) {
            Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("معرّفات الجلسة والجهاز", color = Ink, fontWeight = FontWeight.Bold)
                InfoLine("الجلسة", sessionId.take(12) + "…", Icons.Filled.Lock)
                InfoLine("الجهاز", deviceId.take(12) + "…", Icons.Filled.PhoneAndroid)
                Text("لا تشارك رموز المصادقة أو رموز الاسترداد مع أي شخص.", color = Muted, style = MaterialTheme.typography.bodySmall)
            }
        }
        OutlinedButton(onClick = onRefresh, modifier = Modifier.fillMaxWidth(), shape = RoundedCornerShape(14.dp), enabled = !loading) {
            Icon(Icons.Filled.Refresh, null, modifier = Modifier.size(18.dp))
            Spacer(Modifier.width(8.dp))
            Text("تحديث حالة الأمان")
        }
    }
}

@Composable
private fun InfoLine(label: String, value: String, icon: androidx.compose.ui.graphics.vector.ImageVector) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Icon(icon, null, tint = Muted, modifier = Modifier.size(15.dp))
        Text("$label: ", color = Muted, style = MaterialTheme.typography.labelSmall, modifier = Modifier.padding(start = 6.dp))
        Text(value, color = Ink, style = MaterialTheme.typography.bodySmall, maxLines = 2, overflow = TextOverflow.Ellipsis)
    }
}

@Composable
private fun StatusPill(status: String) {
    val normalized = status.lowercase()
    val success = normalized.contains("active") || normalized.contains("success") || normalized.contains("ready") || normalized.contains("healthy") || normalized.contains("complete")
    val bg = if (success) Color(0xFFE6F8F2) else Color(0xFFFFF3E4)
    val fg = if (success) Color(0xFF16856C) else Color(0xFFAD7627)
    Surface(color = bg, shape = RoundedCornerShape(50)) {
        Text(status.ifBlank { "غير معروف" }, Modifier.padding(horizontal = 10.dp, vertical = 5.dp), color = fg, style = MaterialTheme.typography.labelSmall, fontWeight = FontWeight.Bold)
    }
}

@Composable
private fun EmptyCard(title: String, detail: String, icon: androidx.compose.ui.graphics.vector.ImageVector) {
    Card(shape = RoundedCornerShape(20.dp), colors = CardDefaults.cardColors(containerColor = Color.White)) {
        Column(Modifier.fillMaxWidth().padding(26.dp), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Icon(icon, null, tint = Accent, modifier = Modifier.size(34.dp))
            Text(title, color = Ink, fontWeight = FontWeight.Bold)
            Text(detail, color = Muted, style = MaterialTheme.typography.bodySmall)
        }
    }
}

@Composable
private fun LoadingCard() {
    Card(shape = RoundedCornerShape(18.dp), colors = CardDefaults.cardColors(containerColor = Color.White)) {
        Row(Modifier.fillMaxWidth().padding(22.dp), horizontalArrangement = Arrangement.Center, verticalAlignment = Alignment.CenterVertically) {
            CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp)
            Text("جارٍ تحميل البيانات...", Modifier.padding(start = 10.dp), color = Muted)
        }
    }
}

@Composable
private fun MessageCard(message: String, isError: Boolean) {
    val tint = if (isError) Color(0xFFD94B63) else Color(0xFF16856C)
    Card(shape = RoundedCornerShape(14.dp), colors = CardDefaults.cardColors(containerColor = tint.copy(alpha = .09f))) {
        Row(Modifier.fillMaxWidth().padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(if (isError) Icons.Filled.ErrorOutline else Icons.Filled.CheckCircle, null, tint = tint)
            Text(message, Modifier.padding(start = 9.dp), color = tint, style = MaterialTheme.typography.bodySmall)
        }
    }
}
