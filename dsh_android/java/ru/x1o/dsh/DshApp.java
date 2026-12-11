package ru.x1o.dsh;

import android.app.Application;
import android.util.Log;

/** Точка входа: журнал, обработчик падений и сэмплер метрик. */
public class DshApp extends Application {

    @Override
    public void onCreate() {
        super.onCreate();
        AppLog.init(this);
        // после перезапуска процесса токен MediaProjection недействителен —
        // разрешаем приложению снова спросить разрешение на захват экрана
        getSharedPreferences("dsh", MODE_PRIVATE).edit().putLong("proj_asked_at", 0L).apply();
        Metrics.start(this);
        // Health Connect: восстановить задание (переживает перезагрузку) и добрать
        // прошлый день, если синхронизация включена
        try {
            HealthSync.schedule(this);
            HealthSync.scheduleSoon(this);
            StepService.start(this);
        } catch (Throwable t) {
            AppLog.e("health", "start schedule failed", t);
        }
        final Thread.UncaughtExceptionHandler prev = Thread.getDefaultUncaughtExceptionHandler();
        Thread.setDefaultUncaughtExceptionHandler((thread, ex) -> {
            AppLog.e("crash", "uncaught in " + thread.getName(), ex);
            if (prev != null) prev.uncaughtException(thread, ex);
        });
        Log.i("Dsh", "application started " + AppInfo.VERSION);
    }
}
