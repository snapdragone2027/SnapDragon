package com.snapdragon.admin

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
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
import com.snapdragon.admin.network.AdminSessionApi
import com.snapdragon.admin.security.DeviceKeyManager
import com.snapdragon.admin.security.RefreshTokenStore
import java.util.UUID
import kotlinx.coroutines.launch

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
                    deviceId == null -> AdminEnrollmentRequiredScreen()
                    else -> AdminLoginScreen(
                        deviceId = deviceId,
                        onAuthenticated = { credentials = it },
                    )
                }
            }
        }
    }
}

@Composable
private fun AdminEnrollmentRequiredScreen() {
    Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
        Column(
            modifier = Modifier.fillMaxSize().padding(24.dp),
            verticalArrangement = Arrangement.Center,
        ) {
            Text(
                "SnapDragon Admin",
                style = MaterialTheme.typography.headlineMedium,
                fontWeight = FontWeight.Bold,
            )
            Text(
                modifier = Modifier.padding(top = 16.dp),
                text = "هذا الجهاز غير مسجل لدى السيرفر بعد.",
                style = MaterialTheme.typography.titleMedium,
            )
            Text(
                modifier = Modifier.padding(top = 8.dp),
                text = "يلزم تفعيل دعوة الإدارة أولاً. لن يحاول التطبيق تسجيل الدخول بمعرّف جهاز محلي غير معتمد.",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.secondary,
            )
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
private fun AdminSessionScreen(sessionId: String, onLogout: suspend () -> Unit) {
    var busy by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    Surface(Modifier.fillMaxSize()) {
        Column(
            modifier = Modifier.fillMaxSize().padding(24.dp),
            verticalArrangement = Arrangement.Center,
        ) {
            Text("SnapDragon Admin", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
            Text("تم استعادة الجلسة الآمنة", modifier = Modifier.padding(top = 12.dp))
            Text("معرّف الجلسة: $sessionId", modifier = Modifier.padding(top = 8.dp))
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
            message?.let { Text(it, modifier = Modifier.padding(top = 16.dp)) }
        }
    }
}
