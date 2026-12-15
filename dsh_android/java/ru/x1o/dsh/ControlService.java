package ru.x1o.dsh;

import android.app.ActivityManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.IntentFilter;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.os.Build;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.NetworkRequest;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import android.util.Base64;
import android.util.Log;
import android.view.WindowManager;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import android.os.Environment;
import android.net.Uri;
import android.provider.DocumentsContract;
import java.util.List;
import java.util.Locale;

/**
 * Канал «сервер → телефон»: long-poll к https://x1o.ru/phone/ и выполнение команд.
 *
 * Сервер (x1o-phone.service на VPS) держит запрос 25 секунд и отдаёт команду,
 * как только она появилась, поэтому реакция почти мгновенная и не нужен
 * входящий порт на телефоне (он за NAT).
 *
 * Включается в приложении: меню ⋮ → «Управление с сервера».
 */
public class ControlService extends Service {

    private static final String TAG = "DshControl";
    public static final String BASE = "https://x1o.ru/phone";
    public static final String CHANNEL = "dsh_control";
    public static final int NOTIF_ID = 4211;
    public static final String ACTION_START = "ru.x1o.dsh.CONTROL_START";
    public static final String ACTION_STOP = "ru.x1o.dsh.CONTROL_STOP";
    public static final String ACTION_INSTALL_RESULT = "ru.x1o.dsh.INSTALL_RESULT";
    public static final String EXTRA_BOOT = "control_boot";

    private static volatile ControlService instance;
    private volatile boolean running = false;
    private Thread worker;
    private volatile long lastPollAt = 0L;
    private long bootAt = 0L;
    private volatile HttpURLConnection current;
    private ConnectivityManager.NetworkCallback networkCallback;
    private Handler watchdog;
    private Runnable watchdogTask;

    public static boolean isRunning() {
        return instance != null && instance.running;
    }

    public static ControlService get() {
        return instance;
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public void onCreate() {
        super.onCreate();
        instance = this;
        createChannel();
        // Службу шагов здесь НЕ поднимаем: каскад двух FGS давал
        // ForegroundServiceDidNotStopInTimeException и лишние старты type=1.
        // Её запускает приложение (когда владелец открыл его) или BootReceiver.
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null && ACTION_STOP.equals(intent.getAction())) {
            stopSelf();
            return START_NOT_STICKY;
        }
        boolean boot = intent != null && intent.getBooleanExtra(EXTRA_BOOT, false);
        if (boot) bootAt = System.currentTimeMillis();
        AppLog.i("service", "start boot=" + boot + " running=" + running);
        startForegroundSafely(boot);
        ControlWatchdog.cancel(this);
        registerNetwork();
        startThreadWatchdog();
        if (!running) {
            running = true;
            worker = new Thread(this::loop, "dsh-control");
            worker.start();
        }
        return START_STICKY;
    }

    @Override
    public void onTimeout(int startId, int fgsType) {
        // Android 15+: пришёл лимит dataSync (6 ч/24 ч) — обязаны остановиться за секунды.
        logFgs("onTimeout type=" + fgsType + " — останавливаюсь");
        stopSelf();
        super.onTimeout(startId, fgsType);
    }

    @Override
    public void onDestroy() {
        running = false;
        instance = null;
        if (worker != null) worker.interrupt();
        if (watchdog != null && watchdogTask != null) watchdog.removeCallbacks(watchdogTask);
        watchdog = null;
        try {
            ConnectivityManager cm = (ConnectivityManager) getSystemService(CONNECTIVITY_SERVICE);
            if (cm != null && networkCallback != null) cm.unregisterNetworkCallback(networkCallback);
        } catch (Throwable ignored) {
        }
        networkCallback = null;
        AppLog.i("service", "stop, hadToken=" + !token().isEmpty());
        boolean hadToken = !token().isEmpty();
        stopForeground(true);
        if (hadToken) ControlWatchdog.schedule(this);   // страховка на случай выгрузки
        super.onDestroy();
    }

    // ------------------------------------------------------------------ канал

    private void createChannel() {
        if (Build.VERSION.SDK_INT < 26) return;
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        if (nm == null) return;
        NotificationChannel ch = new NotificationChannel(CHANNEL, "Управление с сервера",
                NotificationManager.IMPORTANCE_LOW);
        ch.setDescription("DSH принимает команды от агента x1o.ru");
        ch.setShowBadge(false);
        nm.createNotificationChannel(ch);
    }

    /**
     * Android 15 ограничивает dataSync шестью часами в сутки, а мост живёт
     * постоянно — поэтому просим ещё и specialUse, а при отказе откатываемся
     * по цепочке. Исключение при старте из фона (после BOOT_COMPLETED) тоже
     * ловим: служба останется жить с тем типом, который система разрешила.
     */
    /**
     * Запуск foreground-службы с явным типом.
     *
     * После перезагрузки Android 15/16 запрещает поднимать FGS с типом mediaProjection
     * (токен проекции всё равно недействителен), а вызов без типа наследует ВСЕ типы из
     * манифеста и падает так же — из-за этого служба молча не стартовала и мост пропадал.
     * Поэтому при старте из BOOT_COMPLETED берём только dataSync (и specialUse как запас),
     * а проекцию запрашиваем отдельно, когда приложение открыто.
     */
    private void startForegroundSafely(boolean boot) {
        Notification n = buildNotification("Ожидание команд");
        for (int type : foregroundTypes(boot)) {
            try {
                if (type > 0) startForeground(NOTIF_ID, n, type);
                else startForeground(NOTIF_ID, n);
                logFgsQuiet("started type=" + type + (boot ? " boot" : ""));
                return;
            } catch (Throwable t) {
                logFgs("startForeground type=" + type + (boot ? " boot" : "") + " failed: " + t);
            }
        }
        logFgs("all foreground types failed" + (boot ? " at boot" : ""));
        notifyManualRecovery();
        stopSelf();
    }

