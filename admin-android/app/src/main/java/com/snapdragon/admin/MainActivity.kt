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
import com.snapdragon.admin.network.AdminEnrollmentApi
import com.snapdragon.admin.network.AdminSessionApi
import com.snapdragon.admin.security.DeviceKeyManager
import com.snapdragon.admin.security.RefreshTokenStore
import java.util.UUID
import kotlinx.coroutines.launch
import java.net.URLDecoder

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val preferences = getSharedPreferences("admin_device", MODE_PRIVATE)
        // Only accept a device ID issued by the backend during enrollment.
        // Never invent a local ID: the server will not recognize it as registered.
        val deviceId = preferences.getString("device_id", null)?.let { stored ->
            runCatching { UUID.fromString(stored) }.getOrNull()
        }

        setContent {
            MaterialTheme {
                val context = LocalContext.current
                val tokenStore = remember { RefreshTokenStore(context) }
                var credentials by remember { mutableStateOf<AdminAuthApi.Credentials?>(null) }
                var registeredDeviceId by remember { mutableStateOf(deviceId) }
                var restoring by remember { mutableStateOf(true) }

                LaunchedEffect(Unit) {
                    val savedToken = tokenStore.read()
                    if (savedToken != null) {
                        try {
                            DeviceKeyManager.createKeyIfAbsent()
                            val refreshed = AdminSessionApi().refresh(savedToken)
                            tokenStore.save(refreshed.refreshToken)
                            credentials = AdminAuthApi.Credentials(
                                refreshed.accessToken,
                                refreshed.refreshToken,
                                refreshed.sessionId,
                                refreshed.accessExpiresAt,
                                refreshed.refreshExpiresAt,
                            )
                        } catch (_: Exception) {
                            // A rejected/expired refresh token must not be retried forever.
                            tokenStore.clear()
                        }
                    }
                    restoring = false
                }

                when {
                    restoring -> Surface(Modifier.fillMaxSize()) {
                        Column(Modifier.fillMaxSize(), verticalArrangement = Arrangement.Center) {
                            CircularProgressIndicator()
                            Text("جارٍ استعادة الجلسة الآمنة")
                        }
                    }
                    credentials != null -> AdminSessionScreen(
                        sessionId = credentials!!.sessionId,
                        accessToken = credentials!!.accessToken,
                        onLogout = {
                            val current = credentials
                            if (current != null) {
                                try {
                                    AdminSessionApi().logout(current.accessToken)
                                } finally {
                                    tokenStore.clear()
                                    credentials = null
                                }
                            }
                        },
                    )
                    registeredDeviceId == null -> AdminEnrollmentRequiredScreen(
                        onActivated = { newDeviceId ->
                            preferences.edit().putString("device_id", newDeviceId).apply()
                            registeredDeviceId = runCatching { UUID.fromString(newDeviceId) }.getOrNull()
                        },
                    )
                    else -> AdminLoginScreen(
                        deviceId = registeredDeviceId!!,
                        onAuthenticated = { credentials = it },
                    )
                }
            }
        }
    }
}

