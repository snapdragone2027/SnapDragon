package com.snapdragon.admin

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.foundation.Image
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.snapdragon.admin.network.AdminAuthApi
import com.snapdragon.admin.network.AdminAuditApi
import com.snapdragon.admin.network.AdminControlApi
import com.snapdragon.admin.network.AdminApiException
import com.snapdragon.admin.network.AdminSessionApi
import com.snapdragon.admin.security.RefreshTokenStore
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme(
                colorScheme = lightColorScheme(
                    primary = Color(0xFFB88B3A),
                    secondary = Color(0xFF536782),
                    tertiary = Color(0xFFD7B46A),
                    background = Color(0xFFF4F6FA),
                    surface = Color(0xFFFFFFFF),
                    surfaceVariant = Color(0xFFE9EEF5),
                    onPrimary = Color(0xFFFFFFFF),
                    onSecondary = Color(0xFFFFFFFF),
                    onBackground = Color(0xFF182438),
                    onSurface = Color(0xFF182438),
                    error = Color(0xFFB3261E)
                )
            ) {
                val context = LocalContext.current
                val tokenStore = remember { RefreshTokenStore(context) }
                var credentials by remember { mutableStateOf<AdminAuthApi.Credentials?>(null) }
                var restoring by remember { mutableStateOf(true) }
                LaunchedEffect(Unit) {
                    val savedToken = tokenStore.read()
                    val savedEmail = tokenStore.readEmail()
                    val savedDeviceId = tokenStore.readDeviceId()
                    if (!savedToken.isNullOrBlank() && !savedEmail.isNullOrBlank() && !savedDeviceId.isNullOrBlank()) {
                        try {
                            val active = AdminSessionApi().refresh(savedToken, savedEmail, savedDeviceId)
                            tokenStore.save(active.refreshToken, savedEmail, savedDeviceId)
                            credentials = AdminAuthApi.Credentials(active.accessToken, active.refreshToken, active.sessionId, active.accessExpiresAt, active.refreshExpiresAt, savedEmail, savedDeviceId)
                        } catch (_: Exception) { tokenStore.clear() }
                    } else if (!savedToken.isNullOrBlank()) tokenStore.clear()
                    restoring = false
                }
                when {
                    restoring -> Surface(Modifier.fillMaxSize()) {
                        Column(Modifier.fillMaxSize(), verticalArrangement = Arrangement.Center) {
                            CircularProgressIndicator(); Text("جارٍ التحقق من جلسة الإدارة")
                        }
                    }
                    credentials != null -> AdminConsoleScreen(
                        sessionId = credentials!!.sessionId, accessToken = credentials!!.accessToken,
                        recoveryCodes = credentials!!.recoveryCodes,
                        onLogout = {
                            try { AdminSessionApi().logout(credentials!!.accessToken) }
                            finally { tokenStore.clear(); credentials = null }
                        },
                    )
                    else -> AdminLoginScreen(onAuthenticated = {
                        tokenStore.save(it.refreshToken, it.email, it.deviceId)
                        credentials = it
                    })
                }
            }
        }
    }
}

