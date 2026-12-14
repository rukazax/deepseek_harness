package ru.x1o.dsh;

import android.content.Context;
import android.content.SharedPreferences;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.os.Build;

import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.time.LocalDate;
import java.time.format.DateTimeFormatter;

/**
 * Шаги с аппаратного счётчика (Sensor.TYPE_STEP_COUNTER) — основной источник на Honor.
 *
 * Health Connect на Honor MagicOS отключён (модуль «Здоровье и спорт» не имеет ни одной
 * запускаемой активности, разрешения выдать нечем), поэтому шаги берём напрямую с сенсора.
 *
 * Счётчик накопительный с момента загрузки телефона: дельту между чтениями складываем в
 * счётчик текущих суток. Перезагрузка распознаётся по уменьшению значения. Сон, пульс и
 * SpO2 с сенсора недоступны — их отправит только Health Connect, если он когда-нибудь
 * заработает (или другой телефон).
 */
final class StepCounter {

    private static final String PREFS = "dsh";
    private static final String KEY_COUNTER = "step_counter_value";
    private static final String KEY_DATE = "step_date";
    private static final String KEY_TOTAL = "step_total";
    private static final String KEY_UPDATED = "step_updated_at";
    private static final String KEY_SENT_AT = "step_sent_at";
    private static final String KEY_SENT_TOTAL = "step_sent_total";
    private static final String KEY_ERR = "step_last_err";
    private static final String KEY_BASELINE_AT = "step_baseline_at";
    private static final String KEY_ON = "step_on";

    /** Признак «отправка уже идёт»: сенсор и задание могут сработать одновременно. */
    private static final java.util.concurrent.atomic.AtomicBoolean SENDING =
            new java.util.concurrent.atomic.AtomicBoolean(false);

    /** Не чаще одной отправки в час: дневник не должен пухнуть от одинаковых значений. */
    private static final long SEND_EVERY_MS = 60L * 60L * 1000L;
    private static final int MAX_DELTA = 20000;

    private StepCounter() {
    }

