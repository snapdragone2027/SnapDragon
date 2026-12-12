package com.snapdragon.customer.remote

import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import kotlinx.coroutines.launch

@Composable
fun RemoteInterstitialGate(
    placement:AdPlacement,
    enabled:Boolean,
    onContinue:()->Unit,
    onCancel:()->Unit
) {
    var campaign by remember(placement,enabled) { mutableStateOf<AdCampaign?>(null) }
    var resolved by remember(placement,enabled) { mutableStateOf(false) }
    LaunchedEffect(placement,enabled) {
        if(!enabled) {
            resolved=true
            onContinue()
        } else {
            val found=runCatching { SnapDragonApi.ads(placement.wireId) }.getOrDefault(emptyList()).firstOrNull()
            campaign=found
            if(found==null) onContinue()
            else runCatching { SnapDragonApi.impression(found.id) }
            resolved=true
        }
    }
    val ad=campaign
    if(resolved && ad!=null) {
        AlertDialog(
            onDismissRequest=onCancel,
            title={Text(ad.title,fontWeight=FontWeight.Bold)},
            text={Text(ad.message.orEmpty().ifBlank { "Sponsored by SnapDragon." },color=Color.LightGray)},
            confirmButton={TextButton(onClick=onContinue){Text("Continue download")}},
            dismissButton={TextButton(onClick=onCancel){Text("Cancel")}}
        )
    }
}
