package com.snapdragon.admin.network

import android.content.Context
import android.net.Uri

import com.snapdragon.admin.BuildConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
import java.net.URL

class AdminControlApi(private val baseUrl: String = BuildConfig.API_BASE_URL) {
    data class Service(val id:String,val name:String,val kind:String,val status:String,val repository:String?,val publicUrl:String?)
    data class Deployment(val id:String,val serviceName:String,val status:String,val revision:String?,val startedAt:String?,val createdAt:String)
    data class Overview(val users:Int,val activeUsers:Int,val ads:Int,val activeAds:Int,val impressions:Long,val clicks:Long,val notifications:Int,val publishedReleases:Int)
    data class Ad(val id:String,val title:String,val type:String,val placement:String,val priority:Int,val status:String,val mediaUrl:String?,val mediaType:String?,val targetUrl:String?,val advertiserName:String?,val sourceType:String,val providerName:String?,val campaignRef:String?,val impressions:Long,val clicks:Long,val startsAt:String?,val endsAt:String?)
    data class AppUser(val id:String,val email:String?,val displayName:String,val status:String,val createdAt:String,val lastSeenAt:String?)
    data class Notice(val id:String,val title:String,val body:String,val audience:String,val status:String,val scheduledAt:String?,val sentAt:String?)
    data class Release(val id:String,val applicationId:String,val versionName:String,val versionCode:Int,val apkUrl:String,val sha256:String,val notes:String,val status:String)
    data class Settings(val maintenanceMode:Boolean,val maintenanceMessage:String,val adsEnabled:Boolean,val allowRegistration:Boolean,val forceUpdate:Boolean)

    suspend fun overview(token:String)=withContext(Dispatchers.IO){
        val o=get("/api/admin/overview",token).getJSONObject("overview")
        Overview(o.optInt("users"),o.optInt("active_users"),o.optInt("ads"),o.optInt("active_ads"),o.optLong("impressions"),o.optLong("clicks"),o.optInt("notifications"),o.optInt("published_releases"))
    }
    suspend fun listAds(token:String)=withContext(Dispatchers.IO){
        val a=get("/api/admin/ads",token).optJSONArray("ads")?:JSONArray()
        (0 until a.length()).map{val x=a.getJSONObject(it);Ad(x.optString("id"),x.optString("title"),x.optString("type"),x.optString("placement"),x.optInt("priority"),x.optString("status"),nullable(x,"media_url"),nullable(x,"media_type"),nullable(x,"target_url"),nullable(x,"advertiser_name"),x.optString("source_type","first_party"),nullable(x,"provider_name"),nullable(x,"campaign_ref"),x.optLong("impressions"),x.optLong("clicks"),nullable(x,"starts_at"),nullable(x,"ends_at"))}
    }
    suspend fun saveAd(token:String,id:String?,title:String,type:String,placement:String,priority:Int,status:String,mediaUrl:String?,mediaType:String?,targetUrl:String?,advertiserName:String?=null,sourceType:String="first_party",providerName:String?=null,campaignRef:String?=null,startsAt:String?=null,endsAt:String?=null)=withContext(Dispatchers.IO){
        val b=JSONObject().put("title",title).put("type",type).put("placement",placement).put("priority",priority).put("status",status)
            .put("media_url",mediaUrl).put("media_type",if(mediaUrl.isNullOrBlank())JSONObject.NULL else mediaType)
            .put("target_url",targetUrl).put("advertiser_name",advertiserName).put("source_type",sourceType).put("provider_name",providerName).put("campaign_ref",campaignRef).put("starts_at",startsAt).put("ends_at",endsAt)
        request(if(id==null)"/api/admin/ads" else "/api/admin/ads/$id",if(id==null)"POST" else "PUT",token,b)
    }
    suspend fun uploadMedia(token:String,context:Context,uri:Uri):Pair<String,String> = withContext(Dispatchers.IO){
        require(token.startsWith("sd_at_")){"انتهت جلسة الإدارة."}
        val contentType=context.contentResolver.getType(uri)?.lowercase()?:throw IllegalArgumentException("نوع الملف غير معروف.")
        require(contentType in setOf("image/jpeg","image/png","image/webp","image/gif","video/mp4","video/webm")){"اختر صورة أو فيديو بصيغة مدعومة."}
        val bytes=context.contentResolver.openInputStream(uri)?.use{it.readBytes()}?:throw IllegalArgumentException("تعذر قراءة الملف.")
        require(bytes.isNotEmpty()&&bytes.size<=20*1024*1024){"الحد الأقصى لحجم الملف 20 ميجابايت."}
        val origin=baseUrl.trim().trimEnd('/')
        require(origin.startsWith("https://",ignoreCase=true))
        val c=(URL(origin+"/api/admin/media/upload").openConnection() as HttpURLConnection).apply{
            requestMethod="POST";doOutput=true;setFixedLengthStreamingMode(bytes.size);connectTimeout=15000;readTimeout=45000
            setRequestProperty("Accept","application/json")
            setRequestProperty("Content-Type",contentType)
            setRequestProperty("Authorization","Bearer $token")
            setRequestProperty("Origin",BuildConfig.ADMIN_DASHBOARD_ORIGIN)
            useCaches=false
        }
        try{
            c.outputStream.use{it.write(bytes)}
            val status=c.responseCode
            val stream=if(status in 200..299)c.inputStream else c.errorStream
            val response=stream?.let{BufferedReader(InputStreamReader(it,Charsets.UTF_8)).use{reader->reader.readText()}}.orEmpty()
            if(status !in 200..299)throw AdminApiException(status, runCatching { JSONObject(response).optString("error").takeIf { it.isNotBlank() } }.getOrNull())
            val json=JSONObject(response)
            json.getString("media_url") to json.getString("media_type")
        }finally{c.disconnect()}
    }