    private static SharedPreferences prefs(Context ctx) {
        return ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    static boolean enabled(Context ctx) {
        return prefs(ctx).getBoolean(KEY_ON, false);
    }

    static void setEnabled(Context ctx, boolean on) {
        prefs(ctx).edit().putBoolean(KEY_ON, on).apply();
        AppLog.i("steps", "сбор шагов " + (on ? "включён" : "выключен"));
    }

    /** Есть ли на телефоне аппаратный счётчик шагов. */
    static boolean sensorPresent(Context ctx) {
        try {
            SensorManager sm = (SensorManager) ctx.getSystemService(Context.SENSOR_SERVICE);
            Sensor s = sm == null ? null : sm.getDefaultSensor(Sensor.TYPE_STEP_COUNTER);
            return s != null;
        } catch (Throwable t) {
            return false;
        }
    }

    /** Разрешение на физическую активность (Android 10+). */
    static boolean permissionGranted(Context ctx) {
        try {
            if (Build.VERSION.SDK_INT < 29) return true;
            return ctx.checkSelfPermission("android.permission.ACTIVITY_RECOGNITION")
                    == android.content.pm.PackageManager.PERMISSION_GRANTED;
        } catch (Throwable t) {
            return false;
        }
    }

    /**
     * Новое показание счётчика: обновляет накопленное за сутки.
     *
     * Возвращает true, если стоит попробовать отправить данные на сервер.
     */
    static boolean onReading(Context ctx, float raw) {
        try {
            SharedPreferences p = prefs(ctx);
            String today = LocalDate.now().toString();
            String storedDate = p.getString(KEY_DATE, "");
            long total = today.equals(storedDate) ? p.getLong(KEY_TOTAL, 0L) : 0L;

            float last = p.getFloat(KEY_COUNTER, -1f);
            long delta;
            if (last < 0f || raw + 1f < last) {
                // базовая точка: первое чтение после установки или перезагрузка телефона.
                // В счётчике накоплено с момента загрузки — в сутки идёт только если
                // телефон загружен сегодня, иначе отсчёт начинается с этого значения.
                boolean bootToday = bootedToday();
                delta = bootToday ? Math.round(raw) : 0;
                AppLog.i("steps", "baseline=" + Math.round(raw) + " at " + AppLog.now()
                        + " bootedToday=" + bootToday + " delta=" + delta);
                p.edit().putLong(KEY_BASELINE_AT, System.currentTimeMillis()).apply();
            } else {
                delta = Math.round(raw - last);
            }
            if (delta < 0) delta = 0;
            if (delta > MAX_DELTA) delta = 0;   // сбой сенсора — не пишем фантастику
            total += delta;

            p.edit()
                    .putFloat(KEY_COUNTER, raw)
                    .putString(KEY_DATE, today)
                    .putLong(KEY_TOTAL, total)
                    .putLong(KEY_UPDATED, System.currentTimeMillis())
                    .apply();
            return shouldSend(p, total);
        } catch (Throwable t) {
            AppLog.e("steps", "чтение сенсора не удалось", t);
            return false;
        }
    }

    /** Телефон загружен сегодня: тогда накопленное счётчиком — это шаги за сегодня. */
    private static boolean bootedToday() {
        try {
            long bootAt = System.currentTimeMillis() - android.os.SystemClock.elapsedRealtime();
            java.time.LocalDate boot = java.time.Instant.ofEpochMilli(bootAt)
                    .atZone(java.time.ZoneId.systemDefault()).toLocalDate();
            return boot.equals(LocalDate.now());
        } catch (Throwable t) {
            return false;
        }
    }

    private static boolean shouldSend(SharedPreferences p, long total) {
        long sentAt = p.getLong(KEY_SENT_AT, 0L);
        long sentTotal = p.getLong(KEY_SENT_TOTAL, -1L);
        if (total <= 0 || total == sentTotal) return false;
        return System.currentTimeMillis() - sentAt >= SEND_EVERY_MS;
    }

    static JSONObject snapshot(Context ctx) {
        JSONObject o = new JSONObject();
        try {
            SharedPreferences p = prefs(ctx);
            o.put("enabled", p.getBoolean(KEY_ON, false));
            o.put("sensor", sensorPresent(ctx));
            o.put("permission", permissionGranted(ctx));
            o.put("date", p.getString(KEY_DATE, ""));
            o.put("raw_counter", p.getFloat(KEY_COUNTER, -1f));
            o.put("today", p.getLong(KEY_TOTAL, 0L));
            o.put("sent_total", p.getLong(KEY_SENT_TOTAL, -1L));
            o.put("sent_at", p.getLong(KEY_SENT_AT, 0L));
            o.put("baseline_at", p.getLong(KEY_BASELINE_AT, 0L));
            o.put("error", p.getString(KEY_ERR, ""));
        } catch (Throwable ignored) {
        }
        return o;
    }

    /** Отправка текущих суток в папку обмена (force — даже если только что отправляли). */
    static void send(final Context ctx, final boolean force, final HealthSync.Callback cb) {
        final Context app = ctx.getApplicationContext();
        final SharedPreferences p = prefs(app);
        final String date = LocalDate.now().toString();
        final long total = date.equals(p.getString(KEY_DATE, "")) ? p.getLong(KEY_TOTAL, 0L) : 0L;

        if (total <= 0) {
            float base = p.getFloat(KEY_COUNTER, -1f);
            if (base < 0f) {
                // сенсор ещё не дал ни одного показания — это действительно повод для ошибки
                String msg = "Счётчик шагов не дал ни одного показания";
                AppLog.w("steps", msg);
                p.edit().putString(KEY_ERR, msg).apply();
                cb.done(false, msg, snapshot(app));
            } else {
                // база есть, событий не было: это нормальное ожидание, а не поломка
                AppLog.i("steps", "baseline=" + Math.round(base) + " новых шагов нет, отправлять нечего");
                p.edit().putString(KEY_ERR, "").apply();
                cb.done(false, "Счётчик ждёт шагов: база " + Math.round(base)
                        + ", новых пока нет", snapshot(app));
            }
            return;
        }
        if (!force && !shouldSend(p, total)) {
            cb.done(true, "Шаги " + total + " за " + date + " — отправлять пока нечего", snapshot(app));
            return;
        }

        if (!SENDING.compareAndSet(false, true)) {
            AppLog.i("steps", "отправка уже идёт — повтор не запускаю");
            cb.done(true, "Отправка уже идёт", snapshot(app));
            return;
        }
        // время и значение фиксируем сразу: параллельный вызов shouldSend() не должен пройти
        final long prevSentAt = p.getLong(KEY_SENT_AT, 0L);
        final long prevSentTotal = p.getLong(KEY_SENT_TOTAL, -1L);
        p.edit().putLong(KEY_SENT_AT, System.currentTimeMillis())
                .putLong(KEY_SENT_TOTAL, total).apply();

        new Thread(() -> {
            try {
                JSONObject o = new JSONObject();
                o.put("date", date);
                o.put("steps", total);
                o.put("source", "sensor-step");
                // OffsetDateTime, а не LocalDateTime: шаблон XXX требует смещения,
                // у LocalDateTime его нет — было «Unsupported field: OffsetSeconds»,
                // и отправка падала, не дойдя до сети
                o.put("generated_at", java.time.OffsetDateTime.now()
                        .format(DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm:ssXXX")));
                // filesDir, а не cacheDir: кэш система может вычистить до отправки
                // (было FileNotFoundException .../cache/health-....json)
                File dir = new File(app.getFilesDir(), "outbox");
                if (!dir.exists()) dir.mkdirs();
                clearOld(dir);
                File f = new File(dir, "health-" + date + ".json");
                try (FileOutputStream out = new FileOutputStream(f)) {
                    out.write(o.toString(2).getBytes("UTF-8"));
                }
                AppLog.i("steps", "отправка: total=" + total + " sent_at="
                        + p.getLong(KEY_SENT_AT, 0L) + " force=" + force);
                AppLog.i("steps", "собрано за " + date + ": " + o.toString());
                ShareUploader.upload(app, f, (ok, message) -> {
                    String info = "health: " + (ok ? "отправлено" : "не отправлено")
                            + " 1 запись за " + date + " (шаги " + total + ", сенсор)"
                            + (ok ? "" : " — " + message);
                    if (ok) {
                        AppLog.i("health", info);
                        p.edit().putString(KEY_ERR, "").apply();
                        f.delete();
                    } else {
                        // не получилось — возвращаем прежние значения, чтобы повтор сработал
                        AppLog.w("health", info);
                        p.edit().putLong(KEY_SENT_AT, prevSentAt)
                                .putLong(KEY_SENT_TOTAL, prevSentTotal)
                                .putString(KEY_ERR, message).apply();
                    }
                    SENDING.set(false);
                    cb.done(ok, message, snapshot(app));
                });
            } catch (Throwable t) {
                AppLog.e("steps", "отправка шагов не удалась", t);
                p.edit().putLong(KEY_SENT_AT, prevSentAt)
                        .putLong(KEY_SENT_TOTAL, prevSentTotal)
                        .putString(KEY_ERR, String.valueOf(t.getMessage())).apply();
                SENDING.set(false);
                cb.done(false, "Ошибка отправки шагов: " + t.getMessage(), snapshot(app));
            }
        }, "dsh-steps-send").start();
    }

    /** Чистка исходящих файлов старше трёх суток: повторять их уже нет смысла. */
    private static void clearOld(File dir) {
        try {
            long edge = System.currentTimeMillis() - 3L * 24L * 60L * 60L * 1000L;
            File[] files = dir.listFiles();
            if (files == null) return;
            for (File f : files) {
                if (f.lastModified() < edge) f.delete();
            }
        } catch (Throwable ignored) {
        }
    }

    /** Слушатель сенсора: один на процесс, регистрируется службой шагов. */
    static final class Listener implements SensorEventListener {

        private final Context ctx;

        Listener(Context ctx) {
            this.ctx = ctx.getApplicationContext();
        }

        @Override
        public void onSensorChanged(SensorEvent event) {
            if (event == null || event.values == null || event.values.length == 0) return;
            if (onReading(ctx, event.values[0])) {
                send(ctx, false, (ok, message, data) -> {
                });
            }
        }

        @Override
        public void onAccuracyChanged(Sensor sensor, int accuracy) {
            // не используется
        }
    }
}