@Composable
private fun AdminEnrollmentRequiredScreen(onActivated: (String) -> Unit) {
    var invitation by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var deviceLabel by remember { mutableStateOf("Android Admin Device") }
    var totp by remember { mutableStateOf("") }
    var pending by remember { mutableStateOf<AdminEnrollmentApi.PendingEnrollment?>(null) }
    var busy by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()

    val manualSecret = pending?.provisioningUri?.let { uri ->
        runCatching {
            uri.substringAfter("?", "").split("&")
                .first { it.startsWith("secret=") }
                .substringAfter("=")
                .let { URLDecoder.decode(it, "UTF-8") }
        }.getOrNull()
    }

    Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
        Column(
            modifier = Modifier.fillMaxSize().padding(24.dp),
            verticalArrangement = Arrangement.Center,
        ) {
            Text("SnapDragon Admin", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
            Text(
                modifier = Modifier.padding(top = 12.dp, bottom = 8.dp),
                text = if (pending == null) "تفعيل دعوة الإدارة" else "تأكيد المصادقة الثنائية",
                style = MaterialTheme.typography.titleMedium,
            )
            if (pending == null) {
                Text("أدخل رمز الدعوة الذي استلمته من مسؤول النظام.")
                OutlinedTextField(
                    value = invitation, onValueChange = { invitation = it.trim() },
                    modifier = Modifier.fillMaxWidth().padding(top = 12.dp),
                    label = { Text("رمز الدعوة") }, singleLine = true, enabled = !busy,
                )
                OutlinedTextField(
                    value = password, onValueChange = { password = it },
                    modifier = Modifier.fillMaxWidth().padding(top = 10.dp),
                    label = { Text("كلمة مرور جديدة (12 حرفًا على الأقل)") },
                    singleLine = true, visualTransformation = PasswordVisualTransformation(), enabled = !busy,
                )
                OutlinedTextField(
                    value = deviceLabel, onValueChange = { deviceLabel = it.take(120) },
                    modifier = Modifier.fillMaxWidth().padding(top = 10.dp),
                    label = { Text("اسم هذا الجهاز") }, singleLine = true, enabled = !busy,
                )
                Button(
                    modifier = Modifier.fillMaxWidth().padding(top = 18.dp),
                    enabled = !busy && invitation.isNotBlank() && password.length >= 12 && deviceLabel.isNotBlank(),
                    onClick = {
                        busy = true
                        message = null
                        scope.launch {
                            try {
                                pending = AdminEnrollmentApi().redeem(invitation, password, deviceLabel)
                                password = ""
                                invitation = ""
                            } catch (error: Exception) {
                                message = error.message ?: "تعذر تفعيل الدعوة. تحقق من الرمز والاتصال."
                            } finally { busy = false }
                        }
                    },
                ) { if (busy) CircularProgressIndicator() else Text("التحقق من الدعوة") }
            } else {
                Text("أضف المفتاح التالي يدويًا في تطبيق مصادقة مثل Google Authenticator، ثم أدخل الرمز الحالي.")
                if (manualSecret != null) {
                    Text(
                        text = manualSecret,
                        modifier = Modifier.fillMaxWidth().padding(top = 14.dp),
                        style = MaterialTheme.typography.titleLarge,
                        fontWeight = FontWeight.Bold,
                    )
                } else {
                    Text("تعذر قراءة مفتاح المصادقة. لا تغلق هذه الشاشة قبل إتمام الإعداد.")
                }
                OutlinedTextField(
                    value = totp, onValueChange = { totp = it.filter(Char::isDigit).take(6) },
                    modifier = Modifier.fillMaxWidth().padding(top = 12.dp),
                    label = { Text("رمز المصادقة (6 أرقام)") },
                    singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword),
                    enabled = !busy,
                )
                Button(
                    modifier = Modifier.fillMaxWidth().padding(top = 18.dp),
                    enabled = !busy && totp.length == 6 && manualSecret != null,
                    onClick = {
                        val enrollment = pending ?: return@Button
                        busy = true
                        message = null
                        scope.launch {
                            try {
                                if (AdminEnrollmentApi().complete(enrollment, totp)) {
                                    onActivated(enrollment.deviceId)
                                } else {
                                    message = "لم يتم تأكيد التفعيل. حاول برمز جديد."
                                }
                            } catch (error: Exception) {
                                message = error.message ?: "تعذر إكمال التفعيل."
                            } finally { busy = false }
                        }
                    },
                ) { if (busy) CircularProgressIndicator() else Text("تأكيد وتفعيل الجهاز") }
            }
            message?.let {
                Text(it, modifier = Modifier.padding(top = 14.dp), color = MaterialTheme.colorScheme.error)
            }
        }
    }
}