    suspend fun archiveAd(token:String,id:String)=withContext(Dispatchers.IO){request("/api/admin/ads/$id","DELETE",token,null)}
    suspend fun listUsers(token:String)=withContext(Dispatchers.IO){
        val a=get("/api/admin/users",token).optJSONArray("users")?:JSONArray()
        (0 until a.length()).map{val x=a.getJSONObject(it);AppUser(x.optString("user_id"),nullable(x,"email"),x.optString("display_name"),x.optString("status"),x.optString("created_at"),nullable(x,"last_seen_at"))}
    }
    suspend fun setUserStatus(token:String,id:String,status:String)=withContext(Dispatchers.IO){request("/api/admin/users/$id","PATCH",token,JSONObject().put("status",status))}
    suspend fun listNotifications(token:String)=withContext(Dispatchers.IO){
        val a=get("/api/admin/notifications",token).optJSONArray("notifications")?:JSONArray()
        (0 until a.length()).map{val x=a.getJSONObject(it);Notice(x.optString("notification_id"),x.optString("title"),x.optString("body"),x.optString("audience"),x.optString("status"),nullable(x,"scheduled_at"),nullable(x,"sent_at"))}
    }
    suspend fun createNotification(token:String,title:String,body:String,scheduledAt:String?=null)=withContext(Dispatchers.IO){
        request("/api/admin/notifications","POST",token,JSONObject().put("title",title).put("body",body).put("audience","all").put("scheduled_at",scheduledAt))
    }
    suspend fun setNotificationStatus(token:String,id:String,status:String)=withContext(Dispatchers.IO){request("/api/admin/notifications/$id","PATCH",token,JSONObject().put("status",status))}
    suspend fun listReleases(token:String)=withContext(Dispatchers.IO){
        val a=get("/api/admin/releases",token).optJSONArray("releases")?:JSONArray()
        (0 until a.length()).map{val x=a.getJSONObject(it);Release(x.optString("release_id"),x.optString("application_id"),x.optString("version_name"),x.optInt("version_code"),x.optString("apk_url"),x.optString("sha256"),x.optString("release_notes"),x.optString("status"))}
    }
    suspend fun createRelease(token:String,app:String,version:String,code:Int,url:String,sha:String,notes:String)=withContext(Dispatchers.IO){
        request("/api/admin/releases","POST",token,JSONObject().put("application_id",app).put("version_name",version).put("version_code",code).put("apk_url",url).put("sha256",sha).put("release_notes",notes))
    }
    suspend fun setReleaseStatus(token:String,id:String,status:String)=withContext(Dispatchers.IO){request("/api/admin/releases/$id","PATCH",token,JSONObject().put("status",status))}
    suspend fun getSettings(token:String)=withContext(Dispatchers.IO){
        val o=get("/api/admin/settings",token).getJSONObject("settings")
        Settings(o.optString("maintenance_mode","false")=="true",o.optString("maintenance_message",""),o.optString("ads_enabled","true")=="true",o.optString("allow_registration","true")=="true",o.optString("force_update","false")=="true")
    }
    suspend fun saveSettings(token:String,s:Settings)=withContext(Dispatchers.IO){
        request("/api/admin/settings","PUT",token,JSONObject().put("maintenance_mode",s.maintenanceMode).put("maintenance_message",s.maintenanceMessage).put("ads_enabled",s.adsEnabled).put("allow_registration",s.allowRegistration).put("force_update",s.forceUpdate))
    }
    suspend fun listServices(token:String):List<Service> = withContext(Dispatchers.IO){
        val rows=get("/api/admin/services",token).optJSONArray("services")?:return@withContext emptyList()
        (0 until rows.length()).map{val x=rows.getJSONObject(it);Service(x.optString("service_id"),x.optString("service_name"),x.optString("service_kind"),x.optString("status"),nullable(x,"repository"),nullable(x,"public_url"))}
    }
    suspend fun listDeployments(token:String,limit:Int=50):List<Deployment> = withContext(Dispatchers.IO){
        require(limit in 1..50)
        val rows=get("/api/admin/deployments?limit=$limit",token).optJSONArray("deployments")?:return@withContext emptyList()
        (0 until rows.length()).map{val x=rows.getJSONObject(it);Deployment(x.optString("deployment_id"),x.optString("service_name"),x.optString("status"),nullable(x,"source_revision"),nullable(x,"started_at"),x.optString("created_at"))}
    }

