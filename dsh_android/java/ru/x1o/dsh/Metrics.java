package ru.x1o.dsh;

import android.app.ActivityManager;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.BatteryManager;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.Process;

/**
 * Метрики нагрузки: раз в минуту (в фоне — раз в 5 минут) пишем в журнал
 * PSS, %CPU процесса, трафик приложения, заряд и температуру батареи.
 * Строка: METRICS | pss=..KB cpu=..% rx=..B tx=..B batt=..% temp=..C screen=on|off
 */
public final class Metrics {

    private static final long ACTIVE_MS = 60_000L;
    private static final long IDLE_MS = 300_000L;

    private static Handler handler;
    private static Runnable task;
    private static long lastCpuMs = -1;
    private static long lastAt = 0;
    private static long lastRx = -1;
    private static long lastTx = -1;

    private Metrics() {
    }

    public static void start(final Context ctx) {
        if (handler != null) return;
        handler = new Handler(Looper.getMainLooper());
        task = new Runnable() {
            @Override
            public void run() {
                try {
                    sample(ctx.getApplicationContext());
                } catch (Throwable ignored) {
                }
                if (handler != null) handler.postDelayed(this, isScreenOn(ctx) ? ACTIVE_MS : IDLE_MS);
            }
        };
        handler.postDelayed(task, 5_000L);
    }

    public static void stop() {
        if (handler != null && task != null) handler.removeCallbacks(task);
        handler = null;
        task = null;
    }

    private static boolean isScreenOn(Context ctx) {
        try {
            PowerManager pm = (PowerManager) ctx.getSystemService(Context.POWER_SERVICE);
            return pm == null || pm.isInteractive();
        } catch (Throwable t) {
            return true;
        }
    }

    private static void sample(Context ctx) {
        long now = System.currentTimeMillis();
        long cpuMs = readCpuMs();
        String cpu = "-";
        if (lastCpuMs >= 0 && lastAt > 0) {
            long dt = Math.max(1, now - lastAt);
            long dc = Math.max(0, cpuMs - lastCpuMs);
            cpu = String.format(java.util.Locale.US, "%.1f", dc * 100.0 / dt);
        }
        lastCpuMs = cpuMs;
        lastAt = now;

        int pssKb = -1;
        try {
            ActivityManager am = (ActivityManager) ctx.getSystemService(Context.ACTIVITY_SERVICE);
            if (am != null) {
                android.os.Debug.MemoryInfo[] mi = am.getProcessMemoryInfo(new int[]{Process.myPid()});
                if (mi != null && mi.length > 0) pssKb = mi[0].getTotalPss();
            }
        } catch (Throwable ignored) {
        }

        long rx = -1, tx = -1;
        try {
            int uid = Process.myUid();
            long r = android.net.TrafficStats.getUidRxBytes(uid);
            long t = android.net.TrafficStats.getUidTxBytes(uid);
            if (r >= 0 && t >= 0) {
                if (lastRx >= 0) {
                    rx = Math.max(0, r - lastRx);
                    tx = Math.max(0, t - lastTx);
                }
                lastRx = r;
                lastTx = t;
            }
        } catch (Throwable ignored) {
        }

        int level = -1;
        float temp = Float.NaN;
        try {
            Intent b = ctx.registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
            if (b != null) {
                int l = b.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
                int scale = b.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
                if (l >= 0 && scale > 0) level = l * 100 / scale;
                int t = b.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, Integer.MIN_VALUE);
                if (t != Integer.MIN_VALUE) temp = t / 10f;
            }
        } catch (Throwable ignored) {
        }

        if ("-".equals(cpu)) cpu = "0.0";
        if (rx < 0) { rx = 0; tx = 0; }
        String line = "pss=" + pssKb + "KB cpu=" + cpu + "% rx=" + rx + "B tx=" + tx + "B batt="
                + level + "% temp=" + (Float.isNaN(temp) ? "-" : String.format(java.util.Locale.US, "%.1f", temp))
                + "C screen=" + (isScreenOn(ctx) ? "on" : "off");
        AppLog.i("metrics", line);
    }

    private static long readCpuMs() {
        try {
            java.io.BufferedReader r = new java.io.BufferedReader(
                    new java.io.FileReader("/proc/self/stat"));
            String line = r.readLine();
            r.close();
            if (line == null) return 0;
            String[] parts = line.substring(line.lastIndexOf(')') + 2).split(" ");
            long utime = Long.parseLong(parts[11]);
            long stime = Long.parseLong(parts[12]);
            long ticks = utime + stime;
            return ticks * 10L;                      // USER_HZ = 100
        } catch (Throwable t) {
            return 0;
        }
    }
}
