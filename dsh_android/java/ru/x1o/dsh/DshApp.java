package ru.x1o.dsh;

import android.app.Application;
import android.util.Log;

/** Точка входа: журнал, обработчик падений и сэмплер метрик. */
public class DshApp extends Application {

    @Override
    public void onCreate() {
        super.onCreate();
        AppLog.init(this);
        Metrics.start(this);
        final Thread.UncaughtExceptionHandler prev = Thread.getDefaultUncaughtExceptionHandler();
        Thread.setDefaultUncaughtExceptionHandler((thread, ex) -> {
            AppLog.e("crash", "uncaught in " + thread.getName(), ex);
            if (prev != null) prev.uncaughtException(thread, ex);
        });
        Log.i("Dsh", "application started " + AppInfo.VERSION);
    }
}
