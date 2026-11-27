package com.snapdragon.customer.updater;

import android.app.Activity;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.net.Uri;
import android.os.Build;
import android.widget.Toast;
import org.json.JSONArray;
import org.json.JSONObject;
import java.io.*;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.Arrays;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class GitHubUpdater {
  private static final String API = "https://api.github.com/repos/xo6000/SnapDragon-Releases/releases/latest";
  private static final String APK_NAME = "snapdragon_signed.apk";
  private static final String PACKAGE = "com.snapdragon.customer";
  private static final ExecutorService EXEC = Executors.newSingleThreadExecutor();
  private GitHubUpdater() {}

  public static void start(final Activity activity) {
    toast(activity, "جارٍ فحص تحديث SnapDragon...");
    EXEC.execute(new Runnable() {
      @Override public void run() {
        try {
          JSONObject release = requestJson(API);
          String tag = release.optString("tag_name", "");
          long remoteVersion = versionFromTag(tag);
          long localVersion = installedVersion(activity);
          if (remoteVersion <= 0) throw new IOException("إصدار GitHub غير صالح");
          if (remoteVersion <= localVersion) {
            show(activity, "التطبيق محدث بالفعل");
            return;
          }
          JSONArray assets = release.optJSONArray("assets");
          String download = null;
          if (assets != null) {
            for (int i = 0; i < assets.length(); i++) {
              JSONObject asset = assets.getJSONObject(i);
              if (APK_NAME.equals(asset.optString("name"))) {
                download = asset.optString("browser_download_url", null);
                break;
              }
            }
          }
          if (download == null || !download.startsWith("https://github.com/xo6000/SnapDragon-Releases/")) {
            throw new IOException("ملف APK غير موجود في الإصدار");
          }
          show(activity, "تم العثور على تحديث، جارٍ تنزيله...");
          File apk = new File(activity.getCacheDir(), APK_NAME);
          download(download, apk);
          verifyApk(activity, apk, remoteVersion);
          show(activity, "اكتمل التنزيل. جارٍ تجهيز التثبيت...");
          install(activity, apk);
        } catch (final Exception e) {
          show(activity, "تعذر التحديث: " + (e.getMessage() == null ? "خطأ غير معروف" : e.getMessage()));
        }
      }
    });
  }

  private static JSONObject requestJson(String address) throws Exception {
    HttpURLConnection c = (HttpURLConnection) new URL(address).openConnection();
    c.setConnectTimeout(15000); c.setReadTimeout(20000);
    c.setRequestProperty("Accept", "application/vnd.github+json");
    c.setRequestProperty("User-Agent", "SnapDragon-Android-Updater");
    try {
      if (c.getResponseCode() != 200) throw new IOException("GitHub HTTP " + c.getResponseCode());
      ByteArrayOutputStream out = new ByteArrayOutputStream();
      copy(c.getInputStream(), out);
      return new JSONObject(out.toString("UTF-8"));
    } finally { c.disconnect(); }
  }

  private static long versionFromTag(String tag) {
    String digits = tag.replaceFirst("^.*?(\\d+)$", "$1");
    try { return Long.parseLong(digits); } catch (Exception e) { return -1; }
  }

  private static long installedVersion(Context c) throws Exception {
    PackageInfo p = c.getPackageManager().getPackageInfo(PACKAGE, 0);
    return Build.VERSION.SDK_INT >= 28 ? p.getLongVersionCode() : p.versionCode;
  }

  private static void download(String address, File target) throws Exception {
    HttpURLConnection c = (HttpURLConnection) new URL(address).openConnection();
    c.setConnectTimeout(20000); c.setReadTimeout(60000);
    c.setRequestProperty("User-Agent", "SnapDragon-Android-Updater");
    try {
      if (c.getResponseCode() != 200) throw new IOException("فشل تنزيل APK: HTTP " + c.getResponseCode());
      InputStream in = c.getInputStream();
      FileOutputStream out = new FileOutputStream(target);
      try { copy(in, out); out.getFD().sync(); } finally { in.close(); out.close(); }
    } finally { c.disconnect(); }
    if (!target.isFile() || target.length() < 1024 * 1024) throw new IOException("ملف APK غير مكتمل");
  }

  private static void verifyApk(Context c, File apk, long expectedVersion) throws Exception {
    PackageManager pm = c.getPackageManager();
    PackageInfo current = pm.getPackageInfo(PACKAGE, Build.VERSION.SDK_INT >= 28 ? PackageManager.GET_SIGNING_CERTIFICATES : PackageManager.GET_SIGNATURES);
    PackageInfo candidate = pm.getPackageArchiveInfo(apk.getAbsolutePath(), Build.VERSION.SDK_INT >= 28 ? PackageManager.GET_SIGNING_CERTIFICATES : PackageManager.GET_SIGNATURES);
    if (candidate == null || !PACKAGE.equals(candidate.packageName)) throw new IOException("ملف التحديث ليس تطبيق SnapDragon الصحيح");
    Signature[] a = signatures(current), b = signatures(candidate);
    if (a == null || b == null || a.length == 0 || b.length == 0 || !sameSigners(a, b))
      throw new SecurityException("توقيع APK لا يطابق التطبيق المثبت؛ أُوقف التثبيت للحماية");
    long newCode = Build.VERSION.SDK_INT >= 28 ? candidate.getLongVersionCode() : candidate.versionCode;
    if (newCode <= installedVersion(c)) throw new IOException("نسخة APK ليست أحدث من النسخة المثبتة");
    if (newCode != expectedVersion) throw new IOException("رقم إصدار APK لا يطابق إصدار GitHub");
  }

  private static Signature[] signatures(PackageInfo p) {
    if (Build.VERSION.SDK_INT >= 28 && p.signingInfo != null) return p.signingInfo.getApkContentsSigners();
    return p.signatures;
  }
  private static boolean sameSigners(Signature[] a, Signature[] b) {
    if (a.length != b.length) return false;
    String[] x = new String[a.length], y = new String[b.length];
    for (int i=0;i<a.length;i++) x[i]=a[i].toCharsString();
    for (int i=0;i<b.length;i++) y[i]=b[i].toCharsString();
    Arrays.sort(x); Arrays.sort(y); return Arrays.equals(x,y);
  }

  private static void install(Activity activity, File apk) throws Exception {
    if (Build.VERSION.SDK_INT >= 26 && !activity.getPackageManager().canRequestPackageInstalls()) {
      Intent settings = new Intent("android.settings.MANAGE_UNKNOWN_APP_SOURCES",
          Uri.parse("package:" + activity.getPackageName()));
      settings.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
      activity.startActivity(settings);
      show(activity, "اسمح بتثبيت التطبيقات من SnapDragon ثم اضغط تحديث مرة أخرى");
      return;
    }
    PackageInstaller installer = activity.getPackageManager().getPackageInstaller();
    PackageInstaller.SessionParams params = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
    int id = installer.createSession(params);
    PackageInstaller.Session session = installer.openSession(id);
    try {
      InputStream in = new FileInputStream(apk);
      OutputStream out = session.openWrite("snapdragon.apk", 0, apk.length());
      try { copy(in, out); session.fsync(out); } finally { in.close(); out.close(); }
      Intent result = new Intent(activity, InstallResultReceiver.class);
      result.setAction(activity.getPackageName() + ".SNAPDRAGON_INSTALL_RESULT");
      int pendingFlags = PendingIntent.FLAG_UPDATE_CURRENT;
      if (Build.VERSION.SDK_INT >= 31) pendingFlags |= PendingIntent.FLAG_MUTABLE;
      else if (Build.VERSION.SDK_INT >= 23) pendingFlags |= PendingIntent.FLAG_IMMUTABLE;
      PendingIntent pi = PendingIntent.getBroadcast(activity, id, result, pendingFlags);
      session.commit(pi.getIntentSender());
    } catch (Exception e) { session.abandon(); throw e; }
  }

  private static void copy(InputStream in, OutputStream out) throws IOException {
    byte[] buffer = new byte[32768]; int n;
    while ((n=in.read(buffer))!=-1) out.write(buffer,0,n);
  }
  private static void toast(final Activity a, final String message) { show(a, message); }
  private static void show(final Activity a, final String message) {
    a.runOnUiThread(new Runnable() { @Override public void run() { Toast.makeText(a, message, Toast.LENGTH_LONG).show(); }});
  }

  public static final class InstallResultReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context context, Intent intent) {
      int status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
      String message = intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE);
      String text = status == PackageInstaller.STATUS_SUCCESS ? "تم تحديث SnapDragon بنجاح"
          : status == PackageInstaller.STATUS_PENDING_USER_ACTION ? "أكد التثبيت في نافذة أندرويد"
          : "فشل تثبيت التحديث: " + (message == null ? status : message);
      Toast.makeText(context, text, Toast.LENGTH_LONG).show();
      if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
        Intent confirm = intent.getParcelableExtra(Intent.EXTRA_INTENT);
        if (confirm != null) { confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK); context.startActivity(confirm); }
      }
    }
  }
}