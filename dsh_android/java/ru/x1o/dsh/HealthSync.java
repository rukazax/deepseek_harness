package ru.x1o.dsh;

import android.app.job.JobInfo;
import android.app.job.JobScheduler;
import android.content.ComponentName;
import android.content.Context;
import android.content.SharedPreferences;
import android.os.Build;

import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.time.LocalDate;

/**
 * Фоновая выгрузка здоровья: Health Connect → /var/lib/x1o-share на x1o.ru.
 *
 * Раз в 6 часов (JobScheduler, job переживает перезагрузку) читается прошлый полный день
 * и отправляется файлом `health-YYYY-MM-DD.json` в папку обмена. Сервер разбирает файл
 * таймером x1o-health-ingest (каждые 30 минут) и пишет показатели в дневник «Здоровье».
 *
 * Телефон может спать — JobScheduler сам выберет окно; отдельный alarm не нужен.
 */
final class HealthSync {

    interface Callback {
        void done(boolean ok, String message, JSONObject data);
    }

    private static final String PREFS = "dsh";
    private static final String KEY_ON = "health_on";
    private static final String KEY_LAST_DATE = "health_last_date";
    private static final String KEY_LAST_TS = "health_last_ts";
    private static final String KEY_LAST_INFO = "health_last_info";
    private static final String KEY_LAST_OK = "health_last_ok";
    private static final String KEY_LAST_ERR = "health_last_err";

    private static final int JOB_PERIODIC = 7911;
    private static final int JOB_ONCE = 7912;
    private static final long PERIOD_MS = 6L * 60L * 60L * 1000L;

    /** Поля, которые реально попадают в дневник (по ним считаем «N записей»). */
    private static final String[] FIELDS = {"steps", "calories", "sleep_h", "hr_rest", "spo2"};

    private HealthSync() {
    }

