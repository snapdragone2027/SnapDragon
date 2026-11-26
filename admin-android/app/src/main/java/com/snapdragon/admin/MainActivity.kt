package com.snapdragon.admin

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.weight
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.TextButton
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.snapdragon.admin.network.AdminAuthApi
import com.snapdragon.admin.network.AdminAuditApi
import com.snapdragon.admin.network.AdminApiException
import com.snapdragon.admin.network.AdminSessionApi
import com.snapdragon.admin.security.RefreshTokenStore
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme {
                val context = LocalContext.current
                val tokenStore = remember { RefreshTokenStore(context) }
                var credentials by remember { mutableStateOf<AdminAuthApi.Credentials?>(null) }
                var restoring by remember { mutableStateOf(true) }

                LaunchedEffect(Unit) {
                    val savedToken = tokenStore.read()
                    if (!savedToken.isNullOrBlank()) {
                        try {
                            val active = AdminSessionApi().refresh(savedToken)
                            tokenStore.save(active.refreshToken)
                            credentials = AdminAuthApi.Credentials(
                                active.accessToken, active.refreshToken, active.sessionId,
                                active.accessExpiresAt, active.refreshExpiresAt,
                            )
                        } catch (_: Exception) {
                            tokenStore.clear()
                        }
                    }
                    restoring = false
                }

                when {
                    restoring -> Surface(Modifier.fillMaxSize()) {
                        Column(Modifier.fillMaxSize(), verticalArrangement = Arrangement.Center) {
                            CircularProgressIndicator()
                            Text("جارٍ التحقق من جلسة الإدارة")
                        }
                    }
                    credentials != null -> AdminSessionScreen(
                        sessionId = credentials!!.sessionId,
                        accessToken = credentials!!.accessToken,
                        onLogout = {
                            try {
                                AdminSessionApi().logout(credentials!!.accessToken)
                            } finally {
                                tokenStore.clear()
                                credentials = null
                            }
                        },
                    )
                    else -> AdminLoginScreen(
                        onAuthenticated = {
                            tokenStore.save(it.refreshToken)
                            credentials = it
                        },
                    )
                }
            }
        }
    }
}

@Composable
private fun AdminLoginScreen(onAuthenticated: (AdminAuthApi.Credentials) -> Unit) {
    var email by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()

    Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
        Column(
            modifier = Modifier.fillMaxSize().padding(24.dp).verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.Center,
        ) {
            Text("SnapDragon Admin", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
            Text(
                "سجّل الدخول إلى لوحة إدارة SnapDragon",
                modifier = Modifier.padding(top = 8.dp, bottom = 24.dp),
                style = MaterialTheme.typography.titleMedium,
            )
            OutlinedTextField(
                value = email, onValueChange = { email = it.trim() },
                modifier = Modifier.fillMaxWidth(),
                label = { Text("البريد الإلكتروني") }, singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email), enabled = !busy,
            )
            OutlinedTextField(
                value = password, onValueChange = { password = it },
                modifier = Modifier.fillMaxWidth().padding(top = 12.dp),
                label = { Text("كلمة المرور") }, singleLine = true,
                visualTransformation = PasswordVisualTransformation(), enabled = !busy,
            )
            Button(
                onClick = {
                    busy = true
                    message = null
                    scope.launch {
                        try {
                            onAuthenticated(AdminAuthApi().login(email, password))
                            password = ""
                        } catch (error: Exception) {
                            message = error.message ?: "راجع بيانات الدخول ثم حاول مرة أخرى."
                        } finally { busy = false }
                    }
                },
                modifier = Modifier.fillMaxWidth().padding(top = 18.dp),
                enabled = !busy && email.contains("@") && password.isNotEmpty(),
            ) { if (busy) CircularProgressIndicator() else Text("تسجيل الدخول") }

            message?.let {
                Text(it, modifier = Modifier.padding(top = 16.dp), color = MaterialTheme.colorScheme.error)
            }
            Text(
                "إنشاء حساب الأدمن الأول اكتمل. استخدم البريد وكلمة المرور المسجلين للدخول.",
                modifier = Modifier.padding(top = 22.dp),
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.secondary,
            )
        }
    }
}

