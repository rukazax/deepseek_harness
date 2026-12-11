package ru.x1o.dsh;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;
import android.util.Log;

/**
 * Поднимает мост после перезагрузки телефона и после обновления APK.
 *
 * Раньше служба оживала только при открытии приложения: Honor с агрессивной
 * экономией батареи выгружал foreground-службу, и телефон молча выпадал из
 * моста (`phone status` → online: false). Теперь при загрузке системы и после
 * обновления пакета служба стартует сама, если токен уже сохранён.
 */
public class BootReceiver extends BroadcastReceiver {

    private static final String TAG = "DshBoot";

    @Override
    public void onReceive(Context context, Intent intent) {
        try {
            String action = intent == null ? "" : String.valueOf(intent.getAction());
            if (!Intent.ACTION_BOOT_COMPLETED.equals(action)
                    && !Intent.ACTION_LOCKED_BOOT_COMPLETED.equals(action)
                    && !Intent.ACTION_MY_PACKAGE_REPLACED.equals(action)
                    && !"android.intent.action.QUICKBOOT_POWERON".equals(action)) {
                return;
            }
            SharedPreferences prefs = context.getSharedPreferences("dsh", Context.MODE_PRIVATE);
            String token = prefs.getString("ctrl_token", "");
            boolean autostart = prefs.getBoolean("ctrl_autostart", false) || !token.isEmpty();
            ControlWatchdog.schedule(context);
            try {
                HealthSync.schedule(context);
                HealthSync.scheduleSoon(context);
                StepService.start(context);
            } catch (Throwable t) {
                Log.w(TAG, "health schedule failed: " + t);
            }
            if (!autostart) return;

            // after boot: только dataSync, без mediaProjection — иначе Android 15/16
            // отклоняет запуск foreground-службы и мост молча пропадает
            Intent service = new Intent(context, ControlService.class)
                    .putExtra(ControlService.EXTRA_BOOT, true);
            try {
                if (Build.VERSION.SDK_INT >= 26) context.startForegroundService(service);
                else context.startService(service);
                Log.i(TAG, "control service started after " + action);
            } catch (Throwable t) {
                Log.w(TAG, "boot start rejected: " + t);
            }
            // страховка: одна повторная попытка через 2 минуты (система бывает занята)
            ControlWatchdog.scheduleRetry(context, 2L * 60L * 1000L);
        } catch (Throwable t) {
            Log.w(TAG, "boot start failed: " + t);
        }
    }
}