@Composable
private fun AdminLoginScreen(onAuthenticated: (AdminAuthApi.Credentials) -> Unit) {
    val context = LocalContext.current
    val api = remember { AdminAuthApi() }
    var email by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var totp by remember { mutableStateOf("") }
    var pin by remember { mutableStateOf("") }
    var confirmPin by remember { mutableStateOf("") }
    var pinSetupMode by remember { mutableStateOf(false) }
    var recoveryCode by remember { mutableStateOf("") }
    var preparation by remember { mutableStateOf<AdminAuthApi.LoginPreparation?>(null) }
    var recoveryPreparation by remember { mutableStateOf<AdminAuthApi.RecoveryPreparation?>(null) }
    var recoveryMode by remember { mutableStateOf(false) }
    var resetMode by remember { mutableStateOf(false) }
    var resetSecret by remember { mutableStateOf("") }
    var setupMode by remember { mutableStateOf(false) }
    var inviteMode by remember { mutableStateOf(false) }
    var inviteToken by remember { mutableStateOf("") }
    var bootstrapSecret by remember { mutableStateOf("") }
    var confirmPassword by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
        Column(Modifier.fillMaxSize().padding(24.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.Center) {
            Card(modifier = Modifier.fillMaxWidth().padding(bottom = 22.dp), shape = androidx.compose.foundation.shape.RoundedCornerShape(28.dp), colors = androidx.compose.material3.CardDefaults.cardColors(containerColor = Color(0xFFE9EEF5))) {
                Column(Modifier.fillMaxWidth().background(Color(0xFF172338)).padding(22.dp), horizontalAlignment = androidx.compose.ui.Alignment.CenterHorizontally) {
                    Image(painter = painterResource(id = R.drawable.ic_snapdragon_mark), contentDescription = "SnapDragon", modifier = Modifier.size(112.dp), contentScale = ContentScale.Fit)
                    Text("SnapDragon", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Black, color = Color(0xFFFFFFFF))
                    Text("ADMIN CONTROL CENTER", style = MaterialTheme.typography.labelLarge, color = Color(0xFFD7B46A), fontWeight = FontWeight.Bold)
                    Text("إدارة آمنة. تحكم كامل. رؤية واضحة.", modifier = Modifier.padding(top = 8.dp), color = Color(0xFFD1D9E5), style = MaterialTheme.typography.bodyMedium)
                }
            }
            Text(when { inviteMode -> "تفعيل دعوة الأدمن"; setupMode -> "تهيئة حساب المالك لأول مرة"; pinSetupMode -> "إعداد رمز الدخول الثابت"; resetMode -> "تغيير كلمة سر حساب المالك"; recoveryMode -> "استرداد حساب الأدمن"; else -> "مرحبًا بعودتك" }, style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
            Text(when { inviteMode -> "أدخل رمز الدعوة الذي أنشأه أدمن حالي، ثم اختر كلمة مرور ورمز PIN خاصين بك."; setupMode -> "أنشئ حساب المالك المحمي"; pinSetupMode -> "اختر رمزًا ثابتًا من 6 أرقام"; resetMode -> "تحديث بيانات الوصول"; recoveryMode -> "تسجيل جهاز موثوق جديد"; else -> "سجّل الدخول إلى منصة SnapDragon الإدارية" }, modifier = Modifier.padding(top = 6.dp, bottom = 18.dp), style = MaterialTheme.typography.bodyMedium, color = Color(0xFF66758C))
            OutlinedTextField(value = email, onValueChange = { email = it.trim(); preparation = null; totp = "" }, modifier = Modifier.fillMaxWidth(), label = { Text("البريد الإلكتروني") }, singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email), enabled = !busy)
            OutlinedTextField(value = password, onValueChange = { password = it; preparation = null; totp = "" }, modifier = Modifier.fillMaxWidth().padding(top = 10.dp), label = { Text(if (resetMode) "كلمة المرور الجديدة" else "كلمة المرور") }, singleLine = true, visualTransformation = PasswordVisualTransformation(), enabled = !busy)
            if (setupMode || resetMode || inviteMode) {
                OutlinedTextField(value = confirmPassword, onValueChange = { confirmPassword = it }, modifier = Modifier.fillMaxWidth().padding(top = 10.dp), label = { Text("تأكيد كلمة المرور") }, singleLine = true, visualTransformation = PasswordVisualTransformation(), enabled = !busy)
                if (setupMode) OutlinedTextField(value = bootstrapSecret, onValueChange = { bootstrapSecret = it }, modifier = Modifier.fillMaxWidth().padding(top = 10.dp), label = { Text("رمز التهيئة السري من Cloudflare") }, singleLine = true, visualTransformation = PasswordVisualTransformation(), enabled = !busy)
                if (inviteMode) OutlinedTextField(value = inviteToken, onValueChange = { inviteToken = it.trim() }, modifier = Modifier.fillMaxWidth().padding(top = 10.dp), label = { Text("رمز دعوة الأدمن") }, singleLine = true, visualTransformation = PasswordVisualTransformation(), enabled = !busy)
                if (resetMode) {
                    OutlinedTextField(value = resetSecret, onValueChange = { resetSecret = it }, modifier = Modifier.fillMaxWidth().padding(top = 10.dp), label = { Text("رمز Cloudflare السري الذي غيّرته") }, singleLine = true, visualTransformation = PasswordVisualTransformation(), enabled = !busy)
                }
            }
            if (pinSetupMode) OutlinedTextField(value = bootstrapSecret, onValueChange = { bootstrapSecret = it }, modifier = Modifier.fillMaxWidth().padding(top = 10.dp), label = { Text("رمز التهيئة السري من Cloudflare") }, singleLine = true, visualTransformation = PasswordVisualTransformation(), enabled = !busy)
            if (setupMode || pinSetupMode || inviteMode) {
                OutlinedTextField(value = pin, onValueChange = { pin = it.filter { digit -> digit in '0'..'9' }.take(6); preparation = null; totp = "" }, modifier = Modifier.fillMaxWidth().padding(top = 10.dp), label = { Text("اختر رمز الدخول الثابت (6 أرقام)") }, singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword), visualTransformation = PasswordVisualTransformation(), enabled = !busy)
                OutlinedTextField(value = confirmPin, onValueChange = { confirmPin = it.filter(Char::isDigit).take(6) }, modifier = Modifier.fillMaxWidth().padding(top = 10.dp), label = { Text("تأكيد رمز الدخول") }, singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword), visualTransformation = PasswordVisualTransformation(), enabled = !busy)
            }
            if (!setupMode && !pinSetupMode && !resetMode && !recoveryMode && !inviteMode) {
                OutlinedTextField(value = pin, onValueChange = { pin = it.filter(Char::isDigit).take(6); preparation = null; totp = "" }, modifier = Modifier.fillMaxWidth().padding(top = 10.dp), label = { Text("رمز الدخول الثابت (6 أرقام)") }, singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword), visualTransformation = PasswordVisualTransformation(), enabled = !busy)
            }
            if (recoveryMode && recoveryPreparation == null) {
                OutlinedTextField(value = recoveryCode, onValueChange = { recoveryCode = it.trim() }, modifier = Modifier.fillMaxWidth().padding(top = 10.dp), label = { Text("رمز الاسترداد") }, singleLine = true, enabled = !busy)
            }
            val provisioningUri = recoveryPreparation?.provisioningUri ?: preparation?.provisioningUri
            val provisioningSecret = recoveryPreparation?.provisioningSecret ?: preparation?.provisioningSecret
            if (provisioningUri != null && provisioningSecret != null) {
                Text("أضف حسابًا يدويًا في تطبيق المصادقة باستخدام المفتاح التالي، ثم أدخل الرمز الحالي:", modifier = Modifier.padding(top = 16.dp), fontWeight = FontWeight.Bold)
                Text(provisioningSecret, modifier = Modifier.fillMaxWidth().padding(top = 8.dp), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                Text("الإعداد: SHA1 • 6 أرقام • 30 ثانية", modifier = Modifier.padding(top = 4.dp), style = MaterialTheme.typography.bodySmall)
            }
            if ((!recoveryMode && preparation != null) || (recoveryMode && recoveryPreparation != null)) {
                OutlinedTextField(value = totp, onValueChange = { totp = it.filter(Char::isDigit).take(6) }, modifier = Modifier.fillMaxWidth().padding(top = 12.dp), label = { Text("رمز المصادقة (6 أرقام)") }, singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number), enabled = !busy)
            }
            Button(onClick = {
                busy = true; message = null
                scope.launch {
                    try {
                        if (inviteMode) {
                            require(password.length >= 12 && password == confirmPassword) { "تأكد من تطابق كلمتي المرور وأنهما 12 حرفًا على الأقل." }
                            require(pin.length == 6 && pin == confirmPin) { "تأكد من تطابق رمز الدخول المكوّن من 6 أرقام." }
                            api.enrollInvitedAdmin(email, password, pin, inviteToken)
                            inviteMode = false; inviteToken = ""; password = ""; confirmPassword = ""; pin = ""; confirmPin = ""
                            message = "تم إنشاء حساب الأدمن. يمكنك الآن تسجيل الدخول بالبريد وكلمة المرور ورمز PIN."
                        } else if (resetMode) {
                            require(password.length >= 12 && password == confirmPassword) { "تأكد من تطابق كلمتي المرور وأنهما 12 حرفًا على الأقل." }
                            api.resetOwnerPassword(email, password, resetSecret)
                            password = ""; confirmPassword = ""; resetSecret = ""; resetMode = false
                            message = "تم تغيير كلمة السر. ارجع لتسجيل الدخول واستخدم كلمة السر الجديدة."
                        } else if (setupMode) {
                            require(password.length >= 12 && password == confirmPassword) { "تأكد من تطابق كلمتي المرور وأنهما 12 حرفًا على الأقل." }
                            require(pin.length == 6 && pin == confirmPin) { "تأكد من تطابق رمز الدخول المكوّن من 6 أرقام." }
                            api.bootstrapOwner(email, password, bootstrapSecret)
                            api.setupOwnerPin(email, password, bootstrapSecret, pin)
                            preparation = api.prepareLogin(context, email, password, pin)
                            bootstrapSecret = ""; confirmPassword = ""; confirmPin = ""; setupMode = false
                            message = "تم إنشاء الحساب. أضف مفتاح المصادقة إلى تطبيق Authenticator ثم أدخل الرمز الحالي لإكمال الحماية."
                        } else if (pinSetupMode) {
                            require(pin.length == 6 && pin == confirmPin) { "تأكد من تطابق رمز الدخول المكوّن من 6 أرقام." }
                            api.setupOwnerPin(email, password, bootstrapSecret, pin)
                            preparation = api.prepareLogin(context, email, password, pin)
                            bootstrapSecret = ""; confirmPin = ""; pinSetupMode = false
                            message = "تم إعداد رمز الدخول. أكمل الآن تفعيل المصادقة الثنائية على هذا الجهاز."
                        } else if (recoveryMode) {
                            if (recoveryPreparation == null) {
                                recoveryPreparation = api.beginRecovery(email, password, recoveryCode, context)
                                message = "تم قبول رمز الاسترداد. أضف وسيلة المصادقة الجديدة ثم أدخل الرمز الحالي."
                            } else {
                                onAuthenticated(api.finishRecovery(recoveryPreparation!!, totp))
                            }
                        } else if (preparation == null) {
                            preparation = api.prepareLogin(context, email, password, pin)
                            message = if (preparation?.provisioningUri != null)
                                "امسح رمز المصادقة أو أدخل المفتاح الظاهر، ثم اكتب الرمز المكوّن من 6 أرقام."
                            else "أدخل رمز المصادقة الحالي لإكمال تسجيل الدخول الآمن."
                        } else {
                            onAuthenticated(api.finishLogin(context, preparation!!, totp))
                        }
                    } catch (error: Exception) { message = error.message ?: "تعذر إكمال التحقق. راجع البيانات وحاول مرة أخرى." }
                    finally { busy = false }
                }
            }, modifier = Modifier.fillMaxWidth().padding(top = 18.dp), enabled = !busy && email.contains("@") && password.isNotEmpty() && (!setupMode || (bootstrapSecret.length >= 32 && confirmPassword == password && password.length >= 12 && pin.length == 6 && pin == confirmPin)) && (!inviteMode || (inviteToken.length >= 40 && confirmPassword == password && password.length >= 12 && pin.length == 6 && pin == confirmPin)) && (!pinSetupMode || (bootstrapSecret.length >= 32 && pin.length == 6 && pin == confirmPin)) && (!resetMode || (resetSecret.length >= 32 && confirmPassword == password && password.length >= 12)) && (!recoveryMode || recoveryPreparation != null || recoveryCode.isNotBlank()) && ((setupMode || pinSetupMode || resetMode) || (recoveryMode && recoveryPreparation == null) || (recoveryMode && totp.length == 6) || (!recoveryMode && pin.length == 6 && (preparation == null || totp.length == 6)))) {
                if (busy) CircularProgressIndicator() else Text(when { inviteMode -> "تفعيل دعوة الأدمن"; setupMode -> "إنشاء حساب المالك"; pinSetupMode -> "حفظ رمز الدخول الثابت"; resetMode -> "تغيير كلمة السر"; recoveryMode && recoveryPreparation != null -> "تأكيد الاسترداد"; recoveryMode -> "التحقق من رمز الاسترداد"; preparation != null -> "تأكيد رمز المصادقة"; else -> "تسجيل الدخول" })
            }
            if (!setupMode && !pinSetupMode && !recoveryMode && !resetMode && !inviteMode) {
                TextButton(onClick = { inviteMode = true; setupMode = false; pinSetupMode = false; resetMode = false; recoveryMode = false; password = ""; confirmPassword = ""; pin = ""; confirmPin = ""; inviteToken = ""; message = null }, modifier = Modifier.fillMaxWidth(), enabled = !busy) { Text("لدي دعوة للانضمام كأدمن") }
                TextButton(onClick = { setupMode = true; pinSetupMode = false; resetMode = false; preparation = null; bootstrapSecret = ""; confirmPassword = ""; pin = ""; confirmPin = ""; message = null }, modifier = Modifier.fillMaxWidth(), enabled = !busy) { Text("تهيئة حساب المالك لأول مرة") }
                TextButton(onClick = { pinSetupMode = true; setupMode = false; resetMode = false; recoveryMode = false; preparation = null; bootstrapSecret = ""; pin = ""; confirmPin = ""; message = null }, modifier = Modifier.fillMaxWidth(), enabled = !busy) { Text("إعداد رمز الدخول الثابت لأول مرة") }
                TextButton(onClick = { resetMode = true; setupMode = false; pinSetupMode = false; recoveryMode = false; preparation = null; password = ""; confirmPassword = ""; resetSecret = ""; message = null }, modifier = Modifier.fillMaxWidth(), enabled = !busy) { Text("نسيت كلمة سر الأدمن؟ تغيير كلمة السر") }
            } else if (setupMode || pinSetupMode || resetMode || inviteMode) {
                TextButton(onClick = { setupMode = false; pinSetupMode = false; resetMode = false; bootstrapSecret = ""; resetSecret = ""; confirmPassword = ""; confirmPin = ""; pin = ""; password = ""; message = null }, modifier = Modifier.fillMaxWidth(), enabled = !busy) { Text("العودة إلى تسجيل الدخول") }
            } else {
                Button(onClick = { recoveryMode = false; preparation = null; recoveryPreparation = null; totp = ""; recoveryCode = ""; message = null }, modifier = Modifier.fillMaxWidth().padding(top = 8.dp), enabled = !busy) { Text("العودة إلى تسجيل الدخول") }
            }
            if (!setupMode && !pinSetupMode && !recoveryMode && !resetMode && !inviteMode) {
                TextButton(onClick = { recoveryMode = true; resetMode = false; setupMode = false; preparation = null; recoveryPreparation = null; message = null }, modifier = Modifier.fillMaxWidth(), enabled = !busy) { Text("استرداد الحساب بجهاز جديد") }
            }
            if (preparation != null || recoveryPreparation != null) {
                Button(onClick = { preparation = null; recoveryPreparation = null; totp = ""; message = "أعد بدء التحقق من الحساب." }, modifier = Modifier.fillMaxWidth().padding(top = 4.dp), enabled = !busy) { Text("إعادة بدء التحقق") }
            }
            message?.let { Text(it, modifier = Modifier.padding(top = 16.dp), color = MaterialTheme.colorScheme.secondary) }
        }
    }
}

