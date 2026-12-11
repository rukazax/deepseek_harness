package ru.x1o.dsh;

import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ActivityInfo;
import android.content.pm.PackageInfo;
import android.content.pm.ResolveInfo;
import android.health.connect.AggregateRecordsRequest;
import android.health.connect.AggregateRecordsResponse;
import android.health.connect.HealthConnectException;
import android.health.connect.HealthConnectManager;
import android.health.connect.HealthPermissions;
import android.health.connect.LocalTimeRangeFilter;
import android.health.connect.ReadRecordsRequestUsingFilters;
import android.health.connect.ReadRecordsResponse;
import android.health.connect.TimeInstantRangeFilter;
import android.health.connect.TimeRangeFilter;
import android.health.connect.datatypes.ActiveCaloriesBurnedRecord;
import android.health.connect.datatypes.AggregationType;
import android.health.connect.datatypes.DistanceRecord;
import android.health.connect.datatypes.HeartRateRecord;
import android.health.connect.datatypes.OxygenSaturationRecord;
import android.health.connect.datatypes.RestingHeartRateRecord;
import android.health.connect.datatypes.SleepSessionRecord;
import android.health.connect.datatypes.StepsRecord;
import android.health.connect.datatypes.TotalCaloriesBurnedRecord;
import android.health.connect.datatypes.units.Energy;
import android.health.connect.datatypes.units.Length;
import android.os.Build;
import android.os.OutcomeReceiver;

import org.json.JSONArray;
import org.json.JSONArray;
import org.json.JSONObject;

import java.time.Instant;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executor;
import java.util.concurrent.TimeUnit;

/**
 * Чтение данных здоровья из Health Connect (платформенный API Android 14+, API 34).
 *
 * Почему платформенный API, а не androidx.health.connect:клиент собирается без Gradle,
 * поэтому AAR-зависимости не подключаются. Классы android.health.connect входят в
 * публичный android.jar, начиная с API 34 — на телефоне (Android 16, sdk 37) они есть.
 *
 * ВАЖНО: этот класс — единственное место, где упоминается android.health.connect,
 * и он загружается только после проверки {@link #supported(Context)}. На старых
 * телефонах класс не грузится и приложение работает как обычно.
 */
final class HealthAgent {

    /** Разрешения, которые запрашиваем: шаги, сон, пульс, SpO2, калории + фон. */
    static final String[] PERMISSIONS = {
            HealthPermissions.READ_STEPS,
            HealthPermissions.READ_SLEEP,
            HealthPermissions.READ_RESTING_HEART_RATE,
            HealthPermissions.READ_HEART_RATE,
            HealthPermissions.READ_OXYGEN_SATURATION,
            HealthPermissions.READ_TOTAL_CALORIES_BURNED,
            HealthPermissions.READ_ACTIVE_CALORIES_BURNED,
            HealthPermissions.READ_DISTANCE,
            HealthPermissions.READ_HEALTH_DATA_IN_BACKGROUND,
    };

    /** Имена разрешений для интерфейса: короткое имя → permission. */
    static final String[][] PERMISSION_LABELS = {
            {"Шаги", HealthPermissions.READ_STEPS},
            {"Сон", HealthPermissions.READ_SLEEP},
            {"Пульс покоя", HealthPermissions.READ_RESTING_HEART_RATE},
            {"Пульс", HealthPermissions.READ_HEART_RATE},
            {"SpO2", HealthPermissions.READ_OXYGEN_SATURATION},
            {"Калории", HealthPermissions.READ_TOTAL_CALORIES_BURNED},
            {"Активные калории", HealthPermissions.READ_ACTIVE_CALORIES_BURNED},
            {"Расстояние", HealthPermissions.READ_DISTANCE},
            {"Чтение в фоне", HealthPermissions.READ_HEALTH_DATA_IN_BACKGROUND},
    };

    private static final Executor DIRECT = Runnable::run;

    private HealthAgent() {
    }

    /** Health Connect есть только с Android 14 (API 34) и когда служба реально отвечает. */
    static boolean supported(Context ctx) {
        if (Build.VERSION.SDK_INT < 34) return false;
        try {
            return ctx.getSystemService(HealthConnectManager.class) != null;
        } catch (Throwable t) {
            return false;
        }
    }

    static HealthConnectManager manager(Context ctx) {
        return ctx.getSystemService(HealthConnectManager.class);
    }

