package ru.x1o.dsh;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.hardware.Sensor;
import android.hardware.SensorManager;
import android.os.Build;
import android.os.IBinder;

/**
 * Служба шагов: держит слушатель аппаратного счётчика, пока телефон в кармане.
 *
 * Почему foreground-служба: Android с 10-й версии не отдаёт показания сенсоров
 * приложению в фоне, а накопительный счётчик работает только пока слушатель
 * зарегистрирован. Уведомление «DSH: шаги» — цена такой работы.
 */
public class StepService extends Service {

    public static final String ACTION_START = "ru.x1o.dsh.STEPS_START";
    public static final String ACTION_STOP = "ru.x1o.dsh.STEPS_STOP";
    public static final String ACTION_SEND = "ru.x1o.dsh.STEPS_SEND";

    // Новый id канала: у старого dsh_steps бейдж был включён, а поведение
    // существующего канала после создания приложением не меняется.
    private static final String CHANNEL = "dsh_steps_quiet";
    private static final String LEGACY_CHANNEL = "dsh_steps";
    private static final int NOTIFICATION_ID = 7302;

    private SensorManager sensors;
    private Sensor counter;
    private StepCounter.Listener listener;

    private static volatile boolean running = false;

    public static boolean isRunning() {
        return running;
    }

    /** Запуск службы; безопасно вызывать из любого места (лишние вызовы игнорируются). */
    public static void start(Context ctx) {
        try {
            if (isRunning()) return;                    // служба уже работает — второй старт не нужен
            if (!StepCounter.enabled(ctx)) return;
            if (!StepCounter.permissionGranted(ctx)) {  // без разрешения служба смысла не имеет
                AppLog.w("steps", "старт отменён: нет ACTIVITY_RECOGNITION");
                return;
            }
            if (!StepCounter.sensorPresent(ctx)) {
                AppLog.w("steps", "на телефоне нет счётчика TYPE_STEP_COUNTER");
                return;
            }
            Intent i = new Intent(ctx, StepService.class).setAction(ACTION_START);
            if (Build.VERSION.SDK_INT >= 26) ctx.startForegroundService(i);
            else ctx.startService(i);
        } catch (Throwable t) {
            AppLog.e("steps", "служба шагов не запустилась", t);
        }
    }

    public static void stop(Context ctx) {
        try {
            ctx.stopService(new Intent(ctx, StepService.class));
        } catch (Throwable ignored) {
        }
    }

    @Override
    public void onCreate() {
        super.onCreate();
        running = true;
        channel();
        // тип задаём явно: иначе система наследует типы других служб приложения
        if (Build.VERSION.SDK_INT >= 34) {
            // dataSync на Android 15+ ограничен 6 ч/24 ч (onTimeout → стоп) — шагам он не нужен
            try {
                startForeground(NOTIFICATION_ID, notification(0),
                        android.content.pm.ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
            } catch (Throwable t) {
                startForeground(NOTIFICATION_ID, notification(0),
                        android.content.pm.ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
            }
        } else if (Build.VERSION.SDK_INT >= 29) {
            startForeground(NOTIFICATION_ID, notification(0),
                    android.content.pm.ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        } else {
            startForeground(NOTIFICATION_ID, notification(0));
        }
    }

    @Override
    public void onTimeout(int startId, int fgsType) {
        AppLog.w("steps", "onTimeout type=" + fgsType + " — служба шагов остановлена системой");
        shutdown();
        super.onTimeout(startId, fgsType);
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        String action = intent == null ? ACTION_START : String.valueOf(intent.getAction());
        if (ACTION_STOP.equals(action)) {
            shutdown();
            return START_NOT_STICKY;
        }
        if (ACTION_SEND.equals(action)) {
            StepCounter.send(this, true, (ok, message, data) -> {
            });
        }
        if (!StepCounter.enabled(this) || !StepCounter.permissionGranted(this)) {
            AppLog.w("steps", "служба не нужна: сбор выключен или нет разрешения");
            shutdown();
            return START_NOT_STICKY;
        }
        register();
        refresh();
        return START_STICKY;
    }

    private void register() {
        try {
            if (listener != null) return;
            if (!StepCounter.permissionGranted(this)) {
                AppLog.w("steps", "нет разрешения ACTIVITY_RECOGNITION — сенсор не читается");
                return;
            }
            sensors = (SensorManager) getSystemService(Context.SENSOR_SERVICE);
            if (sensors == null) return;
            counter = sensors.getDefaultSensor(Sensor.TYPE_STEP_COUNTER);
            if (counter == null) {
                AppLog.w("steps", "счётчик шагов недоступен");
                return;
            }
            listener = new StepCounter.Listener(this);
            boolean ok = sensors.registerListener(listener, counter,
                    SensorManager.SENSOR_DELAY_NORMAL, 0);
            AppLog.i("steps", "слушатель счётчика " + (ok ? "зарегистрирован" : "не принят"));
        } catch (Throwable t) {
            AppLog.e("steps", "регистрация слушателя не удалась", t);
        }
    }

    private void refresh() {
        try {
            NotificationManager nm =
                    (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
            if (nm != null) {
                nm.notify(NOTIFICATION_ID,
                        notification(StepCounter.snapshot(this).optLong("today", 0L)));
            }
        } catch (Throwable ignored) {
        }
    }

    /** Быстрая остановка: убираем foreground и гасим службу (Android 15 требует уложиться в 5 с). */
    private void shutdown() {
        try {
            if (Build.VERSION.SDK_INT >= 24) stopForeground(STOP_FOREGROUND_REMOVE);
            else stopForeground(true);
        } catch (Throwable ignored) {
        }
        stopSelf();
    }

    @Override
    public void onDestroy() {
        running = false;
        try {
            if (sensors != null && listener != null) sensors.unregisterListener(listener);
        } catch (Throwable ignored) {
        }
        AppLog.i("steps", "служба шагов остановлена");
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    // ------------------------------------------------------------ уведомление

    private void channel() {
        try {
            NotificationManager nm =
                    (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
            if (nm == null || Build.VERSION.SDK_INT < 26) return;
            nm.deleteNotificationChannel(LEGACY_CHANNEL);
            NotificationChannel ch = new NotificationChannel(CHANNEL, "Шаги (Health Connect)",
                    NotificationManager.IMPORTANCE_MIN);
            ch.setDescription("Счётчик шагов для дневника здоровья");
            ch.setShowBadge(false);
            nm.createNotificationChannel(ch);
        } catch (Throwable ignored) {
        }
    }

    private Notification notification(long steps) {
        PendingIntent open = PendingIntent.getActivity(this, 0,
                new Intent(this, MainActivity.class),
                PendingIntent.FLAG_UPDATE_CURRENT
                        | (Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0));
        String text = steps > 0 ? "сегодня " + steps + " шагов · отправка в дневник x1o.ru"
                : "счётчик шагов работает, данных пока нет";
        Notification.Builder b = Build.VERSION.SDK_INT >= 26
                ? new Notification.Builder(this, CHANNEL)
                : new Notification.Builder(this);
        return b.setContentTitle("DSH: шаги")
                .setContentText(text)
                .setSmallIcon(android.R.drawable.ic_menu_mylocation)
                .setContentIntent(open)
                .setOngoing(true)
                .build();
    }
}
