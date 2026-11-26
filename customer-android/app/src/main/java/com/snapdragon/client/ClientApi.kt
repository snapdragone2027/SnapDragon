package com.snapdragon.client

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
import java.net.URL

data class ClientSession(val token:String,val displayName:String,val email:String)
data class ClientFeed(val ads:List<JSONObject>,val notifications:List<JSONObject>,val release:JSONObject?,val adConfig:JSONObject?)

class ClientApi(private val baseUrl:String="https://snapdragon-cloud-platform-2026.bbtt77290.workers.dev") {
    suspend fun requestCode(email:String,name:String)=withContext(Dispatchers.IO) {
        call("/api/client/auth/request-code","POST",null,JSONObject().put("email",email).put("display_name",name))
    }
    suspend fun verifyCode(email:String,code:String)=withContext(Dispatchers.IO) {
        val result=call("/api/client/auth/verify-code","POST",null,JSONObject().put("email",email).put("code",code))
        val user=result.getJSONObject("user")
        ClientSession(result.getString("access_token"),user.optString("display_name"),user.optString("email"))
    }
    suspend fun registerDevice(token:String,key:String)=withContext(Dispatchers.IO) {
        call("/api/client/devices/register","POST",token,JSONObject().put("device_key",key).put("device_label",android.os.Build.MANUFACTURER+" "+android.os.Build.MODEL).put("app_version","1.0.0"))
    }
    suspend fun feed(token:String)=withContext(Dispatchers.IO) {
        val result=call("/api/client/feed","GET",token,null)
        fun array(name:String):List<JSONObject>{val a=result.optJSONArray(name)?:org.json.JSONArray();return (0 until a.length()).map{a.getJSONObject(it)}}
        val adConfig=runCatching { call("/api/client/ads/config","GET",token,null).optJSONObject("config") }.getOrNull()
        ClientFeed(array("ads"),array("notifications"),result.optJSONObject("latest_release"),adConfig)
    }
    suspend fun markRead(token:String,id:String)=withContext(Dispatchers.IO) {
        call("/api/client/notifications/$id/read","POST",token,JSONObject())
    }
    suspend fun logout(token:String)=withContext(Dispatchers.IO) { call("/api/client/auth/logout","POST",token,JSONObject()) }
    private fun call(path:String,method:String,token:String?,payload:JSONObject?):JSONObject {
        val url=URL(baseUrl.trimEnd('/')+path)
        require(url.protocol=="https" && url.userInfo==null && url.query==null && url.ref==null)
        val connection=(url.openConnection() as HttpURLConnection).apply {
            requestMethod=method;connectTimeout=10000;readTimeout=15000;useCaches=false
            setRequestProperty("Accept","application/json")
            if(token!=null)setRequestProperty("Authorization","Bearer $token")
            if(payload!=null){doOutput=true;setRequestProperty("Content-Type","application/json; charset=utf-8")}
        }
        try {
            if(payload!=null) OutputStreamWriter(connection.outputStream,Charsets.UTF_8).use{it.write(payload.toString())}
            val status=connection.responseCode
            val stream=if(status in 200..299)connection.inputStream else connection.errorStream
            val text=stream?.let{BufferedReader(InputStreamReader(it,Charsets.UTF_8)).use{reader->reader.readText()}}.orEmpty()
            if(status !in 200..299)throw IllegalStateException(when(status){401->"انتهت الجلسة، سجّل الدخول مجدداً.";429->"محاولات كثيرة. انتظر قليلاً.";503->"خدمة البريد غير مهيأة حالياً.";else->"تعذر تنفيذ الطلب ($status)."})
            return if(text.isBlank())JSONObject() else JSONObject(text)
        } finally { connection.disconnect() }
    }
}
