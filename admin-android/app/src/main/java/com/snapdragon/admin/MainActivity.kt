package com.snapdragon.admin

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Button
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
    var setupCode by remember { mutableStateOf("") }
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
                "حساب إدارة واحد يفتح لوحة المنصة وخدماتها",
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

            Text(
                "إنشاء حساب الأدمن الأول (يُستخدم مرة واحدة فقط)",
                modifier = Modifier.padding(top = 28.dp),
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.SemiBold,
            )
            OutlinedTextField(
                value = setupCode, onValueChange = { setupCode = it.trim() },
                modifier = Modifier.fillMaxWidth().padding(top = 10.dp),
                label = { Text("رمز التأسيس لمرة واحدة") }, singleLine = true, enabled = !busy,
            )
            Button(
                onClick = {
                    busy = true
                    message = null
                    scope.launch {
                        try {
                            onAuthenticated(AdminAuthApi().bootstrap(email, password, setupCode))
                            password = ""
                            setupCode = ""
                        } catch (error: Exception) {
                            message = error.message ?: "تعذر إنشاء حساب الأدمن الأول."
                        } finally { busy = false }
                    }
                },
                modifier = Modifier.fillMaxWidth().padding(top = 12.dp),
                enabled = !busy && email.contains("@") && password.length >= 12 && setupCode.length >= 32,
            ) { if (busy) CircularProgressIndicator() else Text("إنشاء حساب الأدمن") }

            message?.let {
                Text(it, modifier = Modifier.padding(top = 16.dp), color = MaterialTheme.colorScheme.error)
            }
            Text(
                "عنوان المنصة متصل تلقائيًا. لا تحتاج إلى إدخال IP أو إعداد سيرفر يدويًا.",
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
    var busy by remember { mutableStateOf(false) }
    var auditBusy by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }
    var auditEvents by remember { mutableStateOf<List<AdminAuditApi.AuditEvent>>(emptyList()) }
    var auditHasMore by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()

    Surface(Modifier.fillMaxSize()) {
        Column(
            modifier = Modifier.fillMaxSize().padding(24.dp).verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.Center,
        ) {
            Text("SnapDragon Admin", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
            Text("تم تسجيل الدخول إلى منصة SnapDragon", modifier = Modifier.padding(top = 12.dp))
            Text("الجلسة: $sessionId", modifier = Modifier.padding(top = 6.dp))
            Text("سجل العمليات الإدارية", modifier = Modifier.padding(top = 26.dp), style = MaterialTheme.typography.titleLarge)
            Button(
                modifier = Modifier.fillMaxWidth().padding(top = 12.dp),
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
            ) { if (auditBusy) CircularProgressIndicator() else Text(if (auditEvents.isEmpty()) "تحميل السجل" else "تحميل المزيد") }
            auditEvents.forEach { event ->
                Column(Modifier.fillMaxWidth().padding(top = 12.dp)) {
                    Text(event.action, fontWeight = FontWeight.Bold)
                    Text("${event.resourceType} • ${event.outcome}")
                    Text(event.occurredAt, style = MaterialTheme.typography.bodySmall)
                }
            }
            if (auditEvents.isNotEmpty() && !auditHasMore && !auditBusy) {
                Text("وصلت إلى نهاية السجل.", modifier = Modifier.padding(top = 10.dp))
            }
            Button(
                modifier = Modifier.fillMaxWidth().padding(top = 24.dp),
                enabled = !busy,
                onClick = {
                    busy = true
                    scope.launch {
                        try {
                            onLogout()
                        } catch (_: Exception) {
                            message = "تم حذف الجلسة من الجهاز."
                        } finally { busy = false }
                    }
                },
            ) { if (busy) CircularProgressIndicator() else Text("تسجيل الخروج") }
            message?.let { Text(it, modifier = Modifier.padding(top = 16.dp), color = MaterialTheme.colorScheme.error) }
        }
    }
}
