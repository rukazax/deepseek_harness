package ru.x1o.dsh;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;
import android.util.Log;

/**
 * Сторож моста: раз в 6 часов проверяет, жива ли foreground-служба, и поднимает её.
 *
 * Нужен из-за MagicOS/Honor: система может выгрузить службу даже с постоянным
 * уведомлением. Точный будильник не используем (Android 12+ запрещает запускать
 * foreground-службу из фона без исключения), поэтому попытка мягкая: не вышло —
 * служба поднимется при следующем открытии приложения или после перезагрузки.
 */
public class ControlWatchdog extends BroadcastReceiver {

    private static final String TAG = "DshWatchdog";
    private static final String ACTION = "ru.x1o.dsh.WATCHDOG";
    private static final long PERIOD_MS = 6L * 60L * 60L * 1000L;
    private static final int REQUEST = 7311;

    public static void schedule(Context context) {
        try {
            AlarmManager am = (AlarmManager) context.getSystemService(Context.ALARM_SERVICE);
            if (am == null) return;
            am.setInexactRepeating(AlarmManager.RTC_WAKEUP,
                    System.currentTimeMillis() + 15L * 60L * 1000L,
                    PERIOD_MS, pending(context));
        } catch (Throwable t) {
            Log.w(TAG, "schedule failed: " + t);
        }
    }

    /** Одна повторная попытка через delayMs (после загрузки системы). */
    public static void scheduleRetry(Context context, long delayMs) {
        try {
            AlarmManager am = (AlarmManager) context.getSystemService(Context.ALARM_SERVICE);
            if (am == null) return;
            am.set(AlarmManager.RTC_WAKEUP, System.currentTimeMillis() + delayMs, pending(context));
        } catch (Throwable t) {
            Log.w(TAG, "retry schedule failed: " + t);
        }
    }

    public static void cancel(Context context) {
        try {
            AlarmManager am = (AlarmManager) context.getSystemService(Context.ALARM_SERVICE);
            if (am != null) am.cancel(pending(context));
        } catch (Throwable ignored) {
        }
    }

    private static PendingIntent pending(Context context) {
        Intent intent = new Intent(context, ControlWatchdog.class).setAction(ACTION);
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= 23) flags |= PendingIntent.FLAG_IMMUTABLE;
        return PendingIntent.getBroadcast(context, REQUEST, intent, flags);
    }

    @Override
    public void onReceive(Context context, Intent intent) {
        try {
            SharedPreferences prefs = context.getSharedPreferences("dsh", Context.MODE_PRIVATE);
            String token = prefs.getString("ctrl_token", "");
            if (token.isEmpty()) return;
            if (ControlService.isRunning()) return;

            Intent service = new Intent(context, ControlService.class);
            if (Build.VERSION.SDK_INT >= 26) context.startForegroundService(service);
            else context.startService(service);
            Log.i(TAG, "service restarted by watchdog");
        } catch (Throwable t) {
            // Android 12+ может запретить старт из фона — не страшно, попробуем позже
            Log.w(TAG, "restart failed: " + t);
        }
    }
}