    private int[] foregroundTypes(boolean boot) {
        int dataSync = android.content.pm.ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC;
        int special = Build.VERSION.SDK_INT >= 34
                ? android.content.pm.ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE : 0;
        int projection = android.content.pm.ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION;
        if (Build.VERSION.SDK_INT < 29) return new int[]{0};
        // Android 15 (targetSdk 35), developer.android.com/about/versions/15/behavior-changes-15:
        //  • dataSync-FGS живёт не более 6 часов за 24 часа, затем вызывается onTimeout() и
        //    служба ОБЯЗАНА сама остановиться (иначе «did not stop within its timeout» —
        //    ровно эти падения были в журнале 14.12);
        //  • ресивер BOOT_COMPLETED не вправе запускать dataSync-FGS вообще.
        // Поэтому с API 34 постоянный мост — только specialUse; dataSync остаётся фолбэком
        // для API 29–33, где этих ограничений нет.
        if (Build.VERSION.SDK_INT >= 34) {
            return special > 0 ? new int[]{special, dataSync | special, dataSync} : new int[]{dataSync};
        }
        if (boot) {
            return new int[]{dataSync};
        }
        if (special > 0) {
            return new int[]{dataSync | special, dataSync | projection | special,
                    dataSync | projection, dataSync};
        }
        return new int[]{dataSync, dataSync | projection};
    }

    /** Пишем отказы в файл: без этого «служба не поднялась» выглядело как тишина. */
    /** Тихая запись успешного старта (без WARN-уровня в файле). */
    private void logFgsQuiet(String line) {
        String text = new java.text.SimpleDateFormat("MM-dd HH:mm:ss", Locale.US)
                .format(new java.util.Date()) + " " + line + "\n";
        try (java.io.FileOutputStream out = new java.io.FileOutputStream(
                new File(getFilesDir(), "fgs.log"), true)) {
            out.write(text.getBytes(StandardCharsets.UTF_8));
        } catch (Throwable ignored) {
        }
    }

    private void logFgs(String line) {
        AppLog.w("fgs", line);
        String text = new java.text.SimpleDateFormat("MM-dd HH:mm:ss", Locale.US)
                .format(new java.util.Date()) + " " + line + "\n";
        Log.w(TAG, "FGS " + line);
        try (java.io.FileOutputStream out = new java.io.FileOutputStream(
                new File(getFilesDir(), "fgs.log"), true)) {
            out.write(text.getBytes(StandardCharsets.UTF_8));
        } catch (Throwable ignored) {
        }
    }

    /** Если старт не удался — обычное уведомление, по нажатию приложение поднимет службу. */
    private void notifyManualRecovery() {
        try {
            Intent open = new Intent(this, MainActivity.class)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            PendingIntent pi = PendingIntent.getActivity(this, 5, open,
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            Notification.Builder b = Build.VERSION.SDK_INT >= 26
                    ? new Notification.Builder(this, CHANNEL)
                    : new Notification.Builder(this);
            b.setContentTitle("DSH: управление выключено")
                    .setContentText("Нажмите, чтобы включить мост заново")
                    .setSmallIcon(android.R.drawable.stat_notify_sync)
                    .setContentIntent(pi)
                    .setAutoCancel(true);
            NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
            if (nm != null) nm.notify(NOTIF_ID + 1, b.build());
        } catch (Throwable ignored) {
        }
    }

    /** Сеть пропала/сменилась — рвём текущий long-poll, чтобы цикл переподключился сразу. */
    private void registerNetwork() {
        try {
            ConnectivityManager cm = (ConnectivityManager) getSystemService(CONNECTIVITY_SERVICE);
            if (cm == null || networkCallback != null) return;
            networkCallback = new ConnectivityManager.NetworkCallback() {
                @Override
                public void onAvailable(Network network) {
                    kickPoll();
                }

                @Override
                public void onCapabilitiesChanged(Network network, NetworkCapabilities caps) {
                    if (caps != null && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)) {
                        kickPoll();
                    }
                }
            };
            NetworkRequest request = new NetworkRequest.Builder()
                    .addCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                    .build();
            cm.registerNetworkCallback(request, networkCallback);
        } catch (Throwable t) {
            Log.w(TAG, "network callback failed: " + t);
        }
    }

    private void kickPoll() {
        if (!running) return;
        boolean stale = System.currentTimeMillis() - lastPollAt > 40000L;
        if (!stale) return;
        HttpURLConnection conn = current;
        if (conn != null) {
            try {
                conn.disconnect();
            } catch (Throwable ignored) {
            }
        }
    }

