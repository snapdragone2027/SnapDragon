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
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.platform.LocalContext
import com.snapdragon.admin.network.AdminAuthApi
import com.snapdragon.admin.security.DeviceKeyManager
import com.snapdragon.admin.security.RefreshTokenStore
import java.util.UUID
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    // Access credentials stay in process memory only. A later step will add
    // protected refresh-token storage and refresh/logout lifecycle handling.
    private var activeCredentials: AdminAuthApi.Credentials? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val preferences = getSharedPreferences("admin_device", MODE_PRIVATE)
        val deviceId = preferences.getString("device_id", null)?.let(UUID::fromString)
            ?: UUID.randomUUID().also {
                preferences.edit().putString("device_id", it.toString()).apply()
            }

        setContent {
            MaterialTheme {
                AdminLoginScreen(
                    deviceId = deviceId,
                    onAuthenticated = { credentials -> activeCredentials = credentials },
                )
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
            modifier = Modifier
                .fillMaxSize()
                .padding(24.dp),
            verticalArrangement = Arrangement.Center,
        ) {
            Text(
                text = "SnapDragon Admin",
                style = MaterialTheme.typography.headlineMedium,
                fontWeight = FontWeight.Bold,
            )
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
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 12.dp),
                label = { Text("كلمة المرور") },
                singleLine = true,
                visualTransformation = PasswordVisualTransformation(),
                enabled = !busy,
            )
            OutlinedTextField(
                value = totpCode,
                onValueChange = { value -> totpCode = value.filter(Char::isDigit).take(6) },
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 12.dp),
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
                            val credentials = AdminAuthApi().login(
                                email = email,
                                password = password,
                                totpCode = totpCode,
                                deviceId = deviceId,
                            )
                            RefreshTokenStore(context).save(credentials.refreshToken)
                            onAuthenticated(credentials)
                            password = ""
                            totpCode = ""
                            message = "تم تسجيل الدخول بنجاح. الجلسة محفوظة في الذاكرة لهذه الجلسة فقط."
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
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 20.dp),
                enabled = !busy && email.isNotBlank() && password.isNotEmpty() && totpCode.length == 6,
            ) {
                if (busy) {
                    CircularProgressIndicator()
                } else {
                    Text("تسجيل الدخول")
                }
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