    static boolean granted(Context ctx, String permission) {
        if (Build.VERSION.SDK_INT < 34) return false;
        try {
            return ctx.checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED;
        } catch (Throwable t) {
            return false;
        }
    }

    // ------------------------------------------------- экраны выдачи разрешений

    /** Документированный экран «разрешения Health Connect для этого приложения». */
    static Intent manageIntent(Context ctx) {
        return new Intent("android.health.connect.action.MANAGE_HEALTH_PERMISSIONS")
                .putExtra(Intent.EXTRA_PACKAGE_NAME, ctx.getPackageName())
                .addCategory("android.intent.category.HEALTH_PERMISSIONS")
                .addCategory(Intent.CATEGORY_DEFAULT);
    }

    /** Экран запроса разрешений из клиентской библиотеки Health Connect (Android 13 и ниже). */
    static Intent requestIntent(Context ctx) {
        Intent i = new Intent("androidx.health.ACTION_REQUEST_PERMISSIONS");
        i.putExtra("androidx.health.EXTRA_PERMISSIONS", PERMISSIONS);
        i.putExtra(Intent.EXTRA_PACKAGE_NAME, ctx.getPackageName());
        return i;
    }

    static Intent settingsIntent() {
        return new Intent("android.health.connect.action.HEALTH_CONNECT_SETTINGS");
    }

    /**
     * Какие экраны Health Connect есть на телефоне.
     *
     * Нужно, потому что на Honor модуль «Здоровье и спорт» не показывается по
     * requestPermissions и экран приходится открывать намерением — важно видеть,
     * что именно резолвится, а не гадать.
     */
    static JSONObject intents(Context ctx) {
        JSONObject o = new JSONObject();
        put(o, ctx, "manage", manageIntent(ctx));
        put(o, ctx, "request", requestIntent(ctx));
        put(o, ctx, "settings", settingsIntent());
        put(o, ctx, "manage_default", new Intent(
                "android.health.connect.action.MANAGE_HEALTH_PERMISSIONS")
                .addCategory(Intent.CATEGORY_DEFAULT));
        put(o, ctx, "request_default", new Intent(
                "androidx.health.ACTION_REQUEST_PERMISSIONS")
                .addCategory(Intent.CATEGORY_DEFAULT));
        String[] probes = {
                "android.health.connect.action.MANAGE_HEALTH_DATA",
                "android.health.connect.action.HEALTH_CONNECT_SETTINGS",
                "androidx.health.ACTION_SHOW_PERMISSIONS_RATIONALE",
                "android.health.connect.action.HEALTH_CONNECT_SUPPORTED",
                "com.google.android.healthconnect.controller.action.MANAGE_PERMISSIONS",
        };
        JSONObject probe = new JSONObject();
        for (String action : probes) {
            put(probe, ctx, action, new Intent(action).addCategory(Intent.CATEGORY_DEFAULT));
        }
        try {
            o.put("probes", probe);
        } catch (Throwable ignored) {
        }
        try {
            o.put("controller_installed",
                    ctx.getPackageManager().getPackageInfo(
                            "com.google.android.healthconnect.controller", 0) != null);
            o.put("controller_activities", activities(ctx));
        } catch (Throwable t) {
            try {
                o.put("controller_installed", false);
            } catch (Throwable ignored) {
            }
        }
        return o;
    }

    /**
     * Что умеет модуль «Здоровье и спорт»: имена активностей и их действия.
     *
     * На Honor экран разрешений не открывается документированными намерениями,
     * поэтому смотрим состав модуля напрямую — по нему видно, какие действия
     * он готов принять.
     */
    private static JSONArray activities(Context ctx) {
        JSONArray out = new JSONArray();
        try {
            PackageInfo pi = ctx.getPackageManager().getPackageInfo(
                    "com.google.android.healthconnect.controller",
                    PackageManager.GET_ACTIVITIES);
            if (pi.activities == null) return out;
            for (ActivityInfo ai : pi.activities) {
                StringBuilder sb = new StringBuilder(ai.name.replace(
                        "com.google.android.healthconnect.controller.", ""));
                if (ai.exported) sb.append(" [exp");
                else sb.append(" [no");
                sb.append("]");
                if (ai.permission != null) sb.append(" perm=").append(ai.permission);
                out.put(sb.toString());
            }
        } catch (Throwable t) {
            try {
                out.put("ошибка: " + t.getMessage());
            } catch (Throwable ignored) {
            }
        }
        return out;
    }

