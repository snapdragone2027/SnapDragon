package com.snapdragon.customer.remote

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.util.concurrent.TimeUnit

data class AdCampaign(
    val id:String,val title:String,val message:String?,val placement:String,
    val targetUrl:String?,val mediaUrl:String?,val mediaType:String?,val type:String,
    val widthDp:Int,val heightDp:Int
)
data class AppRemoteConfig(
    val maintenanceMode:Boolean=false,val maintenanceMessage:String="",
    val adsEnabled:Boolean=true,val forceUpdate:Boolean=false,val configVersion:String="1"
)
data class RemoteRelease(val version:String,val apkUrl:String,val notes:String,val sha256:String?)
data class RemoteNotification(val id:String,val title:String,val body:String,val createdAt:String)

object SnapDragonApi {
    const val BASE_URL="https://snapdragon-cloud-platform-2026.bbtt77290.workers.dev"
    private val client=OkHttpClient.Builder()
        .connectTimeout(12,TimeUnit.SECONDS).readTimeout(18,TimeUnit.SECONDS)
        .callTimeout(22,TimeUnit.SECONDS).build()

    suspend fun config():AppRemoteConfig=withContext(Dispatchers.IO) {
        val json=get("$BASE_URL/api/app/config")
        val settings=json.optJSONObject("settings")?:JSONObject()
        AppRemoteConfig(settings.optBoolean("maintenance_mode",false),
            settings.optString("maintenance_message"),settings.optBoolean("ads_enabled",true),
            settings.optBoolean("force_update",false),json.optString("config_version","1"))
    }

    suspend fun ads(placement:String): List<AdCampaign> = withContext(Dispatchers.IO) {
        val json=get("$BASE_URL/api/app/ads?placement=$placement")
        val array=json.optJSONArray("ads")?:return@withContext emptyList()
        (0 until array.length()).mapNotNull { i ->
            val item=array.optJSONObject(i)?:return@mapNotNull null
            AdCampaign(item.optString("id"),item.optString("title"),item.optString("message").takeIf(String::isNotBlank),
                item.optString("placement"),item.optString("target_url").takeIf(String::isNotBlank),
                item.optString("media_url").takeIf(String::isNotBlank),item.optString("media_type").takeIf(String::isNotBlank),
                item.optString("type","native"),item.optInt("width_dp"),item.optInt("height_dp"))
        }
    }

    suspend fun release():RemoteRelease = withContext(Dispatchers.IO) {
        val json=get("$BASE_URL/api/app/release")
        RemoteRelease(json.optString("version"),json.optString("apk_url"),json.optString("notes"),
            json.optString("sha256").takeIf(String::isNotBlank))
    }

    suspend fun notifications(): List<RemoteNotification> = withContext(Dispatchers.IO) {
        val json=get("$BASE_URL/api/app/notifications")
        val items=json.optJSONArray("notifications")?:return@withContext emptyList()
        (0 until items.length()).mapNotNull { i ->
            val item=items.optJSONObject(i)?:return@mapNotNull null
            RemoteNotification(item.optString("id"),item.optString("title"),item.optString("body"),item.optString("created_at"))
        }
    }

    suspend fun impression(id:String) { event(id,"impression") }
    suspend fun click(id:String) { event(id,"click") }

    private suspend fun event(id:String,type:String)=withContext(Dispatchers.IO) {
        val request=Request.Builder().url("$BASE_URL/api/app/ads/$id/$type")
            .post(ByteArray(0).toRequestBody("application/json".toMediaType())).build()
        client.newCall(request).execute().use { }
    }

    private fun get(url:String):JSONObject {
        val request=Request.Builder().url(url).header("Accept","application/json")
            .header("User-Agent","SnapDragon/1.0 Android").get().build()
        client.newCall(request).execute().use { response ->
            if(!response.isSuccessful) error("SnapDragon API HTTP ${response.code}")
            return JSONObject(response.body?.string().orEmpty())
        }
    }
}