    private fun nullable(o:JSONObject,key:String):String?=o.optString(key).takeUnless{it.isBlank()||it=="null"}
    private fun get(path:String,token:String)=request(path,"GET",token,null)
    private fun request(path:String,method:String,token:String,body:JSONObject?):JSONObject{
        require(token.startsWith("sd_at_")){"انتهت جلسة الإدارة. سجّل الدخول مرة أخرى."}
        val origin=baseUrl.trim().trimEnd('/')
        require(origin.startsWith("https://",ignoreCase=true)){"عنوان السيرفر الآمن غير مضبوط."}
        val parsed=URL(origin);require(parsed.userInfo==null&&parsed.query==null&&parsed.ref==null)
        require(path.startsWith("/")&&!path.contains(".."))
        val c=(URL(origin+path).openConnection() as HttpURLConnection).apply{
            requestMethod=method;connectTimeout=10000;readTimeout=20000
            setRequestProperty("Accept","application/json")
            setRequestProperty("Authorization","Bearer $token")
            if(body!=null){doOutput=true;setRequestProperty("Content-Type","application/json; charset=utf-8")}
            useCaches=false
        }
        try{
            if(body!=null)OutputStreamWriter(c.outputStream,Charsets.UTF_8).use{it.write(body.toString())}
            val status=c.responseCode
            val stream=if(status in 200..299)c.inputStream else c.errorStream
            val response=stream?.let{BufferedReader(InputStreamReader(it,Charsets.UTF_8)).use{reader->reader.readText()}}.orEmpty()
            if(status !in 200..299)throw AdminApiException(status, runCatching { JSONObject(response).optString("error").takeIf { it.isNotBlank() } }.getOrNull())
            return if(response.isBlank())JSONObject().put("status","ok") else JSONObject(response)
        }finally{c.disconnect()}
    }
}