    private static SharedPreferences prefs(Context ctx) {
        return ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    static boolean enabled(Context ctx) {
        return prefs(ctx).getBoolean(KEY_ON, false);
    }

    /** Включение/выключение синхронизации; при включении сразу планируется ближайший сбор. */
    static void setEnabled(Context ctx, boolean on) {
        prefs(ctx).edit().putBoolean(KEY_ON, on).apply();
        if (on) {
            schedule(ctx);
            scheduleSoon(ctx);
        } else {
            cancel(ctx);
        }
        AppLog.i("health", "синхронизация " + (on ? "включена" : "выключена"));
    }

    // ------------------------------------------------------------- планировщик

    static void schedule(Context ctx) {
        if (!enabled(ctx) || Build.VERSION.SDK_INT < 34) return;
        try {
            JobScheduler js = (JobScheduler) ctx.getSystemService(Context.JOB_SCHEDULER_SERVICE);
            if (js == null) return;
            JobInfo job = new JobInfo.Builder(JOB_PERIODIC,
                    new ComponentName(ctx, HealthJobService.class))
                    .setPeriodic(PERIOD_MS, 30L * 60L * 1000L)
                    .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                    .setPersisted(true)
                    .build();
            int r = js.schedule(job);
            AppLog.i("health", "job " + (r == JobScheduler.RESULT_SUCCESS ? "запланирован" : "не принят")
                    + " каждые 6 ч");
        } catch (Throwable t) {
            AppLog.e("health", "schedule failed", t);
        }
    }

    /** Один сбор в ближайшую минуту: после включения, старта приложения, загрузки телефона. */
    static void scheduleSoon(Context ctx) {
        if (!enabled(ctx) || Build.VERSION.SDK_INT < 34) return;
        try {
            JobScheduler js = (JobScheduler) ctx.getSystemService(Context.JOB_SCHEDULER_SERVICE);
            if (js == null) return;
            JobInfo job = new JobInfo.Builder(JOB_ONCE,
                    new ComponentName(ctx, HealthJobService.class))
                    .setMinimumLatency(60L * 1000L)
                    .setOverrideDeadline(10L * 60L * 1000L)
                    .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                    .build();
            js.schedule(job);
        } catch (Throwable t) {
            AppLog.e("health", "scheduleSoon failed", t);
        }
    }

    static void cancel(Context ctx) {
        try {
            JobScheduler js = (JobScheduler) ctx.getSystemService(Context.JOB_SCHEDULER_SERVICE);
            if (js == null) return;
            js.cancel(JOB_PERIODIC);
            js.cancel(JOB_ONCE);
        } catch (Throwable ignored) {
        }
    }

    static boolean scheduled(Context ctx) {
        try {
            JobScheduler js = (JobScheduler) ctx.getSystemService(Context.JOB_SCHEDULER_SERVICE);
            if (js == null) return false;
            for (JobInfo j : js.getAllPendingJobs()) {
                if (j.getId() == JOB_PERIODIC) return true;
            }
        } catch (Throwable ignored) {
        }
        return false;
    }

    // ------------------------------------------------------------------- сбор

    /** Состояние для настроек и команды `phone health` (без обращения к Health Connect). */
    static JSONObject status(Context ctx) {
        JSONObject o = new JSONObject();
        try {
            SharedPreferences p = prefs(ctx);
            o.put("enabled", p.getBoolean(KEY_ON, false));
            o.put("scheduled", scheduled(ctx));
            o.put("sdk", Build.VERSION.SDK_INT);
            o.put("last_date", p.getString(KEY_LAST_DATE, ""));
            o.put("last_ts", p.getLong(KEY_LAST_TS, 0L));
            o.put("last_info", p.getString(KEY_LAST_INFO, ""));
            o.put("last_ok", p.getBoolean(KEY_LAST_OK, false));
            o.put("last_err", p.getString(KEY_LAST_ERR, ""));
            o.put("hc", Build.VERSION.SDK_INT >= 34 ? HealthAgent.status(ctx) : new JSONObject());
            o.put("steps", StepCounter.snapshot(ctx));
        } catch (Throwable t) {
            AppLog.e("health", "status failed", t);
        }
        return o;
    }

    /**
     * Читает прошлый полный день и отправляет его в папку обмена.
     *
     * @param force true — ручной запуск: шлём файл даже без данных (проверка канала),
     *              false — фоновый: пустой день не отправляем
     */
    static void runNow(final Context ctx, final boolean force, final Callback cb) {
        final Context app = ctx.getApplicationContext();
        new Thread(() -> {
            JSONObject data = new JSONObject();
            try {
                if (Build.VERSION.SDK_INT < 34) {
                    cb.done(false, "Нужен Android 14 или новее", null);
                    return;
                }
                if (!HealthAgent.supported(app)) {
                    // Honor: Health Connect отключён системой — работаем с счётчиком шагов
                    AppLog.i("health", "Health Connect недоступен — отправляю шаги с сенсора");
                    StepCounter.send(app, force, cb);
                    return;
                }
                JSONObject hc = HealthAgent.status(app);
                if (hc.optJSONArray("missing") != null
                        && hc.optJSONArray("missing").length() == HealthAgent.PERMISSION_LABELS.length) {
                    AppLog.w("health", "нет разрешений Health Connect — беру шаги с сенсора");
                    StepCounter.send(app, force, cb);
                    return;
                }

                final LocalDate day = LocalDate.now().minusDays(1);
                final String date = day.toString();
                SharedPreferences p = prefs(app);
                if (!force && date.equals(p.getString(KEY_LAST_DATE, ""))
                        && p.getBoolean(KEY_LAST_OK, false)) {
                    cb.done(true, "За " + date + " уже отправлено", null);
                    return;
                }

                data = HealthAgent.readDay(app, day);
                final JSONObject payload = data;
                int n = 0;
                for (String f : FIELDS) {
                    if (data.has(f)) n++;
                }
                if (n == 0 && !force) {
                    String msg = "В Health Connect нет данных за " + date;
                    prefs(app).edit()
                            .putString(KEY_LAST_DATE, date)
                            .putLong(KEY_LAST_TS, System.currentTimeMillis())
                            .putString(KEY_LAST_INFO, msg)
                            .putBoolean(KEY_LAST_OK, false)
                            .putString(KEY_LAST_ERR, msg)
                            .apply();
                    AppLog.w("health", "нет данных за " + date + " — файл не отправлен");
                    cb.done(false, msg, data);
                    return;
                }
                if (n == 0) payload.put("note", "no data in health connect");

                final int count = n;
                // filesDir/outbox: кэш система может вычистить до отправки
                final File dir = new File(app.getFilesDir(), "outbox");
                if (!dir.exists()) dir.mkdirs();
                final File file = new File(dir, "health-" + date + ".json");
                try (FileOutputStream out = new FileOutputStream(file)) {
                    out.write(payload.toString(2).getBytes("UTF-8"));
                }
                AppLog.i("health", "собрано за " + date + ": " + payload.toString());

                ShareUploader.upload(app, file, (ok, message) -> {
                    String info = "health: " + (ok ? "отправлено" : "не отправлено") + " "
                            + count + " записей за " + date + (ok ? "" : " — " + message);
                    if (ok) AppLog.i("health", info);
                    else AppLog.w("health", info);
                    prefs(app).edit()
                            .putString(KEY_LAST_DATE, date)
                            .putLong(KEY_LAST_TS, System.currentTimeMillis())
                            .putString(KEY_LAST_INFO, info)
                            .putBoolean(KEY_LAST_OK, ok)
                            .putString(KEY_LAST_ERR, ok ? "" : message)
                            .apply();
                    // файл удаляем: сервер уже положил копию в папку обмена
                    if (ok) file.delete();
                    cb.done(ok, message, payload);
                });
            } catch (Throwable t) {
                AppLog.e("health", "sync failed", t);
                prefs(app).edit()
                        .putLong(KEY_LAST_TS, System.currentTimeMillis())
                        .putBoolean(KEY_LAST_OK, false)
                        .putString(KEY_LAST_ERR, String.valueOf(t.getMessage()))
                        .apply();
                cb.done(false, "Ошибка Health Connect: " + t.getMessage(), data);
            }
        }, "dsh-health").start();
    }
}
