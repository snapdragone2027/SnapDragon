package com.snapdragon.customer.remote

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import coil.compose.AsyncImage
import kotlinx.coroutines.launch

@Composable
fun RemoteAdSlot(placement:AdPlacement,enabled:Boolean=true) {
    var campaign by remember(placement,enabled) { mutableStateOf<AdCampaign?>(null) }
    val context= LocalContext.current
    val scope= rememberCoroutineScope()
    LaunchedEffect(placement,enabled) {
        campaign=null
        if(enabled) {
            val result=runCatching { SnapDragonApi.ads(placement.wireId) }.getOrDefault(emptyList())
            campaign=result.firstOrNull()
            campaign?.let { runCatching { SnapDragonApi.impression(it.id) } }
        }
    }
    val ad=campaign ?: return
    Card(modifier=Modifier.fillMaxWidth().padding(vertical=6.dp).clickable {
        scope.launch {
            runCatching { SnapDragonApi.click(ad.id) }
            ad.targetUrl?.let { url -> runCatching {
                context.startActivity(Intent(Intent.ACTION_VIEW,Uri.parse(url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            } }
        }
    },colors=CardDefaults.cardColors(containerColor=Color(0xFF252832))) {
        Row(Modifier.fillMaxWidth().padding(12.dp)) {
            if(ad.mediaType=="image" && ad.mediaUrl!=null) {
                AsyncImage(model=ad.mediaUrl,contentDescription=ad.title,modifier=Modifier.size(76.dp))
                Spacer(Modifier.width(12.dp))
            }
            Column(Modifier.weight(1f)) {
                Text(ad.title,color=Color.White,style=MaterialTheme.typography.titleSmall)
                ad.message?.let { Text(it,color=Color.LightGray,style=MaterialTheme.typography.bodySmall) }
                Text("Sponsored · SnapDragon",color=Color(0xFFB0B5C2),style=MaterialTheme.typography.labelSmall)
            }
        }
    }
}
