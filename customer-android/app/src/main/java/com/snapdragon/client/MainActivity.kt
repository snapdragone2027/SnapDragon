package com.snapdragon.client

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch
import org.json.JSONObject

class MainActivity:ComponentActivity(){
    override fun onCreate(savedInstanceState:Bundle?){super.onCreate(savedInstanceState);setContent{
        MaterialTheme {
            val context= LocalContext.current
            val vault=remember{ClientVault(context)}
            val api=remember{ClientApi()}
            val scope= rememberCoroutineScope()
            var token by remember{mutableStateOf(vault.get("session_token").orEmpty())}
            var name by remember{mutableStateOf(vault.get("session_name").orEmpty())}
            var email by remember{mutableStateOf(vault.get("session_email").orEmpty())}
            var feed by remember{mutableStateOf<ClientFeed?>(null)}
            var emailInput by remember{mutableStateOf(email)}
            var nameInput by remember{mutableStateOf(name)}
            var code by remember{mutableStateOf("")}
            var codeSent by remember{mutableStateOf(false)}
            var busy by remember{mutableStateOf(false)}
            var message by remember{mutableStateOf<String?>(null)}
            LaunchedEffect(token){
                if(token.isNotBlank()) try {
                    api.registerDevice(token,vault.deviceKey())
                    feed=api.feed(token)
                } catch(e:Exception){vault.clearSession();token="";feed=null;message=e.message}
            }
            Surface(Modifier.fillMaxSize(),color=MaterialTheme.colorScheme.background){
                Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(20.dp)) {
                    Text("SnapDragon",style=MaterialTheme.typography.headlineMedium,fontWeight=FontWeight.Bold)
                    Text("منصة العميل",color=MaterialTheme.colorScheme.secondary)
                    if(token.isBlank()){
                        Text("تسجيل الدخول بالبريد الإلكتروني",style=MaterialTheme.typography.titleLarge,modifier=Modifier.padding(top=24.dp))
                        OutlinedTextField(nameInput,{nameInput=it},label={Text("الاسم")},modifier=Modifier.fillMaxWidth())
                        OutlinedTextField(emailInput,{emailInput=it},label={Text("Gmail أو البريد الإلكتروني")},modifier=Modifier.fillMaxWidth().padding(top=8.dp))
                        if(!codeSent){
                            Button(enabled=!busy&&emailInput.contains("@"),onClick={
                                busy=true;message=null
                                scope.launch{try{api.requestCode(emailInput,nameInput);codeSent=true;message="تم إرسال رمز تحقق إذا كان البريد صالحاً."}catch(e:Exception){message=e.message}finally{busy=false}}
                            },modifier=Modifier.fillMaxWidth().padding(top=12.dp)){Text(if(busy)"جارٍ الإرسال…" else "إرسال رمز التحقق")}
                        }else{
                            OutlinedTextField(code,{code=it.filter(Char::isDigit).take(6)},label={Text("رمز التحقق المكوّن من 6 أرقام")},modifier=Modifier.fillMaxWidth().padding(top=8.dp))
                            Button(enabled=!busy&&code.length==6,onClick={
                                busy=true;message=null
                                scope.launch{try{val session=api.verifyCode(emailInput,code);vault.put("session_token",session.token);vault.put("session_name",session.displayName);vault.put("session_email",session.email);token=session.token;name=session.displayName;email=session.email;codeSent=false;code=""}catch(e:Exception){message=e.message}finally{busy=false}}
                            },modifier=Modifier.fillMaxWidth().padding(top=12.dp)){Text(if(busy)"جارٍ التحقق…" else "تأكيد وتسجيل الدخول")}
                            TextButton(onClick={codeSent=false;code=""}){Text("تغيير البريد")}
                        }
                    }else{
                        Text("مرحباً، $name",style=MaterialTheme.typography.titleLarge,modifier=Modifier.padding(top=18.dp))
                        Text(email,color=MaterialTheme.colorScheme.secondary)
                        Button(onClick={scope.launch{busy=true;try{api.logout(token)}catch(_:Exception){};vault.clearSession();token="";feed=null;busy=false}},enabled=!busy,modifier=Modifier.padding(top=8.dp)){Text("تسجيل الخروج")}
                        feed?.let { data ->
                            // SnapDragon-owned home placement. It stays invisible until
                            // an approved provider renderer and owner config are supplied.
                            AdPlacementHost(config=data.adConfig,placement=AdPlacement.HOME)
                            Text("الإعلانات",style=MaterialTheme.typography.titleLarge,fontWeight=FontWeight.Bold,modifier=Modifier.padding(top=20.dp))
                            if(data.ads.isEmpty())Text("لا توجد إعلانات حالياً.")
                            data.ads.forEach{item->InfoCard(item.optString("title"),item.optString("message"),item.optString("placement"))}
                            Text("الإشعارات",style=MaterialTheme.typography.titleLarge,fontWeight=FontWeight.Bold,modifier=Modifier.padding(top=20.dp))
                            if(data.notifications.isEmpty())Text("لا توجد إشعارات حالياً.")
                            data.notifications.forEach{item->
                                InfoCard(item.optString("title"),item.optString("body"),if(item.optInt("is_read")==1)"مقروء" else "جديد")
                                if(item.optInt("is_read")!=1)TextButton(onClick={scope.launch{try{api.markRead(token,item.optString("notification_id"));feed=api.feed(token)}catch(e:Exception){message=e.message}}}){Text("تحديد كمقروء")}
                            }
                            data.release?.let{r->Text("آخر إصدار: "+r.optString("version_name")+" ("+r.optInt("version_code")+")",style=MaterialTheme.typography.bodyLarge,modifier=Modifier.padding(top=20.dp));Text(r.optString("release_notes"))}
                        }
                        Button(onClick={scope.launch{busy=true;try{feed=api.feed(token)}catch(e:Exception){message=e.message}finally{busy=false}}},enabled=!busy,modifier=Modifier.fillMaxWidth().padding(top=12.dp)){Text("تحديث المحتوى")}
                    }
                    message?.let{Text(it,color=MaterialTheme.colorScheme.error,modifier=Modifier.padding(top=12.dp))}
                }
            }
        }
    }}
}
@Composable private fun InfoCard(title:String,body:String,meta:String){
    Card(Modifier.fillMaxWidth().padding(vertical=5.dp)){
        Column(Modifier.padding(14.dp)){
            Text(title,fontWeight=FontWeight.Bold)
            if(body.isNotBlank())Text(body,modifier=Modifier.padding(top=4.dp))
            Text(meta,color=MaterialTheme.colorScheme.secondary,style=MaterialTheme.typography.labelSmall,modifier=Modifier.padding(top=5.dp))
        }
    }
}
