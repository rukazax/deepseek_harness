package ru.x1o.dsh;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInstaller;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import android.util.Log;

import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;

/**
 * Обновление приложения: манифест версии, загрузка APK и установка через PackageInstaller.
 *
 * Манифест — статика https://x1o.ru/android/version.json (его обновляет публикация APK):
 * {versionCode, versionName, apk, notes, notesHtml, mandatory}.
 * Проверка — не чаще раза в сутки, «пропущенная» версия запоминается в prefs.
 */
public final class Updater {

    private static final String TAG = "DshUpdate";
    public static final String MANIFEST_URL = "https://x1o.ru/android/version.json";
    public static final String CHANNEL = "dsh_update";
    public static final int NOTIF_ID = 4212;

    private Updater() {
    }

    public static int currentVersionCode(Context ctx) {
        try {
            return ctx.getPackageManager().getPackageInfo(ctx.getPackageName(), 0).versionCode;
        } catch (Throwable t) {
            return 0;
        }
    }

    public static JSONObject fetch() throws Exception {
        HttpURLConnection conn = null;
        try {
            conn = (HttpURLConnection) new URL(MANIFEST_URL).openConnection();
            conn.setConnectTimeout(8000);
            conn.setReadTimeout(10000);
            conn.setRequestProperty("Cache-Control", "no-cache");
            if (conn.getResponseCode() != 200) throw new java.io.IOException("HTTP " + conn.getResponseCode());
            java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
            try (InputStream in = conn.getInputStream()) {
                byte[] buf = new byte[8192];
                int n;
                while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            }
            return new JSONObject(out.toString("UTF-8"));
        } finally {
            if (conn != null) conn.disconnect();
        }
    }

    public static boolean canInstall(Context ctx) {
        try {
            return Build.VERSION.SDK_INT < 26 || ctx.getPackageManager().canRequestPackageInstalls();
        } catch (Throwable t) {
            return true;
        }
    }

