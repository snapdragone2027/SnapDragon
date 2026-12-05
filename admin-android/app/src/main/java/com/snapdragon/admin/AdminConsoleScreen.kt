package com.snapdragon.admin

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.Image
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.snapdragon.admin.network.AdminAuditApi
import com.snapdragon.admin.network.AdminControlApi
import kotlinx.coroutines.launch

@Composable
fun AdminConsoleScreen(sessionId:String,accessToken:String,recoveryCodes:List<String>,onLogout:suspend()->Unit){
    val context=LocalContext.current
    var darkMode by remember{mutableStateOf(context.getSharedPreferences("admin_ui",0).getBoolean("dark_mode",false))}
    val pageBackground=if(darkMode) Color(0xFF0B1220) else Color(0xFFF4F6FA)
    val cardBackground=if(darkMode) Color(0xFF172338) else Color.White
    val headerBackground=Color(0xFF172338)
    val api=remember{AdminControlApi()}
    val scope=rememberCoroutineScope()
    var section by remember{mutableStateOf("home")}
    var moreSection by remember{mutableStateOf("more")}
    var moreMenuExpanded by remember{mutableStateOf(false)}
    var busy by remember{mutableStateOf(false)}
    var error by remember{mutableStateOf<String?>(null)}
    var info by remember{mutableStateOf<String?>(null)}
    var overview by remember{mutableStateOf<AdminControlApi.Overview?>(null)}
    var ads by remember{mutableStateOf(emptyList<AdminControlApi.Ad>())}
    var users by remember{mutableStateOf(emptyList<AdminControlApi.AppUser>())}
    var notices by remember{mutableStateOf(emptyList<AdminControlApi.Notice>())}
    var releases by remember{mutableStateOf(emptyList<AdminControlApi.Release>())}
    var settings by remember{mutableStateOf(AdminControlApi.Settings(false,"",true,true,false))}
    var services by remember{mutableStateOf(emptyList<AdminControlApi.Service>())}
    var deployments by remember{mutableStateOf(emptyList<AdminControlApi.Deployment>())}
    var audit by remember{mutableStateOf(emptyList<AdminAuditApi.AuditEvent>())}
    var admins by remember{mutableStateOf(emptyList<AdminControlApi.AdminAccount>())}
    var showAdminInvite by remember{mutableStateOf(false)}
    var adminInviteEmail by remember{mutableStateOf("")}
    var adminInviteToken by remember{mutableStateOf<String?>(null)}
    val clipboard = LocalClipboardManager.current
    var showAd by remember{mutableStateOf(false)}
    var deleteAdPending by remember{mutableStateOf<AdminControlApi.Ad?>(null)}
    var deleteNoticePending by remember{mutableStateOf<AdminControlApi.Notice?>(null)}
    var adId by remember{mutableStateOf<String?>(null)}
    var adTitle by remember{mutableStateOf("")}
    var adType by remember{mutableStateOf("banner")}
    var adPlacement by remember{mutableStateOf("my_files_banner")}
    var placementMenuExpanded by remember{mutableStateOf(false)}
    var adTypeMenuExpanded by remember{mutableStateOf(false)}
    var adStatusMenuExpanded by remember{mutableStateOf(false)}
    var showAdAdvanced by remember{mutableStateOf(false)}
    val supportedAdPlacements=listOf(
        "my_files_banner","browser_banner","download_start","download_complete","choose_format","splash_launch",
        "youtube_details_top_banner","banner_video_info","interstitial_launch","phone_boost_interstitial",
        "clean_interstitial","battery_saver_interstitial","play_list","search_video_result","youtube_feedstream",
        "youtube_details_banner","my_file_task","download_outside_reward","audio_preview","batch_download_reward",
        "start_download_interstitial","hot_splash"
    )
    fun placementFormat(placement:String):String = when(placement) {
        "interstitial_launch","phone_boost_interstitial","clean_interstitial","battery_saver_interstitial",
        "start_download_interstitial","hot_splash","download_start","download_complete","splash_launch" -> "interstitial"
        "download_outside_reward","audio_preview","batch_download_reward","choose_format" -> "video"
        "banner_video_info","play_list","browser_banner","search_video_result","youtube_feedstream",
        "youtube_details_top_banner","youtube_details_banner","my_file_task","my_files_banner" -> "native"
        else -> "banner"
    }
    fun placementLabel(placement:String):String = when(placement) {
        "my_files_banner" -> "بانر ملفاتي"
        "browser_banner" -> "بانر المتصفح"
        "download_start" -> "عند بدء التنزيل"
        "download_complete" -> "بعد اكتمال التنزيل"
        "choose_format" -> "فيديو مكافأة اختيار الجودة"
        "splash_launch","hot_splash","interstitial_launch" -> "إعلان شاشة البداية"
        "youtube_details_top_banner" -> "أعلى تفاصيل يوتيوب"
        "banner_video_info" -> "بانر معلومات الفيديو"
        "phone_boost_interstitial" -> "إعلان تسريع الهاتف"
        "clean_interstitial" -> "إعلان التنظيف"
        "battery_saver_interstitial" -> "إعلان توفير البطارية"
        "play_list" -> "قائمة التشغيل"
        "search_video_result" -> "نتائج البحث"
        "youtube_feedstream" -> "موجز يوتيوب"
        "youtube_details_banner" -> "إعلانات تفاصيل يوتيوب"
        "my_file_task" -> "مهام ملفاتي"
        "download_outside_reward" -> "مكافأة خارج التنزيل"
        "audio_preview" -> "معاينة صوتية"
        "batch_download_reward" -> "مكافأة التنزيل الجماعي"
        "start_download_interstitial" -> "إعلان قبل بدء التنزيل"
        else -> placement
    }
    var adWidthDp by remember{mutableStateOf("0")}
    var adHeightDp by remember{mutableStateOf("0")}
    var adCloseDelay by remember{mutableStateOf("0")}
    var adPriority by remember{mutableStateOf("0")}
    var adStatus by remember{mutableStateOf("draft")}
    var adMedia by remember{mutableStateOf("")}
    var adMediaType by remember{mutableStateOf("image")}
    var adTarget by remember{mutableStateOf("")}
    var adAdvertiser by remember{mutableStateOf("")}
    var adCampaignRef by remember{mutableStateOf("")}
    var adStartsAt by remember{mutableStateOf("")}
    var adEndsAt by remember{mutableStateOf("")}
    var showNotice by remember{mutableStateOf(false)}
    var noticeTitle by remember{mutableStateOf("")}
    var noticeBody by remember{mutableStateOf("")}
    var noticeScheduledAt by remember{mutableStateOf("")}
    var noticeSearch by remember{mutableStateOf("")}
    var noticeStatusFilter by remember{mutableStateOf("all")}
    var noticeFilterMenuExpanded by remember{mutableStateOf(false)}
    var showRelease by remember{mutableStateOf(false)}
    var releaseApp by remember{mutableStateOf("com.snapdragon.customer")}
    var releaseVersion by remember{mutableStateOf("")}
    var releaseCode by remember{mutableStateOf("")}
    var releaseUrl by remember{mutableStateOf("")}
    var releaseSha by remember{mutableStateOf("")}
    var releaseNotes by remember{mutableStateOf("")}


    val filteredNotices = notices.filter { notice ->
        val matchesSearch = noticeSearch.isBlank() || notice.title.contains(noticeSearch, ignoreCase=true) || notice.body.contains(noticeSearch, ignoreCase=true)
        val matchesStatus = noticeStatusFilter == "all" || notice.status == noticeStatusFilter
        matchesSearch && matchesStatus
    }
    fun load(target:String=section){
        busy=true;error=null;info=null
        scope.launch{
            try{
                when(target){
                    "home"->overview=api.overview(accessToken)
                    "ads"->ads=api.listAds(accessToken)
                    "users"->users=api.listUsers(accessToken)
                    "notices"->notices=api.listNotifications(accessToken)
                    "releases"->releases=api.listReleases(accessToken)
                    "settings"->settings=api.getSettings(accessToken)
                    "services"->services=api.listServices(accessToken)
                    "deployments"->deployments=api.listDeployments(accessToken)
                    "audit"->{val p=AdminAuditApi().listEvents(accessToken,50,null);audit=p.events}
                    "admins"->admins=api.listAdmins(accessToken)
                    "all"->{overview=api.overview(accessToken);ads=api.listAds(accessToken);users=api.listUsers(accessToken);notices=api.listNotifications(accessToken);releases=api.listReleases(accessToken);settings=api.getSettings(accessToken)}
                }
            }catch(e:Exception){error=e.message?: "تعذر الاتصال بالسيرفر."}
            finally{busy=false}
        }
    }
    fun editAd(a:AdminControlApi.Ad?){
        adId=a?.id;adTitle=a?.title.orEmpty();adType=a?.type?:"banner";adPlacement=a?.placement?.takeIf{it.matches(Regex("[a-z0-9_-]{1,40}"))}?: "my_files_banner"
        adPriority=(a?.priority?:0).toString();adStatus=a?.status?:"draft";adMedia=a?.mediaUrl.orEmpty()
        adWidthDp=(a?.widthDp?:0).toString();adHeightDp=(a?.heightDp?:0).toString();adCloseDelay=(a?.closeDelaySeconds?:0).toString()
        adMediaType=a?.mediaType?:"image";adTarget=a?.targetUrl.orEmpty();adAdvertiser=a?.advertiserName.orEmpty()
        adCampaignRef=a?.campaignRef.orEmpty()
        adStartsAt=a?.startsAt.orEmpty();adEndsAt=a?.endsAt.orEmpty();showAdAdvanced=(a?.sourceType?:"first_party")!="first_party"||!a?.providerName.isNullOrBlank()||!a?.campaignRef.isNullOrBlank()||!a?.startsAt.isNullOrBlank()||!a?.endsAt.isNullOrBlank();showAd=true
    }
    LaunchedEffect(Unit){load("all")}
    MaterialTheme(colorScheme=if(darkMode) darkColorScheme(primary=Color(0xFFD7B46A),secondary=Color(0xFF9FB1C9),background=Color(0xFF0B1220),surface=Color(0xFF172338),surfaceVariant=Color(0xFF22324A),onBackground=Color(0xFFF4F6FA),onSurface=Color(0xFFF4F6FA),onSurfaceVariant=Color(0xFFB8C4D5)) else lightColorScheme(primary=Color(0xFFB88B3A),secondary=Color(0xFF536782),background=Color(0xFFF4F6FA),surface=Color.White,surfaceVariant=Color(0xFFE9EEF5),onBackground=Color(0xFF182438),onSurface=Color(0xFF182438),onSurfaceVariant=Color(0xFF52627A))) {
    Scaffold(
        containerColor=MaterialTheme.colorScheme.background,
        bottomBar={NavigationBar(containerColor=if(darkMode) Color(0xFF111C2D) else Color.White,contentColor=if(darkMode) Color.White else Color(0xFF211A12)){
            listOf("home" to "الرئيسية","ads" to "الإعلانات","users" to "المستخدمون","notices" to "الرسائل","more" to "الإدارة").forEach{item->
                NavigationBarItem(selected=section==item.first,onClick={section=item.first;load(item.first)},icon={Icon(painter=painterResource(id=when(item.first){"home"->R.drawable.ic_nav_home;"ads"->R.drawable.ic_nav_ads;"users"->R.drawable.ic_nav_users;"notices"->R.drawable.ic_nav_notices;else->R.drawable.ic_nav_more}),contentDescription=item.second)},label={Text(item.second)})
            }
        }}
    ){padding->
        Column(Modifier.fillMaxSize().background(pageBackground).padding(padding).verticalScroll(rememberScrollState()).padding(16.dp),verticalArrangement=Arrangement.spacedBy(12.dp)){
            Card(Modifier.fillMaxWidth(), shape=androidx.compose.foundation.shape.RoundedCornerShape(26.dp), colors=CardDefaults.cardColors(containerColor=cardBackground), elevation=CardDefaults.cardElevation(defaultElevation=6.dp)) {
                Row(Modifier.fillMaxWidth().background(headerBackground).padding(20.dp), horizontalArrangement=Arrangement.SpaceBetween) {
                    Column(Modifier.weight(1f)) {
                        Row(verticalAlignment=androidx.compose.ui.Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(10.dp)){Image(painter=painterResource(R.drawable.ic_snapdragon_mark),contentDescription="SnapDragon",modifier=Modifier.size(42.dp));Text("SnapDragon",style=MaterialTheme.typography.headlineSmall,fontWeight=FontWeight.Black,color=Color.White)}
                        Text("ADMIN CONTROL CENTER",style=MaterialTheme.typography.labelSmall,color=Color(0xFFD7B46A),fontWeight=FontWeight.Bold)
                        Text("مركز التحكم • جلسة " + sessionId.take(8),style=MaterialTheme.typography.bodySmall,color=Color(0xFFD1D9E5))
                    }
                    Row(verticalAlignment=androidx.compose.ui.Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(4.dp)){
                        TextButton(onClick={load(if(section=="more")moreSection else section)}){Row(verticalAlignment=androidx.compose.ui.Alignment.CenterVertically){Icon(painter=painterResource(R.drawable.ic_nav_refresh),contentDescription=null);Text("تحديث")}}
                        Box {
                            TextButton(onClick={moreMenuExpanded=true}){Text("المزيد  ⋮",fontWeight=FontWeight.Bold)}
                            DropdownMenu(expanded=moreMenuExpanded,onDismissRequest={moreMenuExpanded=false}) {
                                DropdownMenuItem(text={Text(if(darkMode) "إيقاف الوضع الداكن" else "تفعيل الوضع الداكن")},onClick={darkMode=!darkMode;context.getSharedPreferences("admin_ui",0).edit().putBoolean("dark_mode",darkMode).apply();moreMenuExpanded=false})
                                listOf("admins" to "حسابات الأدمن","releases" to "إصدارات APK","settings" to "إعدادات التطبيق","audit" to "سجل النشاط","services" to "الخدمات","deployments" to "عمليات النشر").forEach { entry ->
                                    DropdownMenuItem(text={Text(entry.second)},onClick={moreMenuExpanded=false;section="more";moreSection=entry.first;load(entry.first)})
                                }
                                Divider()
                                DropdownMenuItem(text={Text("تسجيل الخروج",color=MaterialTheme.colorScheme.error)},onClick={moreMenuExpanded=false;scope.launch{try{onLogout()}catch(e:Exception){error=e.message?: "تعذر إنهاء الجلسة."}}})
                            }
                        }
                    }
                }
            }
            if(recoveryCodes.isNotEmpty())Panel("رموز الاسترداد","احفظ الرموز التالية خارج الهاتف؛ لن تظهر مرة أخرى: " + recoveryCodes.joinToString(" • "))
            error?.let{Text(it,color=MaterialTheme.colorScheme.error)}
            info?.let{Text(it,color=MaterialTheme.colorScheme.primary)}
            if(busy)LinearProgressIndicator(Modifier.fillMaxWidth())
            when(section){
                "home"->{
                    Text("نظرة عامة",style=MaterialTheme.typography.titleLarge,fontWeight=FontWeight.Bold)
                    overview?.let{o->
                        Row(horizontalArrangement=Arrangement.spacedBy(8.dp)){Metric("المستخدمون",o.users.toString(),Modifier.weight(1f));Metric("النشطون",o.activeUsers.toString(),Modifier.weight(1f))}
                        Row(horizontalArrangement=Arrangement.spacedBy(8.dp)){Metric("الإعلانات",o.ads.toString(),Modifier.weight(1f));Metric("النشطة",o.activeAds.toString(),Modifier.weight(1f))}
                        Row(horizontalArrangement=Arrangement.spacedBy(8.dp)){Metric("المشاهدات",o.impressions.toString(),Modifier.weight(1f));Metric("النقرات",o.clicks.toString(),Modifier.weight(1f))}
                        Row(horizontalArrangement=Arrangement.spacedBy(8.dp)){Metric("الرسائل",o.notifications.toString(),Modifier.weight(1f));Metric("الإصدارات",o.publishedReleases.toString(),Modifier.weight(1f))}
                    }
                    Panel("الأمان","تسجيل دخول مع MFA وربط الجهاز ومفاتيح Android Keystore وجلسات قابلة للإلغاء.")
                    Panel("حالة الإدارة","الإدارة محصورة في تطبيق SnapDragon Admin. تسجيل المتصفح معطّل.")
                }
                "ads"->{
                    Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween){Text("إدارة الإعلانات",style=MaterialTheme.typography.titleLarge,fontWeight=FontWeight.Bold);Button(onClick={editAd(null)}){Row(verticalAlignment=androidx.compose.ui.Alignment.CenterVertically){Icon(painter=painterResource(R.drawable.ic_nav_add),contentDescription=null);Text("إعلان")}}}
                    Text("إحصائيات المشاهدات والنقرات لكل حملة.")
                    Panel("دليل مواضع الإعلانات — استخدم مفتاح الموضع كما هو",
                        "المواضع المدعومة في إصدار التطبيق الحالي:\\nmy_files_banner — بانر في صفحة ملفاتي.\\nbrowser_banner — بانر المتصفح.\\ndownload_start — إعلان عند بدء التنزيل.\\ndownload_complete — إعلان بعد اكتمال التنزيل.\\nchoose_format — فيديو مكافأة عند اختيار الجودة/الصيغة.\\nsplash_launch — إعلان شاشة البداية.\\n\\nاختَر الموضع من القائمة عند إنشاء الإعلان؛ لا تستخدم home_top أو أسماء قديمة. مواضع التنزيل تستخدم نوع interstitial، وموضع choose_format يستخدم video مع media_type=video. مواضع البانر تستخدم banner مع media_type=image. الوسائط تُضاف برابط HTTPS مباشر؛ التطبيق لا يرفع ملفات من الهاتف.")
                    ads.forEach{a->Card(Modifier.fillMaxWidth(),shape=androidx.compose.foundation.shape.RoundedCornerShape(18.dp),colors=CardDefaults.cardColors(containerColor=MaterialTheme.colorScheme.surface)){Column(Modifier.padding(14.dp)){
                        Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween){Text(a.title,fontWeight=FontWeight.Bold);Status(a.status)}
                        Text(a.type+" • "+when(a.placement){"my_files_banner"->"بانر صفحة ملفاتي";"browser_banner"->"بانر المتصفح";"download_start"->"عند بدء التنزيل";"download_complete"->"بعد اكتمال التنزيل";"choose_format"->"فيديو مكافأة عند اختيار الجودة";"splash_launch"->"شاشة البداية";"youtube_details_top_banner"->"بانر تفاصيل يوتيوب";else->a.placement}+" • أولوية "+a.priority,style=MaterialTheme.typography.bodySmall)
                        Text("مشاهدات "+a.impressions+" • نقرات "+a.clicks,style=MaterialTheme.typography.bodySmall)
                        Text("المعلن: "+(a.advertiserName?:"غير محدد")+" • المصدر: "+a.sourceType+" • الشبكة: "+(a.providerName?:"—"),style=MaterialTheme.typography.bodySmall)
                        if(a.startsAt!=null||a.endsAt!=null)Text("فترة العرض: "+(a.startsAt?:"بدون بداية")+" — "+(a.endsAt?:"بدون نهاية"),style=MaterialTheme.typography.bodySmall)
                        Row(horizontalArrangement=Arrangement.spacedBy(6.dp)){
                            OutlinedButton(onClick={editAd(a)}){Text("تعديل")}
                            OutlinedButton(onClick={scope.launch{try{api.saveAd(accessToken,a.id,a.title,a.type,a.placement,a.priority,if(a.status=="active")"paused" else "active",a.mediaUrl,a.mediaType,a.targetUrl,a.advertiserName,a.sourceType,a.providerName,a.campaignRef,a.startsAt,a.endsAt,a.widthDp,a.heightDp,a.closeDelaySeconds);load("ads")}catch(e:Exception){error=e.message}}}){Text(if(a.status=="active")"إيقاف" else "تشغيل")}
                            TextButton(onClick={deleteAdPending=a}){Text("حذف",color=MaterialTheme.colorScheme.error)}
                        }
                    }}}
                    if(ads.isEmpty()&&!busy)Text("لا توجد حملات إعلانية بعد.")
                    Panel("وسائط الإعلانات","أدخل رابط HTTPS مباشر للصورة أو الفيديو من مصدر استضافة مجاني تملكه أو تثق به. لا يوجد رفع ملفات أو اعتماد على R2.")
                }
                "users"->{
                    Text("إدارة المستخدمين",style=MaterialTheme.typography.titleLarge,fontWeight=FontWeight.Bold)
                    users.forEach{u->Card(Modifier.fillMaxWidth()){Column(Modifier.padding(12.dp)){
                        Text(u.displayName,fontWeight=FontWeight.Bold);Text(u.email?:u.id,style=MaterialTheme.typography.bodySmall);Status(u.status)
                        OutlinedButton(onClick={scope.launch{try{api.setUserStatus(accessToken,u.id,if(u.status=="active")"suspended" else "active");load("users")}catch(e:Exception){error=e.message}}}){Text(if(u.status=="active")"إيقاف الحساب" else "إعادة التفعيل")}
                    }}}
                    if(users.isEmpty()&&!busy)Text("لا توجد حسابات مسجلة في قاعدة بيانات المنصة.")
                }
                "notices"->{
                    Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween){Text("الرسائل والإشعارات",style=MaterialTheme.typography.titleLarge,fontWeight=FontWeight.Bold);Button(onClick={noticeTitle="";noticeBody="";noticeScheduledAt="";showNotice=true}){Row(verticalAlignment=androidx.compose.ui.Alignment.CenterVertically){Icon(painter=painterResource(R.drawable.ic_nav_add),contentDescription=null);Text("رسالة")}}}
                    OutlinedTextField(noticeSearch,{noticeSearch=it},modifier=Modifier.fillMaxWidth(),label={Text("ابحث في الرسائل")},singleLine=true)
                    Box {
                        OutlinedButton(onClick={noticeFilterMenuExpanded=true},modifier=Modifier.fillMaxWidth()) { Text("تصفية الحالة: "+when(noticeStatusFilter){"all"->"الكل";"draft"->"مسودة";"scheduled"->"مجدول";"sent"->"مرسل";"cancelled"->"ملغي";else->noticeStatusFilter}) }
                        DropdownMenu(expanded=noticeFilterMenuExpanded,onDismissRequest={noticeFilterMenuExpanded=false}) {
                            listOf("all" to "الكل","draft" to "مسودة","scheduled" to "مجدول","sent" to "مرسل","cancelled" to "ملغي").forEach { item ->
                                DropdownMenuItem(text={Text(item.second)},onClick={noticeStatusFilter=item.first;noticeFilterMenuExpanded=false})
                            }
                        }
                    }
                    Text("عرض ${filteredNotices.size} من ${notices.size} رسالة",style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.onSurfaceVariant)
                    filteredNotices.forEach{n->Card(Modifier.fillMaxWidth()){Column(Modifier.padding(12.dp)){
                        Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween){Text(n.title,fontWeight=FontWeight.Bold);Status(n.status)}
                        Text(n.body)
                        n.scheduledAt?.let{Text("موعد النشر: "+it,style=MaterialTheme.typography.bodySmall)}
                        Row(horizontalArrangement=Arrangement.spacedBy(8.dp)){
                            if(n.status!="cancelled")TextButton(onClick={scope.launch{try{api.setNotificationStatus(accessToken,n.id,"cancelled");load("notices")}catch(e:Exception){error=e.message}}}){Text("إلغاء الإرسال")}
                            TextButton(onClick={deleteNoticePending=n}){Text("حذف",color=MaterialTheme.colorScheme.error)}
                        }
                    }}}
                    Panel("نوع الإرسال","الرسائل تُحفظ في موجز التطبيق. إشعارات Push تحتاج ربط Firebase Cloud Messaging على السيرفر.")
                }
                "more"->{
                    if(moreSection=="more") {
                        Text("إدارة المنصة",style=MaterialTheme.typography.titleLarge,fontWeight=FontWeight.Bold)
                        Text("كل أدوات التحكم في مكان واحد. اختر القسم المطلوب مباشرة.",style=MaterialTheme.typography.bodyMedium,color=MaterialTheme.colorScheme.onSurfaceVariant)
                        MoreButton("إصدارات التطبيق","إدارة نسخ APK وروابط التحديث والتحقق من SHA-256",{moreSection="releases";load("releases")})
                        MoreButton("حسابات الأدمن","دعوة مشرفين وإدارة حالة الحسابات",{moreSection="admins";load("admins")})
                        MoreButton("إعدادات التطبيق","الصيانة والإعلانات والتسجيل والتحديث الإجباري",{moreSection="settings";load("settings")})
                        MoreButton("سجل النشاط","مراجعة العمليات الإدارية ونتائجها",{moreSection="audit";load("audit")})
                        MoreButton("الخدمات","حالة الخدمات وروابط المستودعات",{moreSection="services";load("services")})
                        MoreButton("عمليات النشر","متابعة آخر عمليات النشر وحالتها",{moreSection="deployments";load("deployments")})
                    }
                    when(moreSection){
                        "releases"->{Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween){Text("إصدارات APK",fontWeight=FontWeight.Bold);Button(onClick={releaseVersion="";releaseCode="";releaseUrl="";releaseSha="";releaseNotes="";showRelease=true}){Row(verticalAlignment=androidx.compose.ui.Alignment.CenterVertically){Icon(painter=painterResource(R.drawable.ic_nav_add),contentDescription=null);Text("إصدار")}}}
                            releases.forEach{r->Card(Modifier.fillMaxWidth()){Column(Modifier.padding(12.dp)){Text(r.applicationId+" • "+r.versionName+" ("+r.versionCode+")",fontWeight=FontWeight.Bold);Status(r.status);Text(r.apkUrl,style=MaterialTheme.typography.bodySmall);Text("SHA-256: "+r.sha256,style=MaterialTheme.typography.bodySmall)
                                if(r.status!="published")TextButton(onClick={scope.launch{try{api.setReleaseStatus(accessToken,r.id,"published");load("releases")}catch(e:Exception){error=e.message}}}){Text("نشر")}
                                if(r.status!="withdrawn")TextButton(onClick={scope.launch{try{api.setReleaseStatus(accessToken,r.id,"withdrawn");load("releases")}catch(e:Exception){error=e.message}}}){Text("سحب")}
                            }}}
                        }
                        "admins"->{
                            Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween,verticalAlignment=androidx.compose.ui.Alignment.CenterVertically){
                                Text("حسابات الأدمن",fontWeight=FontWeight.Bold)
                                Button(onClick={adminInviteEmail="";showAdminInvite=true}){
                                    Row(verticalAlignment=androidx.compose.ui.Alignment.CenterVertically){
                                        Icon(painter=painterResource(R.drawable.ic_nav_add),contentDescription=null)
                                        Text("دعوة أدمن")
                                    }
                                }
                            }
                            adminInviteToken?.let{token->
                                Panel("رمز دعوة الأدمن • صالح لمدة 24 ساعة",token)
                                TextButton(onClick={clipboard.setText(AnnotatedString(token));info="تم نسخ رمز الدعوة."}){
                                    Text("نسخ رمز الدعوة")
                                }
                            }
                            admins.forEach{account->
                                Card(Modifier.fillMaxWidth(),shape=androidx.compose.foundation.shape.RoundedCornerShape(16.dp)){
                                    Column(Modifier.padding(14.dp),verticalArrangement=Arrangement.spacedBy(6.dp)){
                                        Text(account.email,fontWeight=FontWeight.Bold)
                                        Status(account.status)
                                        Text("تاريخ الإنشاء: "+account.createdAt,style=MaterialTheme.typography.bodySmall)
                                        Text("آخر دخول: "+(account.lastLoginAt?:"لم يسجل الدخول بعد"),style=MaterialTheme.typography.bodySmall)
                                        OutlinedButton(
                                            enabled=account.id.isNotBlank()&&account.status in listOf("active","suspended"),
                                            onClick={scope.launch{
                                                try{
                                                    api.setAdminStatus(accessToken,account.id,if(account.status=="active")"suspended" else "active")
                                                    load("admins")
                                                    info=if(account.status=="active")"تم تعليق حساب الأدمن وإلغاء جلساته." else "تمت إعادة تفعيل حساب الأدمن."
                                                }catch(e:Exception){error=e.message}
                                            }}
                                        ){
                                            Text(if(account.status=="active")"تعليق الحساب" else "إعادة التفعيل")
                                        }
                                    }
                                }
                            }
                            if(admins.isEmpty()&&!busy)Text("لا توجد حسابات أدمن.")
                        }
                        "settings"->{Text("إعدادات SnapDragon",fontWeight=FontWeight.Bold)
                            SettingSwitch("وضع الصيانة",settings.maintenanceMode){settings=settings.copy(maintenanceMode=it)}
                            SettingSwitch("تفعيل الإعلانات",settings.adsEnabled){settings=settings.copy(adsEnabled=it)}
                            SettingSwitch("السماح بالتسجيل",settings.allowRegistration){settings=settings.copy(allowRegistration=it)}
                            SettingSwitch("فرض التحديث",settings.forceUpdate){settings=settings.copy(forceUpdate=it)}
                            OutlinedTextField(settings.maintenanceMessage,{settings=settings.copy(maintenanceMessage=it)},Modifier.fillMaxWidth(),label={Text("رسالة الصيانة")})
                            Button(onClick={scope.launch{try{api.saveSettings(accessToken,settings);info="تم حفظ الإعدادات.";load("settings")}catch(e:Exception){error=e.message}}}){Text("حفظ الإعدادات")}
                        }
                        "audit"->{Text("سجل النشاط",fontWeight=FontWeight.Bold);audit.forEach{Panel(it.action,it.resourceType+" • "+it.outcome+" • "+it.occurredAt)}}
                        "services"->{Text("الخدمات",fontWeight=FontWeight.Bold);services.forEach{Panel(it.name,it.kind+" • "+it.status+" • "+(it.repository?:""))}}
                        "deployments"->{Text("عمليات النشر",fontWeight=FontWeight.Bold);deployments.forEach{Panel(it.serviceName,it.status+" • "+(it.startedAt?:it.createdAt))}}
                    }
                }
            }
            
        }
    }
    }
    if(showAdminInvite)AlertDialog(onDismissRequest={showAdminInvite=false},title={Text("دعوة أدمن جديد")},
        text={OutlinedTextField(adminInviteEmail,{adminInviteEmail=it},label={Text("البريد الإلكتروني للأدمن")},singleLine=true)},
        confirmButton={Button(enabled=adminInviteEmail.contains("@"),onClick={scope.launch{try{val invite=api.createAdminInvite(accessToken,adminInviteEmail);adminInviteToken=invite.token;showAdminInvite=false;load("admins");info="تم إنشاء الدعوة. أرسل الرمز إلى البريد المحدد خلال 24 ساعة."}catch(e:Exception){error=e.message}}}){Text("إنشاء الدعوة")}},
        dismissButton={TextButton(onClick={showAdminInvite=false}){Text("إلغاء")}}
    )
    deleteAdPending?.let{ad->
        AlertDialog(
            onDismissRequest={deleteAdPending=null},
            title={Text("حذف الإعلان نهائيًا؟")},
            text={Text("سيتم حذف حملة «"+ad.title+"» من قاعدة البيانات، ولن تعود ضمن قائمة الإعلانات. لا يمكن التراجع عن هذا الإجراء.")},
            confirmButton={Button(onClick={scope.launch{
                try{api.deleteAd(accessToken,ad.id);deleteAdPending=null;load("ads");info="تم حذف الإعلان نهائيًا."}
                catch(e:Exception){error=e.message}
            }}){Text("تأكيد الحذف")}},
            dismissButton={TextButton(onClick={deleteAdPending=null}){Text("رجوع")}}
        )
    }
    deleteNoticePending?.let{notice->
        AlertDialog(
            onDismissRequest={deleteNoticePending=null},
            title={Text("حذف الرسالة؟")},
            text={Text("سيتم حذف «"+notice.title+"» من موجز الرسائل وسجلها. لا يمكن التراجع عن هذا الإجراء.")},
            confirmButton={Button(onClick={scope.launch{
                try{api.deleteNotification(accessToken,notice.id);deleteNoticePending=null;load("notices");info="تم حذف الرسالة."}
                catch(e:Exception){error=e.message}
            }}){Text("تأكيد الحذف")}},
            dismissButton={TextButton(onClick={deleteNoticePending=null}){Text("رجوع")}}
        )
    }
    if(showAd)AlertDialog(onDismissRequest={showAd=false},title={Text(if(adId==null)"إضافة إعلان" else "تعديل الإعلان")},
        text={Column(Modifier.heightIn(max=480.dp).verticalScroll(rememberScrollState()),verticalArrangement=Arrangement.spacedBy(7.dp)){
            Text("اختَر نوع الإعلان أولًا، ثم حدّد مكان عرضه المتوافق معه.",style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.onSurfaceVariant)
            Column(verticalArrangement=Arrangement.spacedBy(6.dp)) {
                OutlinedButton(onClick={adTypeMenuExpanded=!adTypeMenuExpanded},modifier=Modifier.fillMaxWidth()) {
                    Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween) {
                        Text("نوع الإعلان: "+when(adType){"banner"->"بانر";"native"->"إعلان أصلي";"interstitial"->"إعلان بيني";"video"->"فيديو مكافأة";else->adType})
                        Text(if(adTypeMenuExpanded)"▲" else "⌄")
                    }
                }
                if(adTypeMenuExpanded) Column(verticalArrangement=Arrangement.spacedBy(4.dp)) {
                    listOf("banner" to "بانر","native" to "إعلان أصلي","interstitial" to "إعلان بيني","video" to "فيديو مكافأة").forEach { item ->
                        AdChoiceOption(item.second,adType==item.first) {
                            adType=item.first
                            adPlacement=when(item.first){"banner","native"->"my_files_banner";"interstitial"->"download_start";else->"choose_format"}
                            adMediaType=if(item.first=="video")"video" else "image"
                            adTypeMenuExpanded=false
                        }
                    }
                }
            }
            Column(verticalArrangement=Arrangement.spacedBy(6.dp)) {
                OutlinedButton(onClick={placementMenuExpanded=!placementMenuExpanded},modifier=Modifier.fillMaxWidth()) {
                    Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween) {
                        Text("مكان ظهور الإعلان: "+when(adPlacement){"my_files_banner"->"بانر صفحة ملفاتي";"browser_banner"->"بانر المتصفح";"download_start"->"عند بدء التنزيل";"download_complete"->"بعد اكتمال التنزيل";"splash_launch"->"شاشة البداية";"youtube_details_top_banner"->"بانر تفاصيل يوتيوب";else->"فيديو مكافأة عند اختيار الجودة"})
                        Text(if(placementMenuExpanded)"▲" else "⌄")
                    }
                }
                if(placementMenuExpanded) Column(verticalArrangement=Arrangement.spacedBy(4.dp)) {
                    supportedAdPlacements.filter { placement -> placementFormat(placement)==adType || (adType=="banner" && placementFormat(placement)=="native") || (adType=="native" && placementFormat(placement)=="native") }.forEach { placement ->
                        val label=placementLabel(placement)
                        AdChoiceOption(label,adPlacement==placement) {
                            adPlacement=placement
                            adType=placementFormat(placement)
                            adMediaType=if(adType=="video")"video" else "image"
                            placementMenuExpanded=false
                        }
                    }
                }
            }
            OutlinedTextField(adPlacement,{adPlacement=it.lowercase().filter { ch -> ch in 'a'..'z' || ch in '0'..'9' || ch=='_' || ch=='-' }.take(40)},label={Text("معرّف موضع الإعلان الداخلي")},modifier=Modifier.fillMaxWidth(),singleLine=true)
            Text("للمواضع القديمة التي لا تظهر في القائمة: اكتب معرّف الموضع الأصلي كما يمرره التطبيق. سيُستخدم هذا المعرّف لمطابقة حملة SnapDragon فقط.",style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.onSurfaceVariant)
            OutlinedTextField(adTitle,{adTitle=it},label={Text("اسم الإعلان")},modifier=Modifier.fillMaxWidth())
            Text("مقاس الإعلان (dp) — اترك 0 للقياس التلقائي",style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.onSurfaceVariant)
            Row(horizontalArrangement=Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(adWidthDp,{adWidthDp=it.filter(Char::isDigit).take(4)},label={Text("العرض")},modifier=Modifier.weight(1f),singleLine=true)
                OutlinedTextField(adHeightDp,{adHeightDp=it.filter(Char::isDigit).take(4)},label={Text("الارتفاع")},modifier=Modifier.weight(1f),singleLine=true)
            }
            if(adType=="interstitial") {
                Text("مدة منع الإغلاق قبل ظهور زر X",style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.onSurfaceVariant)
                var delayMenu by remember { mutableStateOf(false) }
                Column(verticalArrangement=Arrangement.spacedBy(6.dp)) {
                    OutlinedButton(onClick={delayMenu=!delayMenu},modifier=Modifier.fillMaxWidth()) {
                        Text("مدة الانتظار: "+if(adCloseDelay=="0")"بدون انتظار" else "$adCloseDelay ثانية")
                    }
                    if(delayMenu) Column(verticalArrangement=Arrangement.spacedBy(4.dp)) {
                        listOf(0,5,10,15,20,30).forEach { seconds ->
                            AdChoiceOption(if(seconds==0)"بدون انتظار" else "$seconds ثانية",adCloseDelay==seconds.toString()) { adCloseDelay=seconds.toString();delayMenu=false }
                        }
                    }
                }
            }
            OutlinedTextField(adMedia,{adMedia=it},label={Text(if(adMediaType=="video")"رابط الفيديو المباشر HTTPS" else "رابط الصورة المباشر HTTPS")},modifier=Modifier.fillMaxWidth())
            OutlinedTextField(adTarget,{adTarget=it},label={Text("رابط عند الضغط (اختياري)")},modifier=Modifier.fillMaxWidth())
            OutlinedTextField(adPriority,{adPriority=it},label={Text("الأولوية (0 عادي، رقم أكبر أولوية أعلى)")},modifier=Modifier.fillMaxWidth())
            Text("حالة الإعلان",fontWeight=FontWeight.SemiBold)
            Column(verticalArrangement=Arrangement.spacedBy(6.dp)) {
                OutlinedButton(onClick={adStatusMenuExpanded=!adStatusMenuExpanded},modifier=Modifier.fillMaxWidth()) {
                    Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween) {
                        Text("حالة الإعلان: "+when(adStatus){"active"->"نشط — سيظهر للمستخدمين";"paused"->"متوقف";else->"مسودة — غير منشور"})
                        Text(if(adStatusMenuExpanded)"▲" else "⌄")
                    }
                }
                if(adStatusMenuExpanded) Column(verticalArrangement=Arrangement.spacedBy(4.dp)) {
                    listOf("draft" to "مسودة — غير منشور","paused" to "متوقف","active" to "نشط — سيظهر للمستخدمين").forEach { item ->
                        AdChoiceOption(item.second,adStatus==item.first) { adStatus=item.first;adStatusMenuExpanded=false }
                    }
                }
            }
            TextButton(onClick={showAdAdvanced=!showAdAdvanced}){Text(if(showAdAdvanced)"إخفاء الإعدادات المتقدمة" else "إعدادات متقدمة (اختياري)")}
            if(showAdAdvanced){
                OutlinedTextField(adAdvertiser,{adAdvertiser=it},label={Text("اسم المعلن")},modifier=Modifier.fillMaxWidth())
                OutlinedTextField(adCampaignRef,{adCampaignRef=it},label={Text("مرجع داخلي للحملة (اختياري)")},modifier=Modifier.fillMaxWidth())
                OutlinedTextField(adStartsAt,{adStartsAt=it},label={Text("بداية العرض ISO-8601 (اختياري)")},modifier=Modifier.fillMaxWidth())
                OutlinedTextField(adEndsAt,{adEndsAt=it},label={Text("نهاية العرض ISO-8601 (اختياري)")},modifier=Modifier.fillMaxWidth())
            }
        }},
        confirmButton={Button(enabled=adTitle.isNotBlank()&&adPlacement.matches(Regex("[a-z0-9_-]{1,40}"))&&adMedia.startsWith("https://")&&(adTarget.isBlank()||adTarget.startsWith("https://"))&&(((adType=="banner"||adType=="native")&&adMediaType=="image")||(adType=="interstitial"&&adMediaType=="image")||(adType=="video"&&adMediaType=="video")),onClick={scope.launch{try{api.saveAd(accessToken,adId,adTitle,adType,adPlacement,adPriority.toIntOrNull()?:0,adStatus,adMedia,adMediaType,adTarget.ifBlank{null},adAdvertiser.ifBlank{null},"first_party",null,adCampaignRef.ifBlank{null},adStartsAt.ifBlank{null},adEndsAt.ifBlank{null},adWidthDp.toIntOrNull()?:0,adHeightDp.toIntOrNull()?:0,if(adType=="interstitial")adCloseDelay.toIntOrNull()?:0 else 0);showAd=false;load("ads");info=if(adStatus=="active")"تم حفظ الإعلان وتفعيله." else "تم حفظ الإعلان."}catch(e:Exception){error=e.message}}}){Text("حفظ الإعلان")}},
        dismissButton={TextButton(onClick={showAd=false}){Text("إلغاء")}}
    )
    if(showNotice)AlertDialog(onDismissRequest={showNotice=false},title={Text("رسالة جديدة")},
        text={Column{OutlinedTextField(noticeTitle,{noticeTitle=it},label={Text("العنوان")});OutlinedTextField(noticeBody,{noticeBody=it},label={Text("نص الرسالة")},minLines=3);OutlinedTextField(noticeScheduledAt,{noticeScheduledAt=it},label={Text("موعد النشر ISO-8601 اختياري")})}},
        confirmButton={Button(enabled=noticeTitle.isNotBlank()&&noticeBody.isNotBlank(),onClick={scope.launch{try{api.createNotification(accessToken,noticeTitle,noticeBody,noticeScheduledAt.ifBlank{null});showNotice=false;load("notices");info="تم نشر الرسالة في موجز التطبيق."}catch(e:Exception){error=e.message}}}){Text("نشر")}},
        dismissButton={TextButton(onClick={showNotice=false}){Text("إلغاء")}}
    )
    if(showRelease)AlertDialog(onDismissRequest={showRelease=false},title={Text("إضافة إصدار")},
        text={Column(Modifier.heightIn(max=480.dp).verticalScroll(rememberScrollState())){
            OutlinedTextField(releaseApp,{releaseApp=it},label={Text("معرّف التطبيق (SnapDragon: com.snapdragon.customer)")})
            OutlinedTextField(releaseVersion,{releaseVersion=it},label={Text("رقم الإصدار")})
            OutlinedTextField(releaseCode,{releaseCode=it},label={Text("Version code")})
            OutlinedTextField(releaseUrl,{releaseUrl=it},label={Text("رابط APK HTTPS")})
            OutlinedTextField(releaseSha,{releaseSha=it},label={Text("SHA-256")})
            OutlinedTextField(releaseNotes,{releaseNotes=it},label={Text("ملاحظات الإصدار")})
        }},
        confirmButton={Button(enabled=releaseVersion.isNotBlank()&&releaseCode.toIntOrNull()!=null&&releaseUrl.startsWith("https://")&&releaseSha.length==64,onClick={scope.launch{try{api.createRelease(accessToken,releaseApp,releaseVersion,releaseCode.toInt(),releaseUrl,releaseSha,releaseNotes);showRelease=false;load("releases");info="تم حفظ الإصدار كمسودة."}catch(e:Exception){error=e.message}}}){Text("حفظ كمسودة")}},
        dismissButton={TextButton(onClick={showRelease=false}){Text("إلغاء")}}
    )
}