    /** Если поток опроса умер (OOM, сбой TLS), поднимаем его заново без дублей. */
    private void startThreadWatchdog() {
        if (watchdog != null) return;
        watchdog = new Handler(Looper.getMainLooper());
        watchdogTask = new Runnable() {
            @Override
            public void run() {
                try {
                    if (running && (worker == null || !worker.isAlive())) {
                        worker = new Thread(ControlService.this::loop, "dsh-control");
                        worker.start();
                    }
                } catch (Throwable ignored) {
                }
                if (watchdog != null) watchdog.postDelayed(this, 60000);
            }
        };
        watchdog.postDelayed(watchdogTask, 60000);
    }

    private Notification buildNotification(String text) {
        Intent open = new Intent(this, MainActivity.class);
        PendingIntent pi = PendingIntent.getActivity(this, 0, open,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification.Builder b = Build.VERSION.SDK_INT >= 26
                ? new Notification.Builder(this, CHANNEL)
                : new Notification.Builder(this);
        b.setContentTitle("DSH: управление включено")
                .setContentText(text)
                .setSmallIcon(android.R.drawable.stat_sys_download_done)
                .setContentIntent(pi)
                .setOngoing(true);
        boolean filesOk = true;
        try {
            filesOk = (Build.VERSION.SDK_INT < 30 || Environment.isExternalStorageManager())
                    || !getSharedPreferences("dsh", Context.MODE_PRIVATE)
                        .getString("saf_tree", "").isEmpty();
        } catch (Throwable ignored) {
        }
        if (!filesOk) {
            Intent files = new Intent(this, MainActivity.class)
                    .putExtra("ask_files", true)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            PendingIntent piFiles = PendingIntent.getActivity(this, 3, files,
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            b.addAction(new Notification.Action.Builder(android.R.drawable.ic_menu_save,
                    "Доступ к файлам", piFiles).build());
        }
        if (!ScreenCapture.ready()) {
            Intent ask = new Intent(this, MainActivity.class)
                    .putExtra("ask_projection", true)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            PendingIntent piAsk = PendingIntent.getActivity(this, 2, ask,
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            b.addAction(new Notification.Action.Builder(android.R.drawable.ic_menu_camera,
                    "Разрешить захват экрана", piAsk).build());
        }
        return b.build();
    }

    private void updateNotification(String text) {
        try {
            NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
            if (nm != null) nm.notify(NOTIF_ID, buildNotification(text));
        } catch (Throwable ignored) {
        }
    }

    // ------------------------------------------------------------------ цикл

    private String token() {
        return getSharedPreferences("dsh", Context.MODE_PRIVATE).getString("ctrl_token", "");
    }

    private void loop() {
        long backoff = 2000;
        while (running) {
            String tok = token();
            if (tok.isEmpty()) {
                sleep(5000);
                continue;
            }
            HttpURLConnection conn = null;
            PowerManager.WakeLock lock = null;
            try {
                PowerManager pm = (PowerManager) getSystemService(POWER_SERVICE);
                if (pm != null) {
                    lock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "dsh:poll");
                    lock.acquire(70000);
                }
                String info = URLEncoder.encode(deviceInfo().toString(), "UTF-8");
                URL url = new URL(BASE + "/poll?wait=50&v=" + AppInfo.VERSION + "&info=" + info);
                conn = (HttpURLConnection) url.openConnection();
                conn.setRequestMethod("GET");
                conn.setRequestProperty("X-Token", tok);
                conn.setConnectTimeout(15000);
                conn.setReadTimeout(70000);
                current = conn;
                long t0 = System.currentTimeMillis();
                int code = conn.getResponseCode();
                AppLog.i("bridge", "GET /poll code=" + code + " " + (System.currentTimeMillis() - t0) + "ms");
                backoff = 2000;
                if (code == 204) {
                    lastPollAt = System.currentTimeMillis();
                    continue;                      // команд нет, сразу следующий круг
                }
                if (code == 403) {
                    updateNotification("Неверный токен — проверьте в настройках");
                    sleep(60000);
                    continue;
                }
                if (code != 200) {
                    sleep(backoff);
                    backoff = Math.min(30000, backoff * 2);
                    continue;
                }
                lastPollAt = System.currentTimeMillis();
                String body = readAll(conn.getInputStream());
                JSONObject cmd = new JSONObject(body);
                String id = cmd.optString("id");
                String name = cmd.optString("cmd");
                JSONObject args = cmd.optJSONObject("args");
                updateNotification("Команда: " + name);
                AppLog.i("cmd", name);
                JSONObject result = execute(name, args == null ? new JSONObject() : args);
                result.put("id", id);
                post(tok, result);
            } catch (InterruptedException ie) {
                return;
            } catch (Throwable t) {
                Log.w(TAG, "poll error: " + t);
                sleep(backoff);
                backoff = Math.min(30000, backoff * 2);
            } finally {
                current = null;
                if (conn != null) conn.disconnect();
                if (lock != null && lock.isHeld()) lock.release();
            }
        }
    }

    private void post(String tok, JSONObject result) {
        HttpURLConnection conn = null;
        try {
            URL url = new URL(BASE + "/result");
            conn = (HttpURLConnection) url.openConnection();
            conn.setRequestMethod("POST");
            conn.setDoOutput(true);
            conn.setConnectTimeout(15000);
            conn.setReadTimeout(60000);
            conn.setRequestProperty("X-Token", tok);
            conn.setRequestProperty("Content-Type", "application/json");
            byte[] payload = result.toString().getBytes(StandardCharsets.UTF_8);
            conn.setFixedLengthStreamingMode(payload.length);
            try (OutputStream os = conn.getOutputStream()) {
                os.write(payload);
            }
            int code = conn.getResponseCode();
            AppLog.i("bridge", "POST /result code=" + code);
        } catch (Throwable t) {
            AppLog.e("bridge", "result post failed", t);
        } finally {
            if (conn != null) conn.disconnect();
        }
    }

    private void sleep(long ms) {
        try {
            Thread.sleep(ms);
        } catch (InterruptedException ignored) {
        }
    }

    private String readAll(InputStream in) throws Exception {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int n;
        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        return out.toString("UTF-8");
    }

    private JSONObject deviceInfo() {
        JSONObject o = new JSONObject();
        try {
            o.put("model", Build.MANUFACTURER + " " + Build.MODEL);
            o.put("sdk", Build.VERSION.SDK_INT);
            WindowManager wm = (WindowManager) getSystemService(WINDOW_SERVICE);
            if (wm != null && Build.VERSION.SDK_INT >= 30) {
                android.graphics.Rect r = wm.getCurrentWindowMetrics().getBounds();
                o.put("w", r.width());
                o.put("h", r.height());
            }
            o.put("a11y", AccessibilityAgent.get() != null);
            o.put("notif", NotificationAgent.connected());
            o.put("shot", ScreenCapture.ready());
            o.put("boot_at", bootAt);
            int inst = getSharedPreferences("dsh", Context.MODE_PRIVATE).getInt("install_status", -99);
            if (inst != -99) o.put("install", inst);
        } catch (Throwable ignored) {
        }
        return o;
    }

    // ------------------------------------------------------------------ команды

    private JSONObject execute(String name, JSONObject a) {
        JSONObject res = new JSONObject();
        try {
            switch (name) {
                case "tap": {
                    AccessibilityAgent agent = requireA11y(res);
                    if (agent == null) break;
                    boolean ok = agent.tap(a.optInt("x"), a.optInt("y"), a.optLong("duration", 40));
                    res.put("ok", ok);
                    res.put("data", ok ? "tap" : "жест отклонён");
                    break;
                }
                case "swipe": {
                    AccessibilityAgent agent = requireA11y(res);
                    if (agent == null) break;
                    boolean ok = agent.swipe(a.optInt("x1"), a.optInt("y1"),
                            a.optInt("x2"), a.optInt("y2"), a.optLong("duration", 300));
                    res.put("ok", ok);
                    res.put("data", ok ? "swipe" : "жест отклонён");
                    break;
                }
                case "text": {
                    AccessibilityAgent agent = requireA11y(res);
                    if (agent == null) break;
                    boolean ok = agent.setText(a.optString("text"));
                    res.put("ok", ok);
                    res.put("data", ok ? "введено" : "нет активного поля ввода");
                    break;
                }
                case "key": {
                    AccessibilityAgent agent = requireA11y(res);
                    if (agent == null) break;
                    String key = a.optString("name").toLowerCase(Locale.ROOT);
                    boolean ok = agent.global(key);
                    res.put("ok", ok);
                    res.put("data", ok ? key : "кнопка не сработала: " + key);
                    break;
                }
                case "ui": {
                    AccessibilityAgent agent = requireA11y(res);
                    if (agent == null) break;
                    res.put("ok", true);
                    res.put("data", agent.uiDump());
                    break;
                }
                case "apps": {
                    res.put("ok", true);
                    res.put("data", installedApps(a.optString("filter")));
                    break;
                }
                case "open": {
                    res.put("ok", true);
                    res.put("data", launch(a.optString("target")));
                    break;
                }
                case "close": {
                    ActivityManager am = (ActivityManager) getSystemService(ACTIVITY_SERVICE);
                    String pkg = a.optString("package").trim();
                    if (am == null || pkg.isEmpty()) {
                        res.put("ok", false);
                        res.put("error", "нужен package");
                        break;
                    }
                    if (!installed(pkg)) {
                        res.put("ok", false);
                        res.put("error", "пакет не установлен: " + pkg);
                        break;
                    }
                    am.killBackgroundProcesses(pkg);
                    res.put("ok", true);
                    res.put("data", "фоновые процессы " + pkg + " остановлены");
                    break;
                }
                case "filehash": {
                    JSONObject info = readFileInfo(a.optString("path"));
                    res.put("ok", info.optBoolean("ok"));
                    if (info.optBoolean("ok")) res.put("data", info.getJSONObject("data"));
                    else res.put("error", info.optString("error"));
                    if (!info.optBoolean("ok") && info.has("code")) res.put("code", info.getString("code"));
                    break;
                }
                case "ls": {
                    File dir = requireFile(a.optString("path"));
                    if (!dir.isDirectory()) {
                        res.put("ok", true);
                        res.put("data", fileInfo(dir, false));
                        break;
                    }
                    JSONArray items = new JSONArray();
                    File[] list = dir.listFiles();
                    if (list != null) {
                        java.util.Arrays.sort(list, (x, y) -> Long.compare(y.lastModified(), x.lastModified()));
                        for (File child : list) {
                            items.put(fileInfo(child, true));
                            if (items.length() >= 500) break;
                        }
                    }
                    res.put("ok", true);
                    res.put("data", items);
                    break;
                }
                case "pull": {
                    String path = a.optString("path").trim();
                    try {
                        File f = new File(path);
                        if (!f.exists() || !f.canRead()) throw new SecurityException("EACCES");
                        if (f.isDirectory()) {
                            res.put("ok", false);
                            res.put("error", "это папка: " + f.getAbsolutePath());
                            break;
                        }
                        if (f.length() > MAX_PULL) {
                            res.put("ok", false);
                            res.put("error", "файл больше 24 МБ — не выгружаем");
                            break;
                        }
                        JSONObject info = fileInfo(f, false);
                        info.put("name", f.getName());
                        info.put("data", Base64.encodeToString(readAllBytes(f), Base64.NO_WRAP));
                        res.put("ok", true);
                        res.put("data", info);
                    } catch (Throwable direct) {
                        JSONObject saf = safRead(path);
                        if (saf == null) {
                            res.put("ok", false);
                            res.put("code", "NEED_ALL_FILES");
                            res.put("error", "нет доступа к файлу " + path
                                    + ": выдайте «Все файлы» или выберите папку через SAF");
                            break;
                        }
                        res.put("ok", true);
                        res.put("data", saf);
                    }
                    break;
                }
                case "notif": {
                    if (!NotificationAgent.connected()) {
                        res.put("ok", false);
                        res.put("error", "нет доступа к уведомлениям (настройки Android)");
                        break;
                    }
                    if (a.optBoolean("clear")) {
                        int n = NotificationAgent.clearAll();
                        res.put("ok", n >= 0);
                        res.put("data", n >= 0 ? "смахнуто: " + n : "не удалось");
                    } else {
                        res.put("ok", true);
                        res.put("data", NotificationAgent.list());
                    }
                    break;
                }
                case "clip_get": {
                    ClipboardManager cm = (ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
                    String text = "";
                    if (cm != null && cm.hasPrimaryClip() && cm.getPrimaryClip() != null
                            && cm.getPrimaryClip().getItemCount() > 0) {
                        CharSequence cs = cm.getPrimaryClip().getItemAt(0).coerceToText(this);
                        text = cs == null ? "" : cs.toString();
                    }
                    res.put("ok", true);
                    res.put("data", text);
                    break;
                }
                case "clip_set": {
                    ClipboardManager cm = (ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
                    if (cm == null) {
                        res.put("ok", false);
                        res.put("error", "буфер недоступен");
                        break;
                    }
                    cm.setPrimaryClip(ClipData.newPlainText("DSH", a.optString("text")));
                    res.put("ok", true);
                    res.put("data", "в буфере");
                    break;
                }
                case "shot": {
                    // Сначала служба доступности: она снимает экран без MediaProjection,
                    // значит Honor не показывает «идёт показ экрана» и не блокирует
                    // системные скриншоты. MediaProjection — запасной путь.
                    byte[] jpeg = null;
                    String via = "a11y";
                    AccessibilityAgent agent = AccessibilityAgent.get();
                    if (agent != null) {
                        jpeg = agent.screenshotJpeg(85);
                    }
                    if (jpeg == null) {
                        via = "projection";
                        jpeg = ScreenCapture.grabJpeg(this, 85);
                    }
                    if (jpeg == null) {
                        res.put("ok", false);
                        res.put("error", agent == null
                                ? "нужна служба «Специальные возможности DSH»: настройки → "
                                  + "специальные возможности → DSH"
                                : ScreenCapture.ready()
                                        ? "не удалось снять экран"
                                        : "разрешите захват экрана: приложение → ⋮ → "
                                          + "Управление с сервера");
                        break;
                    }
                    AppLog.i("shot", "снято через " + via + " bytes=" + jpeg.length);
                    res.put("ok", true);
                    res.put("format", "jpeg");
                    res.put("via", via);
                    res.put("image", Base64.encodeToString(jpeg, Base64.NO_WRAP));
                    break;
                }
                case "push": {
                    String path = a.optString("path").trim();
                    String b64 = a.optString("data");
                    if (path.isEmpty() || b64.isEmpty()) {
                        res.put("ok", false);
                        res.put("error", "нужны path и data(base64)");
                        break;
                    }
                    File out = new File(path);
                    File parent = out.getParentFile();
                    if (parent != null && !parent.exists() && !parent.mkdirs()) {
                        res.put("ok", false);
                        res.put("error", "не создать каталог: " + parent);
                        break;
                    }
                    byte[] bytes = Base64.decode(b64, Base64.NO_WRAP);
                    try (java.io.FileOutputStream os = new java.io.FileOutputStream(out)) {
                        os.write(bytes);
                    }
                    res.put("ok", true);
                    res.put("data", fileInfo(out, false));
                    break;
                }
                case "install": {
                    res.put("ok", true);
                    res.put("data", installApk(a.optString("path")));
                    break;
                }
                case "logs": {
                    // недельный цикл: сервер забирает журнал командой, без походов в UI
                    String all = AppLog.dump();
                    int limit = a.optInt("tail", 400 * 1024);
                    if (limit > 0 && all.length() > limit) {
                        all = all.substring(all.length() - limit);
                    }
                    res.put("ok", true);
                    res.put("data", all);
                    AppLog.i("log", "served to bridge bytes=" + all.length());
                    break;
                }
                case "diag": {
                    StringBuilder sb = new StringBuilder();
                    try (java.io.FileInputStream in = new java.io.FileInputStream(
                            new File(getFilesDir(), "fgs.log"))) {
                        byte[] buf = new byte[8192];
                        int n;
                        while ((n = in.read(buf)) > 0) sb.append(new String(buf, 0, n, StandardCharsets.UTF_8));
                    } catch (Throwable ignored) {
                    }
                    String text = sb.toString();
                    if (text.length() > 4000) text = text.substring(text.length() - 4000);
                    res.put("ok", true);
                    res.put("data", text.isEmpty() ? "журнал пуст" : text);
                    break;
                }
                case "health": {
                    String act = a.optString("action", "status");
                    if ("steps".equals(act)) {
                        res.put("ok", true);
                        res.put("data", StepCounter.snapshot(this).toString(2));
                        break;
                    }
                    if ("steps_grant".equals(act)) {
                        // разрешение на физическую активность выдаётся только из активности:
                        // открываем приложение сразу с системным диалогом
                        try {
                            startActivity(new Intent(this, MainActivity.class)
                                    .putExtra("grant_steps", true)
                                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK
                                            | Intent.FLAG_ACTIVITY_SINGLE_TOP));
                            res.put("ok", true);
                            res.put("data", "открыт запрос разрешения на физическую активность");
                        } catch (Throwable t) {
                            res.put("ok", false);
                            res.put("error", String.valueOf(t));
                        }
                        break;
                    }
                    if ("settings".equals(act)) {
                        try {
                            startActivity(new Intent(this, MainActivity.class)
                                    .putExtra("open_settings", true)
                                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK
                                            | Intent.FLAG_ACTIVITY_SINGLE_TOP));
                            res.put("ok", true);
                            res.put("data", "открыты настройки приложения");
                        } catch (Throwable t) {
                            res.put("ok", false);
                            res.put("error", String.valueOf(t));
                        }
                        break;
                    }
                    if ("steps_on".equals(act) || "steps_off".equals(act)) {
                        boolean on = "steps_on".equals(act);
                        StepCounter.setEnabled(this, on);
                        if (on) StepService.start(this);
                        else StepService.stop(this);
                        res.put("ok", true);
                        res.put("data", "шаги: " + (on ? "включены" : "выключены"));
                        break;
                    }
                    if ("status".equals(act)) {
                        res.put("ok", true);
                        res.put("data", HealthSync.status(this).toString(2));
                        break;
                    }
                    if ("on".equals(act) || "off".equals(act)) {
                        HealthSync.setEnabled(this, "on".equals(act));
                        res.put("ok", true);
                        res.put("data", "синхронизация здоровья: " + act);
                        break;
                    }
                    if ("open".equals(act)) {
                        // отладка экранов Health Connect: открыть намерение или компонент
                        String comp = a.optString("component", "");
                        String action = a.optString("action_name", "");
                        try {
                            Intent intent;
                            if (!comp.isEmpty()) {
                                String[] parts = comp.split("/", 2);
                                intent = new Intent().setClassName(parts[0],
                                        parts.length > 1 ? parts[1] : "");
                            } else {
                                intent = new Intent(action);
                            }
                            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                            startActivity(intent);
                            AppLog.i("health", "открыт экран: " + (comp.isEmpty() ? action : comp));
                            res.put("ok", true);
                            res.put("data", "открыто");
                        } catch (Throwable t) {
                            AppLog.w("health", "экран не открылся: " + t);
                            res.put("ok", false);
                            res.put("error", String.valueOf(t));
                        }
                        break;
                    }
                    // now / sync: читаем прошлый день и отправляем сразу, ждём ответа
                    final java.util.concurrent.CountDownLatch latch = new java.util.concurrent.CountDownLatch(1);
                    final Object[] out = new Object[3];
                    HealthSync.runNow(this, true, (ok, message, data) -> {
                        out[0] = ok;
                        out[1] = message;
                        out[2] = data;
                        latch.countDown();
                    });
                    if (!latch.await(90, java.util.concurrent.TimeUnit.SECONDS)) {
                        res.put("ok", false);
                        res.put("error", "Health Connect не ответил за 90 с");
                        break;
                    }
                    boolean ok = Boolean.TRUE.equals(out[0]);
                    res.put("ok", ok);
                    res.put("data", out[2] instanceof JSONObject
                            ? ((JSONObject) out[2]).toString(2) : String.valueOf(out[1]));
                    if (!ok) res.put("error", String.valueOf(out[1]));
                    break;
                }
                case "js": {
                    // диагностика вёрстки: выполнить выражение в главном WebView
                    String code = a.optString("code", "").trim();
                    if (code.isEmpty()) {
                        res.put("ok", false);
                        res.put("error", "нужен code");
                        break;
                    }
                    String value = MainActivity.evalJsSync(code, a.optLong("timeout", 5000L));
                    if (value == null) {
                        res.put("ok", false);
                        res.put("error", "нет ответа: приложение закрыто или страница не загружена");
                        break;
                    }
                    AppLog.i("js", "выполнено, ответ " + value.length() + " симв.");
                    res.put("ok", true);
                    res.put("data", value);
                    break;
                }
                case "shell": {
                    res.put("ok", false);
                    res.put("error", "ADB-shell недоступен: телефон за NAT, нужен туннель или Wi-Fi с ПК");
                    break;
                }
                default:
                    res.put("ok", false);
                    res.put("error", "неизвестная команда: " + name);
            }
            if (!res.has("ok")) res.put("ok", false);
        } catch (Throwable t) {
            try {
                res.put("ok", false);
                res.put("error", String.valueOf(t));
            } catch (Throwable ignored) {
            }
        }
        return res;
    }

    private static final long MAX_PULL = 24L * 1024 * 1024;

    /**
     * Информация о файле: сначала напрямую (нужен «Все файлы»), при EACCES —
     * через сохранённое SAF-дерево (пользователь один раз выбрал папку).
     * Возвращает {ok, data|error, code}.
     */
    private JSONObject readFileInfo(String path) throws Exception {
        JSONObject out = new JSONObject();
        try {
            File f = new File(path.trim());
            if (!f.exists()) {
                out.put("ok", false);
                out.put("error", "не найдено: " + f.getAbsolutePath());
                return out;
            }
            if (f.isFile() && !f.canRead()) throw new SecurityException("EACCES");
            out.put("ok", true);
            out.put("data", fileInfo(f, false));
            return out;
        } catch (Throwable direct) {
            JSONObject saf = safInfo(path);
            if (saf != null) {
                out.put("ok", true);
                out.put("data", saf);
                return out;
            }
            try {
                out.put("ok", false);
                out.put("code", "NEED_ALL_FILES");
                out.put("error", "нет доступа к " + path + ": " + direct.getMessage());
            } catch (Throwable ignored) {
            }
            return out;
        }
    }

    /** Сохранённое SAF-дерево (пользователь выбрал папку через системный диалог). */
    private Uri safTree() {
        String raw = getSharedPreferences("dsh", Context.MODE_PRIVATE).getString("saf_tree", "");
        return raw.isEmpty() ? null : Uri.parse(raw);
    }

    /** /storage/emulated/0/ka_baza/rukazax.kdbx -> primary:ka_baza/rukazax.kdbx (в границах дерева). */
    private String safDocId(Uri tree, String absPath) {
        String rel = absPath;
        for (String prefix : new String[]{"/storage/emulated/0/", "/sdcard/"}) {
            if (rel.startsWith(prefix)) {
                rel = rel.substring(prefix.length());
                break;
            }
        }
        String treeId = DocumentsContract.getTreeDocumentId(tree);
        int colon = treeId.indexOf(':');
        String root = colon >= 0 ? treeId.substring(colon + 1) : "";
        if (root.isEmpty()) return treeId + rel;
        if (!rel.startsWith(root + "/")) return null;
        return treeId.substring(0, colon + 1) + rel;
    }

    private android.net.Uri safDocUri(String absPath) {
        Uri tree = safTree();
        if (tree == null) return null;
        try {
            String docId = safDocId(tree, absPath.trim());
            if (docId == null) return null;
            return DocumentsContract.buildDocumentUriUsingTree(tree, docId);
        } catch (Throwable t) {
            return null;
        }
    }

    private JSONObject safInfo(String absPath) {
        Uri doc = safDocUri(absPath);
        if (doc == null) return null;
        try (android.database.Cursor c = getContentResolver().query(doc, new String[]{
                DocumentsContract.Document.COLUMN_DISPLAY_NAME,
                DocumentsContract.Document.COLUMN_SIZE,
                DocumentsContract.Document.COLUMN_LAST_MODIFIED}, null, null, null)) {
            if (c == null || !c.moveToFirst()) return null;
            JSONObject o = new JSONObject();
            o.put("path", absPath.trim());
            o.put("name", c.getString(0));
            o.put("size", c.isNull(1) ? 0 : c.getLong(1));
            o.put("mtime", c.isNull(2) ? 0 : c.getLong(2));
            o.put("via", "saf");
            byte[] bytes = safBytes(doc);
            if (bytes == null) return null;
            o.put("sha256", sha256(bytes));
            return o;
        } catch (Throwable t) {
            return null;
        }
    }

    private JSONObject safRead(String absPath) {
        Uri doc = safDocUri(absPath);
        if (doc == null) return null;
        try {
            JSONObject info = safInfo(absPath);
            if (info == null) return null;
            byte[] bytes = safBytes(doc);
            if (bytes == null || bytes.length > MAX_PULL) return null;
            info.put("name", info.optString("name", new File(absPath).getName()));
            info.put("data", Base64.encodeToString(bytes, Base64.NO_WRAP));
            return info;
        } catch (Throwable t) {
            return null;
        }
    }

    private byte[] safBytes(Uri doc) {
        try (java.io.InputStream in = getContentResolver().openInputStream(doc)) {
            if (in == null) return null;
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[256 * 1024];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            return out.toByteArray();
        } catch (Throwable t) {
            return null;
        }
    }

    private String sha256(byte[] bytes) throws Exception {
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        md.update(bytes);
        StringBuilder sb = new StringBuilder();
        for (byte b : md.digest()) sb.append(String.format("%02x", b));
        return sb.toString();
    }

    /**
     * Ставит APK через PackageInstaller: файл копируется в сессию, дальше система
     * показывает обычный диалог установки. Нужно «Установка неизвестных приложений»
     * для DSH — иначе вернём понятную ошибку.
     */
    private String installApk(String path) throws Exception {
        File apk = new File(path == null ? "" : path.trim());
        if (!apk.isFile()) return "нет файла: " + apk.getAbsolutePath();
        return Updater.installSync(this, apk);
    }

    private boolean installed(String pkg) {
        try {
            getPackageManager().getPackageInfo(pkg, 0);
            return true;
        } catch (Throwable t) {
            return false;
        }
    }

    /** Проверка доступа к общей памяти: без «Все файлы» File API видит только песочницу. */
    private File requireFile(String path) throws Exception {
        if (path == null || path.trim().isEmpty()) {
            throw new Exception("нужен path");
        }
        File f = new File(path.trim());
        if (!f.exists()) {
            String hint = "";
            if (Build.VERSION.SDK_INT >= 30 && !Environment.isExternalStorageManager()) {
                hint = " (нет доступа ко всем файлам: приложение → ⋮ → Управление с сервера → "
                        + "Доступ ко всем файлам)";
            }
            throw new Exception("не найдено: " + f.getAbsolutePath() + hint);
        }
        return f;
    }

    private JSONObject fileInfo(File f, boolean shortForm) throws Exception {
        JSONObject o = new JSONObject();
        o.put("path", f.getAbsolutePath());
        o.put("name", f.getName());
        o.put("dir", f.isDirectory());
        o.put("size", f.isDirectory() ? 0 : f.length());
        o.put("mtime", f.lastModified());
        o.put("via", "direct");
        if (!shortForm && f.isFile()) {
            o.put("sha256", sha256(f));
        }
        return o;
    }

    private String sha256(File f) throws Exception {
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        try (FileInputStream in = new FileInputStream(f)) {
            byte[] buf = new byte[256 * 1024];
            int n;
            while ((n = in.read(buf)) > 0) md.update(buf, 0, n);
        }
        StringBuilder sb = new StringBuilder();
        for (byte b : md.digest()) sb.append(String.format("%02x", b));
        return sb.toString();
    }

    private byte[] readAllBytes(File f) throws Exception {
        ByteArrayOutputStream out = new ByteArrayOutputStream((int) Math.max(1024, f.length()));
        try (FileInputStream in = new FileInputStream(f)) {
            byte[] buf = new byte[256 * 1024];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        }
        return out.toByteArray();
    }

    private AccessibilityAgent requireA11y(JSONObject res) throws Exception {
        AccessibilityAgent agent = AccessibilityAgent.get();
        if (agent == null) {
            res.put("ok", false);
            res.put("error", "служба доступности выключена (настройки Android → Специальные возможности → DSH)");
        }
        return agent;
    }

    private JSONArray installedApps(String filter) throws Exception {
        PackageManager pm = getPackageManager();
        JSONArray out = new JSONArray();
        String f = filter == null ? "" : filter.toLowerCase(Locale.ROOT);
        List<ApplicationInfo> apps = pm.getInstalledApplications(0);
        for (ApplicationInfo ai : apps) {
            String label = String.valueOf(pm.getApplicationLabel(ai));
            if (!f.isEmpty() && !label.toLowerCase(Locale.ROOT).contains(f)
                    && !ai.packageName.toLowerCase(Locale.ROOT).contains(f)) {
                continue;
            }
            JSONObject o = new JSONObject();
            o.put("package", ai.packageName);
            o.put("label", label);
            out.put(o);
            if (out.length() >= 400) break;
        }
        return out;
    }

    private String launch(String target) throws Exception {
        PackageManager pm = getPackageManager();
        String pkg = target.trim();
        Intent intent = pm.getLaunchIntentForPackage(pkg);
        if (intent == null) {
            String f = pkg.toLowerCase(Locale.ROOT);
            for (ApplicationInfo ai : pm.getInstalledApplications(0)) {
                String label = String.valueOf(pm.getApplicationLabel(ai)).toLowerCase(Locale.ROOT);
                if (label.contains(f) || ai.packageName.toLowerCase(Locale.ROOT).contains(f)) {
                    pkg = ai.packageName;
                    intent = pm.getLaunchIntentForPackage(pkg);
                    break;
                }
            }
        }
        if (intent == null) return "приложение не найдено: " + target;
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        try {
            startActivity(intent);
        } catch (Throwable t) {
            // Android 10+ не даёт стартовать активити из фона без оверлея
            if (Build.VERSION.SDK_INT < 23 || !android.provider.Settings.canDrawOverlays(this)) {
                return "не удалось открыть " + pkg
                        + ": разрешите «Поверх других приложений» в настройках приложения";
            }
            throw t;
        }
        SystemClock.sleep(300);
        return "открыто: " + pkg;
    }
}