@Composable
private fun AdminLoginScreen(
    deviceId: UUID,
    onAuthenticated: (AdminAuthApi.Credentials) -> Unit,
) {
    var email by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var totpCode by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    val context = LocalContext.current

    Surface(
        modifier = Modifier.fillMaxSize(),
        color = MaterialTheme.colorScheme.background,
    ) {
        Column(
            modifier = Modifier.fillMaxSize().padding(24.dp),
            verticalArrangement = Arrangement.Center,
        ) {
            Text("SnapDragon Admin", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
            Text(
                modifier = Modifier.padding(top = 8.dp, bottom = 24.dp),
                text = "تسجيل دخول الإدارة الآمن",
                style = MaterialTheme.typography.titleMedium,
            )
            OutlinedTextField(
                value = email,
                onValueChange = { email = it },
                modifier = Modifier.fillMaxWidth(),
                label = { Text("البريد الإلكتروني") },
                singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email),
                enabled = !busy,
            )
            OutlinedTextField(
                value = password,
                onValueChange = { password = it },
                modifier = Modifier.fillMaxWidth().padding(top = 12.dp),
                label = { Text("كلمة المرور") },
                singleLine = true,
                visualTransformation = PasswordVisualTransformation(),
                enabled = !busy,
            )
            OutlinedTextField(
                value = totpCode,
                onValueChange = { value -> totpCode = value.filter(Char::isDigit).take(6) },
                modifier = Modifier.fillMaxWidth().padding(top = 12.dp),
                label = { Text("رمز المصادقة (6 أرقام)") },
                singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword),
                enabled = !busy,
            )
            Button(
                onClick = {
                    message = null
                    busy = true
                    scope.launch {
                        try {
                            DeviceKeyManager.createKeyIfAbsent()
                            val result = AdminAuthApi().login(email, password, totpCode, deviceId)
                            RefreshTokenStore(context).save(result.refreshToken)
                            onAuthenticated(result)
                            password = ""
                            totpCode = ""
                        } catch (error: Exception) {
                            message = when (error) {
                                is IllegalArgumentException -> error.message ?: "تحقق من بيانات الدخول وإعداد عنوان السيرفر."
                                else -> "تعذر تسجيل الدخول. تحقق من اتصال السيرفر والبيانات ثم حاول مجددًا."
                            }
                        } finally {
                            busy = false
                        }
                    }
                },
                modifier = Modifier.fillMaxWidth().padding(top = 20.dp),
                enabled = !busy && email.isNotBlank() && password.isNotEmpty() && totpCode.length == 6,
            ) {
                if (busy) CircularProgressIndicator() else Text("تسجيل الدخول")
            }
            message?.let {
                Text(
                    modifier = Modifier.padding(top = 16.dp),
                    text = it,
                    color = MaterialTheme.colorScheme.secondary,
                    style = MaterialTheme.typography.bodyMedium,
                )
            }
            Text(
                modifier = Modifier.padding(top = 24.dp),
                text = "يجب تفعيل الحساب وربط هذا الجهاز بدعوة صالحة قبل تسجيل الدخول.",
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
            Text("تم استعادة الجلسة الآمنة", modifier = Modifier.padding(top = 12.dp))
            Text("معرّف الجلسة: $sessionId", modifier = Modifier.padding(top = 8.dp))
            Text("سجل العمليات الإدارية", modifier = Modifier.padding(top = 28.dp), style = MaterialTheme.typography.titleLarge)
            Button(
                modifier = Modifier.fillMaxWidth().padding(top = 12.dp),
                enabled = !auditBusy && (auditEvents.isEmpty() || auditHasMore),
                onClick = {
                    auditBusy = true
                    message = null
                    scope.launch {
                        try {
                            val page = AdminAuditApi().listEvents(
                                accessToken = accessToken,
                                limit = 50,
                                offset = auditEvents.size,
                            )
                            auditEvents = auditEvents + page.events
                            auditHasMore = page.events.size == page.limit
                        } catch (error: Exception) {
                            message = when (error) {
                                is AdminApiException -> if (error.httpStatus == 401) {
                                    "انتهت صلاحية الجلسة. سجّل الخروج ثم ادخل مرة أخرى."
                                } else {
                                    "تعذر تحميل سجل العمليات (HTTP ${error.httpStatus})."
                                }
                                else -> "تعذر تحميل سجل العمليات. تحقق من اتصال السيرفر."
                            }
                        } finally {
                            auditBusy = false
                        }
                    }
                },
            ) {
                if (auditBusy) CircularProgressIndicator()
                else Text(if (auditEvents.isEmpty()) "تحميل سجل العمليات" else "تحميل المزيد من العمليات")
            }
            if (auditEvents.isNotEmpty()) {
                auditEvents.forEach { event ->
                    Column(modifier = Modifier.fillMaxWidth().padding(top = 12.dp)) {
                        Text(event.action, fontWeight = FontWeight.Bold)
                        Text("${event.resourceType} • ${event.outcome}")
                        Text(event.occurredAt, style = MaterialTheme.typography.bodySmall)
                        Text("معرّف العملية: ${event.eventId}", style = MaterialTheme.typography.bodySmall)
                    }
                }
                if (!auditHasMore && !auditBusy) {
                    Text("وصلت إلى نهاية سجل العمليات.", modifier = Modifier.padding(top = 12.dp))
                }
            } else if (!auditBusy && message == null) {
                Text("اضغط تحميل سجل العمليات لعرض أحدث الأحداث.", modifier = Modifier.padding(top = 8.dp))
            }
            Button(
                modifier = Modifier.fillMaxWidth().padding(top = 24.dp),
                enabled = !busy,
                onClick = {
                    busy = true
                    scope.launch {
                        try {
                            onLogout()
                            message = "تم إنهاء الجلسة على السيرفر."
                        } catch (_: Exception) {
                            message = "تعذر تأكيد الإلغاء من السيرفر. أُزيل الرمز المحفوظ من هذا الجهاز."
                        } finally {
                            busy = false
                        }
                    }
                },
            ) {
                if (busy) CircularProgressIndicator() else Text("تسجيل الخروج")
            }
            message?.let { Text(it, modifier = Modifier.padding(top = 16.dp), color = MaterialTheme.colorScheme.error) }
        }
    }
}