@Composable private fun AdChoiceOption(label:String,selected:Boolean,onClick:()->Unit){
    Surface(
        modifier=Modifier.fillMaxWidth(),
        shape=androidx.compose.foundation.shape.RoundedCornerShape(12.dp),
        color=if(selected) MaterialTheme.colorScheme.primary.copy(alpha=0.10f) else MaterialTheme.colorScheme.surfaceVariant
    ){
        Row(
            modifier=Modifier.fillMaxWidth().clickable(onClick=onClick).padding(horizontal=10.dp,vertical=6.dp),
            verticalAlignment=androidx.compose.ui.Alignment.CenterVertically
        ){
            RadioButton(selected=selected,onClick=onClick)
            Text(label,modifier=Modifier.weight(1f),fontWeight=if(selected)FontWeight.Bold else FontWeight.Normal)
            if(selected) Text("✓",color=MaterialTheme.colorScheme.primary,fontWeight=FontWeight.Black)
        }
    }
}

@Composable private fun Metric(label:String,value:String,modifier:Modifier=Modifier){Card(modifier,shape=androidx.compose.foundation.shape.RoundedCornerShape(20.dp),colors=CardDefaults.cardColors(containerColor=MaterialTheme.colorScheme.surfaceVariant)){Column(Modifier.padding(16.dp)){Text(label,style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.onSurfaceVariant);Text(value,style=MaterialTheme.typography.headlineMedium,fontWeight=FontWeight.ExtraBold,color=MaterialTheme.colorScheme.primary)}}}
@Composable private fun Panel(title:String,body:String){Card(Modifier.fillMaxWidth(),shape=androidx.compose.foundation.shape.RoundedCornerShape(18.dp),colors=CardDefaults.cardColors(containerColor=MaterialTheme.colorScheme.surface)){Column(Modifier.padding(16.dp),verticalArrangement=Arrangement.spacedBy(5.dp)){Text(title,fontWeight=FontWeight.Bold,color=MaterialTheme.colorScheme.primary);Text(body,style=MaterialTheme.typography.bodySmall,color=MaterialTheme.colorScheme.onSurface)}}}
@Composable private fun Status(value:String){AssistChip(onClick={},label={Text(when(value){"active"->"نشط";"paused"->"متوقف";"draft"->"مسودة";"archived"->"مؤرشف";"suspended"->"موقوف";"sent"->"منشور";"scheduled"->"مجدول";"published"->"منشور";"withdrawn"->"مسحوب";else->value})})}
@Composable private fun MoreButton(title:String,subtitle:String,onClick:()->Unit){OutlinedButton(onClick=onClick,modifier=Modifier.fillMaxWidth()){Column(Modifier.fillMaxWidth()){Text(title,fontWeight=FontWeight.Bold);Text(subtitle,style=MaterialTheme.typography.bodySmall)}}}
@Composable private fun SettingSwitch(label:String,checked:Boolean,onChange:(Boolean)->Unit){Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween){Text(label,modifier=Modifier.padding(top=12.dp));Switch(checked=checked,onCheckedChange=onChange)}}
