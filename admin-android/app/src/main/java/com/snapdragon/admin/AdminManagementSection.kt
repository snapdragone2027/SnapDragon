package com.snapdragon.admin

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.snapdragon.admin.network.AdminApiException
import com.snapdragon.admin.network.AdminManagementApi
import kotlinx.coroutines.launch
import org.json.JSONObject

@Composable
fun AdminManagementSection(kind: String, title: String, token: String) {
    val api = remember { AdminManagementApi() }
    val scope = rememberCoroutineScope()
    val fields = remember(kind) { mutableStateMapOf<String, String>() }
    var rows by remember(kind) { mutableStateOf<List<JSONObject>>(emptyList()) }
    var loaded by remember(kind) { mutableStateOf(false) }
    var busy by remember(kind) { mutableStateOf(false) }
    var message by remember(kind) { mutableStateOf<String?>(null) }
    val definitions = when(kind) {
        "users" -> listOf("display_name" to "اسم المستخدم","email" to "البريد الإلكتروني (اختياري)")
        "devices" -> listOf("device_key" to "معرّف الجهاز (لن يُخزّن نصه)","device_label" to "اسم الجهاز","user_id" to "معرّف المستخدم (اختياري)","platform" to "النظام","app_version" to "إصدار التطبيق")
        "ads" -> listOf("title" to "عنوان الإعلان","message" to "نص الإعلان","placement" to "مكان العرض: home/search/player/download","target_url" to "رابط HTTPS اختياري")
        "notifications" -> listOf("title" to "عنوان الإشعار","body" to "محتوى الإشعار","audience" to "الجمهور: all/active/specific","target_user_id" to "معرّف المستخدم عند اختيار specific","scheduled_at" to "موعد الإرسال ISO اختياري")
        else -> listOf("application_id" to "com.snapdragon.client أو com.snapdragon.admin","version_name" to "اسم الإصدار","version_code" to "رقم الإصدار (رقم صحيح)","apk_url" to "رابط APK آمن HTTPS","sha256" to "SHA-256 (64 خانة)","release_notes" to "ملاحظات الإصدار")
    }
    Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState())) {
        Text(title, style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        Text("إدارة مرتبطة بقاعدة بيانات SnapDragon وبصلاحية جلسة الأدمن.", modifier = Modifier.padding(top=6.dp), color=MaterialTheme.colorScheme.secondary)
        Button(onClick={
            busy=true; message=null
            scope.launch { try { rows=api.list(kind,token); loaded=true } catch(e:Exception) { message=if(e is AdminApiException && e.httpStatus==401) "انتهت الجلسة." else "تعذر تحميل البيانات." } finally { busy=false } }
        }, enabled=!busy, modifier=Modifier.fillMaxWidth().padding(top=12.dp)) { Text(if(busy) "جارٍ التحميل…" else "تحديث القائمة") }
        Text("إضافة سجل", style=MaterialTheme.typography.titleLarge, fontWeight=FontWeight.Bold, modifier=Modifier.padding(top=18.dp,bottom=8.dp))
        definitions.forEach { (key,label) ->
            OutlinedTextField(value=fields[key].orEmpty(),onValueChange={fields[key]=it},label={Text(label)},singleLine=key !in listOf("message","body","release_notes"),modifier=Modifier.fillMaxWidth().padding(vertical=4.dp),enabled=!busy)
        }
        Button(onClick={
            busy=true; message=null
            scope.launch {
                try {
                    val payload=JSONObject()
                    definitions.forEach { (key,_) ->
                        val value=fields[key].orEmpty().trim()
                        if(value.isNotEmpty()) { if(key=="version_code") payload.put(key,value.toInt()) else payload.put(key,value) }
                    }
                    api.create(kind,token,payload)
                    definitions.forEach { (key,_) -> fields[key]="" }
                    rows=api.list(kind,token); loaded=true; message="تم حفظ السجل."
                } catch(e:Exception) { message=if(e is AdminApiException) "رفض الخادم الطلب (${e.httpStatus}). راجع الحقول." else e.message ?: "تعذر الحفظ." }
                finally { busy=false }
            }
        },enabled=!busy && definitions.any { fields[it.first].orEmpty().isNotBlank() },modifier=Modifier.fillMaxWidth().padding(top=8.dp)) { Text(if(busy) "جارٍ الحفظ…" else "حفظ") }
        Text("السجلات",style=MaterialTheme.typography.titleLarge,fontWeight=FontWeight.Bold,modifier=Modifier.padding(top=20.dp,bottom=8.dp))
        if(!loaded) Text("اضغط تحديث القائمة لعرض السجلات.")
        else if(rows.isEmpty()) Text("لا توجد سجلات حتى الآن.")
        else rows.forEach { item ->
            val idKey=when(kind){"users"->"user_id";"devices"->"device_id";"ads"->"campaign_id";"notifications"->"notification_id";else->"release_id"}
            val id=item.optString(idKey)
            Card(Modifier.fillMaxWidth().padding(vertical=5.dp),colors=CardDefaults.cardColors(containerColor=MaterialTheme.colorScheme.surfaceVariant)) {
                Column(Modifier.padding(12.dp)) {
                    Text(item.optString("display_name",item.optString("title",item.optString("device_label",item.optString("version_name",id)))),fontWeight=FontWeight.Bold)
                    Text(item.toString(2),style=MaterialTheme.typography.bodySmall)
                    val statuses=when(kind){"users"->listOf("active","suspended");"devices"->listOf("active","blocked");"ads"->listOf("draft","active","paused","archived");"notifications"->listOf("draft","scheduled","cancelled");else->listOf("draft","published","withdrawn")}
                    Row(horizontalArrangement=Arrangement.spacedBy(4.dp)) {
                        statuses.forEach { status ->
                            FilterChip(selected=item.optString("status")==status,onClick={
                                busy=true
                                scope.launch { try { api.setStatus(kind,id,status,token); rows=api.list(kind,token) } catch(e:Exception) { message="تعذر تحديث الحالة." } finally { busy=false } }
                            },label={Text(status)})
                        }
                    }
                }
            }
        }
        message?.let { Text(it,modifier=Modifier.padding(top=10.dp),color=MaterialTheme.colorScheme.error) }
    }
}