@Composable
private fun AdminSessionScreen(sessionId: String, accessToken: String, recoveryCodes: List<String>, onLogout: suspend () -> Unit) {
    var busy by remember { mutableStateOf(false) }
    var auditBusy by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }
    var auditEvents by remember { mutableStateOf<List<AdminAuditApi.AuditEvent>>(emptyList()) }
    var auditCursor by remember { mutableStateOf<AdminAuditApi.AuditCursor?>(null) }
    var activeSection by remember { mutableStateOf("services") }
    var services by remember { mutableStateOf<List<AdminControlApi.Service>>(emptyList()) }
    var deployments by remember { mutableStateOf<List<AdminControlApi.Deployment>>(emptyList()) }
    var controlBusy by remember { mutableStateOf(false) }
    val controlApi = remember { AdminControlApi() }
    val scope = rememberCoroutineScope()
    Surface(Modifier.fillMaxSize()) {
        Column(Modifier.fillMaxSize().padding(24.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.Center) {
            Text("SnapDragon Admin", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
            Text("تم تسجيل الدخول إلى منصة SnapDragon", modifier = Modifier.padding(top = 12.dp))
            Text("الجلسة: $sessionId", modifier = Modifier.padding(top = 6.dp))
            Text("القائمة الإدارية", modifier = Modifier.padding(top = 22.dp), style = MaterialTheme.typography.titleLarge)
            Button(modifier = Modifier.fillMaxWidth().padding(top = 8.dp), enabled = !controlBusy, onClick = {
                activeSection = "services"; controlBusy = true; message = null
                scope.launch { try { services = controlApi.listServices(accessToken) } catch (_: Exception) { message = "تعذر تحميل الخدمات من السيرفر." } finally { controlBusy = false } }
            }) { Text("الخدمات") }
            Button(modifier = Modifier.fillMaxWidth().padding(top = 6.dp), enabled = !controlBusy, onClick = {
                activeSection = "deployments"; controlBusy = true; message = null
                scope.launch { try { deployments = controlApi.listDeployments(accessToken) } catch (_: Exception) { message = "تعذر تحميل سجل النشر من السيرفر." } finally { controlBusy = false } }
            }) { Text("سجل النشر") }
            if (controlBusy) CircularProgressIndicator(modifier = Modifier.padding(top = 10.dp))
            if (activeSection == "services") {
                Text("الخدمات المسجلة على المنصة", modifier = Modifier.padding(top = 12.dp), fontWeight = FontWeight.Bold)
                if (services.isEmpty() && !controlBusy) Text("اضغط الخدمات لتحميل البيانات أو لا توجد خدمات مسجلة.", modifier = Modifier.padding(top = 6.dp))
                services.forEach { service ->
                    Column(Modifier.fillMaxWidth().padding(top = 10.dp)) {
                        Text(service.name, fontWeight = FontWeight.Bold)
                        Text("${service.kind} • ${service.status}")
                        service.repository?.let { Text("المستودع: $it", style = MaterialTheme.typography.bodySmall) }
                        service.publicUrl?.let { Text(it, style = MaterialTheme.typography.bodySmall) }
                    }
                }
            } else if (activeSection == "deployments") {
                Text("عمليات النشر", modifier = Modifier.padding(top = 12.dp), fontWeight = FontWeight.Bold)
                if (deployments.isEmpty() && !controlBusy) Text("لا توجد عمليات نشر مسجلة أو لم يتم تحميلها بعد.", modifier = Modifier.padding(top = 6.dp))
                deployments.forEach { deployment ->
                    Column(Modifier.fillMaxWidth().padding(top = 10.dp)) {
                        Text(deployment.serviceName, fontWeight = FontWeight.Bold)
                        Text("${deployment.status} • ${deployment.startedAt ?: deployment.createdAt}")
                        deployment.revision?.let { Text("Revision: $it", style = MaterialTheme.typography.bodySmall) }
                    }
                }
            }
            if (recoveryCodes.isNotEmpty()) {
                Text("رموز الاسترداد الجديدة — احفظها خارج الهاتف؛ لن تظهر مرة أخرى:", modifier = Modifier.padding(top = 18.dp), fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.error)
                recoveryCodes.forEach { Text(it, style = MaterialTheme.typography.bodySmall) }
            }
            Text("سجل العمليات الإدارية", modifier = Modifier.padding(top = 26.dp), style = MaterialTheme.typography.titleLarge)
            Button(modifier = Modifier.fillMaxWidth().padding(top = 12.dp), enabled = !auditBusy && (auditEvents.isEmpty() || auditCursor != null), onClick = {
                auditBusy = true; message = null
                scope.launch {
                    try { val page = AdminAuditApi().listEvents(accessToken, 50, auditCursor); auditEvents = auditEvents + page.events; auditCursor = page.nextCursor }
                    catch (error: Exception) { message = if (error is AdminApiException && error.httpStatus == 401) "انتهت الجلسة. سجّل الدخول مرة أخرى." else "تعذر تحميل سجل العمليات." }
                    finally { auditBusy = false }
                }
            }) { if (auditBusy) CircularProgressIndicator() else Text(if (auditEvents.isEmpty()) "تحميل السجل" else "تحميل المزيد") }
            auditEvents.forEach { event -> Column(Modifier.fillMaxWidth().padding(top = 12.dp)) { Text(event.action, fontWeight = FontWeight.Bold); Text("${event.resourceType} • ${event.outcome}"); Text(event.occurredAt, style = MaterialTheme.typography.bodySmall) } }
            if (auditEvents.isNotEmpty() && auditCursor == null && !auditBusy) Text("وصلت إلى نهاية السجل.", modifier = Modifier.padding(top = 10.dp))
            Button(modifier = Modifier.fillMaxWidth().padding(top = 24.dp), enabled = !busy, onClick = {
                busy = true
                scope.launch { try { onLogout() } catch (_: Exception) { message = "تم حذف الجلسة من الجهاز." } finally { busy = false } }
            }) { if (busy) CircularProgressIndicator() else Text("تسجيل الخروج") }
            message?.let { Text(it, modifier = Modifier.padding(top = 16.dp), color = MaterialTheme.colorScheme.error) }
        }
    }
}