@Composable
private fun AdminSessionScreen(
    sessionId: String,
    accessToken: String,
    onLogout: suspend () -> Unit,
) {
    val sections = listOf(
        "نظرة عامة", "الخدمات", "التطبيق والإصدارات", "الإشعارات",
        "الإعلانات", "المستخدمون والأجهزة", "سجل العمليات", "الأمان والأدمن"
    )
    var selectedSection by remember { mutableStateOf("نظرة عامة") }
    var busy by remember { mutableStateOf(false) }
    var auditBusy by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }
    var auditEvents by remember { mutableStateOf<List<AdminAuditApi.AuditEvent>>(emptyList()) }
    var auditHasMore by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()

    Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
        Column(
            modifier = Modifier.fillMaxSize().padding(horizontal = 18.dp, vertical = 16.dp),
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Column(Modifier.weight(1f)) {
                    Text("SnapDragon", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
                    Text("لوحة الإدارة المستقلة", style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.secondary)
                }
                TextButton(
                    enabled = !busy,
                    onClick = {
                        busy = true
                        scope.launch {
                            try { onLogout() }
                            catch (_: Exception) { message = "تم مسح الجلسة من الجهاز." }
                            finally { busy = false }
                        }
                    }
                ) { Text("خروج") }
            }

            Text(
                "جلسة الإدارة: ${sessionId.take(8)}…",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.secondary,
                modifier = Modifier.padding(top = 4.dp, bottom = 14.dp)
            )

            Row(
                modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                sections.forEach { section ->
                    androidx.compose.material3.FilterChip(
                        selected = selectedSection == section,
                        onClick = { selectedSection = section; message = null },
                        label = { Text(section) },
                    )
                }
            }

            Column(
                modifier = Modifier.weight(1f).fillMaxWidth()
                    .padding(top = 18.dp).verticalScroll(rememberScrollState()),
            ) {
                when (selectedSection) {
                    "نظرة عامة" -> {
                        Text("مركز التحكم", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
                        Text(
                            "إدارة خدمات SnapDragon من مكان واحد. الأقسام تظهر هنا، وتُفعّل كل وظيفة بعد تجهيز واجهتها الخلفية وتأمينها.",
                            modifier = Modifier.padding(top = 6.dp, bottom = 16.dp),
                            color = MaterialTheme.colorScheme.secondary,
                        )
                        DashboardStatusCard("الخدمات", "بانتظار واجهة إدارة موثقة")
                        DashboardStatusCard("التطبيق والإصدارات", "بانتظار واجهة الإصدارات")
                        DashboardStatusCard("الإشعارات والإعلانات", "بانتظار واجهات التنفيذ")
                        DashboardStatusCard("المستخدمون والأجهزة", "غير مفعّل — لا توجد واجهة إدارة معتمدة")
                        DashboardStatusCard("سجل العمليات", if (auditEvents.isEmpty()) "افتح قسم سجل العمليات لتحميله" else "${auditEvents.size} عملية محمّلة")
                        Text(
                            "حالة الربط: تسجيل الدخول والجلسات وسجل التدقيق موثقة في عقد الإدارة. بقية أدوات التحكم لن تظهر كأوامر تنفيذية قبل توفير API وصلاحيات واختبارات.",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.secondary,
                            modifier = Modifier.padding(top = 12.dp),
                        )
                    }
                    "سجل العمليات" -> {
                        Text("سجل العمليات الإدارية", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
                        Text("عرض للقراءة فقط، مع تسجيل هوية منفذ كل عملية على الخادم.", modifier = Modifier.padding(top = 6.dp), color = MaterialTheme.colorScheme.secondary)
                        Button(
                            modifier = Modifier.fillMaxWidth().padding(top = 14.dp, bottom = 12.dp),
                            enabled = !auditBusy && (auditEvents.isEmpty() || auditHasMore),
                            onClick = {
                                auditBusy = true
                                message = null
                                scope.launch {
                                    try {
                                        val page = AdminAuditApi().listEvents(accessToken, 50, auditEvents.size)
                                        auditEvents = auditEvents + page.events
                                        auditHasMore = page.events.size == page.limit
                                    } catch (error: Exception) {
                                        message = if (error is AdminApiException && error.httpStatus == 401)
                                            "انتهت الجلسة. سجّل الدخول مرة أخرى."
                                        else "تعذر تحميل سجل العمليات."
                                    } finally { auditBusy = false }
                                }
                            },
                        ) {
                            if (auditBusy) CircularProgressIndicator()
                            else Text(if (auditEvents.isEmpty()) "تحميل السجل" else "تحميل المزيد")
                        }
                        auditEvents.forEach { event ->
                            Card(
                                modifier = Modifier.fillMaxWidth().padding(vertical = 5.dp),
                                colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant),
                            ) {
                                Column(Modifier.padding(14.dp)) {
                                    Text(event.action, fontWeight = FontWeight.Bold)
                                    Text("${event.resourceType} • ${event.outcome}")
                                    Text(event.occurredAt, style = MaterialTheme.typography.bodySmall)
                                }
                            }
                        }
                        if (auditEvents.isNotEmpty() && !auditHasMore && !auditBusy) {
                            Text("وصلت إلى نهاية السجل.", modifier = Modifier.padding(top = 8.dp))
                        }
                    }
                    else -> {
                        Text(selectedSection, style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
                        Card(
                            modifier = Modifier.fillMaxWidth().padding(top = 14.dp),
                            colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant),
                        ) {
                            Column(Modifier.padding(16.dp)) {
                                Text("القسم مُجهّز ضمن هيكل اللوحة", fontWeight = FontWeight.Bold)
                                Text(
                                    "لم يتم توصيل أوامر هذا القسم بعد. سنضيف الوظائف المطابقة بعد التحقق من أوامر لوحة SnapTube وبناء API مستقل لها في SnapDragon. لن يتم عرض أزرار شكلية أو إرسال أوامر إلى خدمات المطور الآخر.",
                                    modifier = Modifier.padding(top = 8.dp),
                                    color = MaterialTheme.colorScheme.secondary,
                                )
                            }
                        }
                    }
                }
                message?.let {
                    Text(it, modifier = Modifier.padding(top = 14.dp), color = MaterialTheme.colorScheme.error)
                }
            }
        }
    }
}

@Composable
private fun DashboardStatusCard(title: String, status: String) {
    Card(
        modifier = Modifier.fillMaxWidth().padding(vertical = 5.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant),
    ) {
        Column(Modifier.fillMaxWidth().padding(14.dp)) {
            Text(title, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
            Text(status, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary,
                modifier = Modifier.padding(top = 4.dp))
        }
    }
}