    private static void put(JSONObject o, Context ctx, String key, Intent intent) {
        try {
            ResolveInfo ri = ctx.getPackageManager().resolveActivity(intent, 0);
            o.put(key, ri == null || ri.activityInfo == null ? ""
                    : ri.activityInfo.packageName + "/" + ri.activityInfo.name);
        } catch (Throwable t) {
            try {
                o.put(key, "ошибка: " + t.getMessage());
            } catch (Throwable ignored) {
            }
        }
    }

    /** Сколько разрешений уже выдано и сколько не хватает (для интерфейса). */
    static JSONObject status(Context ctx) {
        JSONObject o = new JSONObject();
        try {
            o.put("sdk", Build.VERSION.SDK_INT);
            o.put("supported", supported(ctx));
            JSONArray granted = new JSONArray();
            JSONArray missing = new JSONArray();
            for (String[] pair : PERMISSION_LABELS) {
                if (granted(ctx, pair[1])) granted.put(pair[0]);
                else missing.put(pair[0]);
            }
            o.put("granted", granted);
            o.put("missing", missing);
            o.put("ready", missing.length() == 0);
            o.put("intents", intents(ctx));
        } catch (Throwable ignored) {
        }
        return o;
    }

    // ---------------------------------------------------------------- чтение дня

    /**
     * Собирает показатели за локальные сутки {@code day}.
     *
     * Сон считается по пересечению с окном «день − 1 12:00 … день 12:00»: так в сегодняшнюю
     * запись попадает прошлая ночь, а не полночь. Остальные показатели — по календарным суткам.
     */
    static JSONObject readDay(Context ctx, LocalDate day) throws Exception {
        HealthConnectManager mgr = manager(ctx);
        if (mgr == null) throw new IllegalStateException("Health Connect недоступен");

        ZoneId zone = ZoneId.systemDefault();
        LocalDateTime start = day.atStartOfDay();
        LocalDateTime end = day.plusDays(1).atStartOfDay();
        TimeRangeFilter dayFilter = new LocalTimeRangeFilter.Builder()
                .setStartTime(start).setEndTime(end).build();

        JSONObject o = new JSONObject();
        o.put("date", day.toString());
        o.put("source", "health-connect");
        o.put("generated_at", AppLog.now());

        Long steps = aggregate(mgr, dayFilter, StepsRecord.STEPS_COUNT_TOTAL);
        if (steps != null && steps > 0) o.put("steps", steps);

        Energy kcal = aggregate(mgr, dayFilter, TotalCaloriesBurnedRecord.ENERGY_TOTAL);
        if (kcal == null || kcal.getInCalories() <= 0) {
            kcal = aggregate(mgr, dayFilter, ActiveCaloriesBurnedRecord.ACTIVE_CALORIES_TOTAL);
        }
        if (kcal != null && kcal.getInCalories() > 0) {
            o.put("calories", Math.round(kcal.getInCalories()));
        }

        Length dist = aggregate(mgr, dayFilter, DistanceRecord.DISTANCE_TOTAL);
        if (dist != null && dist.getInMeters() > 0) {
            o.put("distance_km", Math.round(dist.getInMeters() / 100.0) / 10.0);
        }

        Long rest = aggregate(mgr, dayFilter, RestingHeartRateRecord.BPM_AVG);
        Long hrAvg = aggregate(mgr, dayFilter, HeartRateRecord.BPM_AVG);
        Long hrMin = aggregate(mgr, dayFilter, HeartRateRecord.BPM_MIN);
        Long hrMax = aggregate(mgr, dayFilter, HeartRateRecord.BPM_MAX);
        if (hrAvg != null && hrAvg > 0) o.put("hr_avg", hrAvg);
        if (hrMin != null && hrMin > 0) o.put("hr_min", hrMin);
        if (hrMax != null && hrMax > 0) o.put("hr_max", hrMax);
        Long pulseRest = (rest != null && rest > 0) ? rest : hrMin;
        if (pulseRest != null && pulseRest > 0) o.put("hr_rest", pulseRest);

        double sleepH = sleepHours(ctx, mgr, day, zone);
        if (sleepH > 0) o.put("sleep_h", Math.round(sleepH * 10.0) / 10.0);

        Double spo2 = spo2Average(mgr, dayFilter);
        if (spo2 != null && spo2 > 0) o.put("spo2", Math.round(spo2));

        return o;
    }