    public static void openInstallSettings(Context ctx) {
        try {
            Intent i = new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                    Uri.parse("package:" + ctx.getPackageName()));
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            ctx.startActivity(i);
        } catch (Throwable t) {
            try {
                Intent i = new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES);
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                ctx.startActivity(i);
            } catch (Throwable ignored) {
            }
        }
    }

    /** Скачивает APK в кэш приложения и ставит его; всё в фоновом потоке. */
    public static void downloadAndInstall(Context ctx, String url, String label) {
        final Context app = ctx.getApplicationContext();
        new Thread(() -> {
            try {
                File apk = download(app, url, label);
                notify(app, "Установка " + label, "Открываю системный диалог…", 100, false, null);
                AppLog.i("update", "downloaded " + apk.getName() + " " + apk.length() + "B");
                String result = installSync(app, apk);
                AppLog.i("update", "install: " + result);
                notify(app, "DSH: установка", result, 0, true, null);
            } catch (Throwable t) {
                AppLog.e("update", "download/install failed", t);
                notify(app, "DSH: обновление не удалось", String.valueOf(t.getMessage()), 0, true, null);
            }
        }, "dsh-update").start();
    }

    private static File download(Context ctx, String url, String label) throws Exception {
        File dir = new File(ctx.getCacheDir(), "updates");
        if (!dir.exists() && !dir.mkdirs()) throw new java.io.IOException("нет каталога для загрузки");
        File out = new File(dir, "dsh-" + label + ".apk");
        HttpURLConnection conn = null;
        try {
            conn = (HttpURLConnection) new URL(url).openConnection();
            conn.setConnectTimeout(15000);
            conn.setReadTimeout(60000);
            int code = conn.getResponseCode();
            if (code != 200) throw new java.io.IOException("HTTP " + code);
            long total = conn.getContentLengthLong();
            try (InputStream in = conn.getInputStream();
                 FileOutputStream os = new FileOutputStream(out)) {
                byte[] buf = new byte[64 * 1024];
                long read = 0;
                int n;
                while ((n = in.read(buf)) > 0) {
                    os.write(buf, 0, n);
                    read += n;
                    int pct = total > 0 ? (int) (read * 100 / total) : -1;
                    if (pct >= 0) notify(ctx, "Загрузка " + label, pct + "%", pct, false, null);
                }
            }
            return out;
        } finally {
            if (conn != null) conn.disconnect();
        }
    }

    /**
     * Установка через системный просмотрщик APK: файл кладём в Downloads через MediaStore
     * и открываем ACTION_VIEW. На Honor/MagicOS только этот путь даёт видимый диалог
     * «Установить»; сессия PackageInstaller остаётся в STATUS_PENDING без UI.
     */
    private static String installViaView(Context ctx, File apk) {
        try {
            if (Build.VERSION.SDK_INT < 29) return null;
            android.content.ContentResolver cr = ctx.getContentResolver();
            android.content.ContentValues v = new android.content.ContentValues();
            v.put(android.provider.MediaStore.MediaColumns.DISPLAY_NAME, apk.getName());
            v.put(android.provider.MediaStore.MediaColumns.MIME_TYPE,
                    "application/vnd.android.package-archive");
            v.put(android.provider.MediaStore.MediaColumns.RELATIVE_PATH,
                    android.os.Environment.DIRECTORY_DOWNLOADS);
            Uri uri = cr.insert(android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI, v);
            if (uri == null) return null;
            try (java.io.OutputStream out = cr.openOutputStream(uri);
                 java.io.InputStream in = new java.io.FileInputStream(apk)) {
                if (out == null) return null;
                byte[] buf = new byte[128 * 1024];
                int n;
                while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            }
            Intent view = new Intent(Intent.ACTION_VIEW)
                    .setDataAndType(uri, "application/vnd.android.package-archive")
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_GRANT_READ_URI_PERMISSION);
            ctx.startActivity(view);
            return "открыт системный установщик — подтвердите установку";
        } catch (Throwable t) {
            Log.w(TAG, "view install failed: " + t);
            return null;
        }
    }

    /** Синхронная установка файла (используется и мостом `phone install`). */
    public static String installSync(Context ctx, File apk) {
        try {
            if (apk == null || !apk.isFile()) return "нет файла APK";
            if (!canInstall(ctx)) {
                openInstallSettings(ctx.getApplicationContext());
                return "разрешите «Установка неизвестных приложений» для DSH";
            }
            String viaView = installViaView(ctx, apk);
            AppLog.i("install", "viaView=" + (viaView != null ? viaView : "fallback"));
            if (viaView != null) return viaView;
            PackageInstaller installer = ctx.getPackageManager().getPackageInstaller();
            PackageInstaller.SessionParams params = new PackageInstaller.SessionParams(
                    PackageInstaller.SessionParams.MODE_FULL_INSTALL);
            params.setAppPackageName(ctx.getPackageName());
            int id = installer.createSession(params);
            try (PackageInstaller.Session session = installer.openSession(id);
                 InputStream in = new java.io.FileInputStream(apk)) {
                try (java.io.OutputStream out = session.openWrite("base.apk", 0, apk.length())) {
                    byte[] buf = new byte[128 * 1024];
                    int n;
                    while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                    session.fsync(out);
                }
                Intent result = new Intent(ControlService.ACTION_INSTALL_RESULT)
                        .setPackage(ctx.getPackageName());
                PendingIntent pi = PendingIntent.getBroadcast(ctx, id, result,
                        PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_MUTABLE);
                session.commit(pi.getIntentSender());
            }
            return "сессия установки " + id + " отправлена — подтвердите на телефоне";
        } catch (Throwable t) {
            Log.w(TAG, "install failed", t);
            return "ошибка установки: " + t.getMessage();
        }
    }

    private static void notify(Context ctx, String title, String text, int progress, boolean done,
                               PendingIntent content) {
        try {
            NotificationManager nm = (NotificationManager) ctx.getSystemService(Context.NOTIFICATION_SERVICE);
            if (nm == null) return;
            if (Build.VERSION.SDK_INT >= 26) {
                NotificationChannel ch = new NotificationChannel(CHANNEL, "Обновление DSH",
                        NotificationManager.IMPORTANCE_LOW);
                nm.createNotificationChannel(ch);
            }
            Notification.Builder b = Build.VERSION.SDK_INT >= 26
                    ? new Notification.Builder(ctx, CHANNEL)
                    : new Notification.Builder(ctx);
            b.setContentTitle(title).setContentText(text)
                    .setSmallIcon(android.R.drawable.stat_sys_download)
                    .setOngoing(!done)
                    .setAutoCancel(done);
            if (progress > 0 && !done) b.setProgress(100, progress, false);
            if (content != null) b.setContentIntent(content);
            nm.notify(NOTIF_ID, b.build());
        } catch (Throwable ignored) {
        }
    }

    /** Копия файла в общие «Загрузки» (MediaStore) — наружу отдаём content://. */
    public static Uri saveToDownloads(Context ctx, File src, String mime) {
        try {
            if (Build.VERSION.SDK_INT < 29) return null;
            android.content.ContentValues v = new android.content.ContentValues();
            v.put(android.provider.MediaStore.MediaColumns.DISPLAY_NAME, src.getName());
            v.put(android.provider.MediaStore.MediaColumns.MIME_TYPE, mime);
            v.put(android.provider.MediaStore.MediaColumns.RELATIVE_PATH,
                    android.os.Environment.DIRECTORY_DOWNLOADS);
            Uri uri = ctx.getContentResolver().insert(
                    android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI, v);
            if (uri == null) return null;
            try (java.io.OutputStream out = ctx.getContentResolver().openOutputStream(uri);
                 java.io.InputStream in = new java.io.FileInputStream(src)) {
                if (out == null) return null;
                byte[] buf = new byte[64 * 1024];
                int n;
                while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            }
            return uri;
        } catch (Throwable t) {
            Log.w(TAG, "saveToDownloads failed: " + t);
            return null;
        }
    }

    /** Запомнить «пропущенную» версию, чтобы не предлагать её снова. */
    public static void skip(Context ctx, int versionCode) {
        SharedPreferences prefs = ctx.getSharedPreferences("dsh", Context.MODE_PRIVATE);
        prefs.edit().putInt("update_skipped", versionCode).apply();
    }
}