    /**
     * Часы сна: сумма пересечений сеансов с окном.
     *
     * Стадии (STAGE_TYPE_*) в публичном SDK не объявлены, поэтому считаем по границам
     * сеанса: короткие пробуждения внутри ночи попадут в сумму, зато значение никогда
     * не окажется нулевым из-за незнакомого типа стадии.
     */
    private static double sleepHours(Context ctx, HealthConnectManager mgr, LocalDate day, ZoneId zone)
            throws Exception {
        Instant from = day.minusDays(1).atTime(12, 0).atZone(zone).toInstant();
        Instant to = day.atTime(12, 0).atZone(zone).toInstant();
        ReadRecordsRequestUsingFilters<SleepSessionRecord> req =
                new ReadRecordsRequestUsingFilters.Builder<>(SleepSessionRecord.class)
                        .setTimeRangeFilter(new TimeInstantRangeFilter.Builder()
                                .setStartTime(from).setEndTime(to).build())
                        .setPageSize(100)
                        .build();
        ReadRecordsResponse<SleepSessionRecord> resp = await(
                r -> mgr.readRecords(req, DIRECT, r));
        if (resp == null) return 0;

        long totalMs = 0;
        for (SleepSessionRecord rec : resp.getRecords()) {
            totalMs += overlap(rec.getStartTime(), rec.getEndTime(), from, to);
        }
        return totalMs / 3600000.0;
    }

    private static long overlap(Instant aStart, Instant aEnd, Instant bStart, Instant bEnd) {
        if (aStart == null || aEnd == null) return 0;
        long s = Math.max(aStart.toEpochMilli(), bStart.toEpochMilli());
        long e = Math.min(aEnd.toEpochMilli(), bEnd.toEpochMilli());
        return Math.max(0, e - s);
    }

    /** Средний SpO2 за сутки (у OxygenSaturationRecord нет агрегата — читаем записи). */
    private static Double spo2Average(HealthConnectManager mgr, TimeRangeFilter filter) throws Exception {
        ReadRecordsRequestUsingFilters<OxygenSaturationRecord> req =
                new ReadRecordsRequestUsingFilters.Builder<>(OxygenSaturationRecord.class)
                        .setTimeRangeFilter(filter)
                        .setPageSize(200)
                        .build();
        ReadRecordsResponse<OxygenSaturationRecord> resp = await(r -> mgr.readRecords(req, DIRECT, r));
        if (resp == null || resp.getRecords().isEmpty()) return null;
        double sum = 0;
        int n = 0;
        for (OxygenSaturationRecord rec : resp.getRecords()) {
            if (rec.getPercentage() == null) continue;
            double v = rec.getPercentage().getValue();
            if (v <= 0) continue;
            // единица измерения — доля (0..1) либо проценты, в зависимости от источника
            if (v <= 1.5) v *= 100.0;
            sum += v;
            n++;
        }
        return n == 0 ? null : sum / n;
    }

    private static <T> T aggregate(HealthConnectManager mgr, TimeRangeFilter filter,
                                   AggregationType<T> type) throws Exception {
        AggregateRecordsRequest<T> req = new AggregateRecordsRequest.Builder<T>(filter)
                .addAggregationType(type)
                .build();
        AggregateRecordsResponse<T> resp = await(r -> mgr.aggregate(req, DIRECT, r));
        return resp == null ? null : resp.get(type);
    }

    // ------------------------------------------------------- ожидание ответа IPC

    private interface Call<T> {
        void run(OutcomeReceiver<T, HealthConnectException> receiver) throws Exception;
    }

    @SuppressWarnings("unchecked")
    private static <T> T await(Call<T> call) throws Exception {
        final Object[] box = new Object[1];
        final Throwable[] err = new Throwable[1];
        final CountDownLatch latch = new CountDownLatch(1);
        OutcomeReceiver<T, HealthConnectException> receiver =
                new OutcomeReceiver<T, HealthConnectException>() {
                    @Override
                    public void onResult(T result) {
                        box[0] = result;
                        latch.countDown();
                    }

                    @Override
                    public void onError(HealthConnectException e) {
                        err[0] = e;
                        latch.countDown();
                    }
                };
        call.run(receiver);
        if (!latch.await(20, TimeUnit.SECONDS)) {
            throw new IllegalStateException("Health Connect не ответил за 20 с");
        }
        if (err[0] != null) throw new IllegalStateException(String.valueOf(err[0].getMessage()));
        return (T) box[0];
    }
}
