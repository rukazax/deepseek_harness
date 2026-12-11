package ru.x1o.dsh;

import android.content.Context;
import android.util.Log;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.TimeZone;

/**
 * Файловый журнал приложения: files/logs/app-YYYYMMDD.log.
 *
 * Формат строки: 2026-12-10T04:15:00+03:00 | INFO | TAG | сообщение
 * Ротация: файл до 2 МБ, всего не больше 7 файлов, записи старше 7 дней удаляются
 * при старте (недельный сброс). Журнал читается скриптом на сервере, поэтому
 * формат стабилен и без переводов строк внутри сообщения.
 */
public final class AppLog {

    private static final String DIR = "logs";
    private static final long MAX_FILE = 2L * 1024L * 1024L;
    private static final int MAX_FILES = 7;
    private static final long MAX_AGE_MS = 7L * 24L * 60L * 60L * 1000L;

    private static final Object LOCK = new Object();
    private static final SimpleDateFormat TS = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ssXXX", Locale.US);

    private static Context app;
    private static boolean ready = false;

    private AppLog() {
    }

    public static void init(Context ctx) {
        synchronized (LOCK) {
            app = ctx.getApplicationContext();
            ready = true;
            TS.setTimeZone(TimeZone.getDefault());
            cleanupOld();
        }
        i("app", "start version=" + AppInfo.VERSION + " code=" + versionCode());
    }

    public static int versionCode() {
        try {
            return app.getPackageManager().getPackageInfo(app.getPackageName(), 0).versionCode;
        } catch (Throwable t) {
            return 0;
        }
    }

    /** Текущее время в том же формате, что и строки журнала (ISO 8601 со смещением). */
    public static String now() {
        return TS.format(new Date());
    }

    public static void i(String tag, String msg) {
        write("INFO", tag, msg);
    }

    public static void w(String tag, String msg) {
        write("WARN", tag, msg);
    }

    public static void e(String tag, String msg) {
        write("ERROR", tag, msg);
        Log.e("Dsh/" + tag, String.valueOf(msg));
    }

    public static void e(String tag, String msg, Throwable t) {
        StringBuilder sb = new StringBuilder(msg == null ? "" : msg);
        if (t != null) {
            sb.append(" :: ").append(t.getClass().getSimpleName()).append(": ").append(t.getMessage());
            StackTraceElement[] st = t.getStackTrace();
            for (int i = 0; i < Math.min(6, st.length); i++) {
                sb.append(" <- ").append(st[i].toString());
            }
        }
        e(tag, sb.toString());
    }

    private static void write(String level, String tag, String msg) {
        synchronized (LOCK) {
            if (!ready || app == null) return;
            String line = TS.format(new Date()) + " | " + level + " | " + tag + " | "
                    + String.valueOf(msg).replace('\n', ' ') + "\n";
            try {
                File f = currentFile();
                if (f.length() > MAX_FILE) {
                    f = roll();
                }
                try (FileOutputStream out = new FileOutputStream(f, true)) {
                    out.write(line.getBytes("UTF-8"));
                }
            } catch (Throwable ignored) {
            }
        }
    }

    private static File dir() {
        File d = new File(app.getFilesDir(), DIR);
        if (!d.exists()) d.mkdirs();
        return d;
    }

    private static String day() {
        return new SimpleDateFormat("yyyyMMdd", Locale.US).format(new Date());
    }

    private static File currentFile() {
        return new File(dir(), "app-" + day() + ".log");
    }

    /** При превышении 2 МБ текущий файл переименовывается, запись продолжается в новый. */
    private static File roll() throws IOException {
        File f = currentFile();
        File rolled = new File(dir(), "app-" + day() + "-" + System.currentTimeMillis() + ".log");
        if (!f.renameTo(rolled)) {
            try (FileOutputStream ignored = new FileOutputStream(f, false)) {
                // если переименовать нельзя — просто обнуляем
            }
        }
        return currentFile();
    }

    /** Недельный сброс: старше 7 дней или больше 7 файлов — удаляем лишнее. */
    public static void cleanupOld() {
        try {
            File[] files = dir().listFiles();
            if (files == null || files.length == 0) return;
            List<File> logs = new ArrayList<>();
            for (File f : files) {
                if (f.isFile() && f.getName().endsWith(".log")) logs.add(f);
            }
            long now = System.currentTimeMillis();
            for (File f : logs) {
                if (now - f.lastModified() > MAX_AGE_MS) f.delete();
            }
            logs.clear();
            for (File f : files) {
                if (f.isFile() && f.getName().endsWith(".log")) logs.add(f);
            }
            logs.sort(Comparator.comparingLong(File::lastModified));
            while (logs.size() > MAX_FILES) {
                File oldest = logs.remove(0);
                oldest.delete();
            }
        } catch (Throwable t) {
            Log.w("Dsh/AppLog", "cleanup failed: " + t);
        }
    }

    public static long totalSize() {
        long sum = 0;
        File[] files = dir().listFiles();
        if (files != null) {
            for (File f : files) {
                if (f.isFile() && f.getName().endsWith(".log")) sum += f.length();
            }
        }
        return sum;
    }

    public static int fileCount() {
        File[] files = dir().listFiles();
        int n = 0;
        if (files != null) {
            for (File f : files) {
                if (f.isFile() && f.getName().endsWith(".log")) n++;
            }
        }
        return n;
    }

    public static String describe() {
        long kb = totalSize() / 1024;
        return fileCount() + " файл(ов), " + kb + " КБ";
    }

    /** Все строки журнала одним текстом (для шаринга и просмотра). */
    public static String dump() {
        StringBuilder sb = new StringBuilder();
        File[] files = dir().listFiles();
        if (files == null) return "";
        List<File> logs = new ArrayList<>(Arrays.asList(files));
        logs.sort(Comparator.comparingLong(File::lastModified));
        for (File f : logs) {
            if (!f.isFile() || !f.getName().endsWith(".log")) continue;
            sb.append("=== ").append(f.getName()).append(" ===\n");
            try (java.io.FileInputStream in = new java.io.FileInputStream(f)) {
                byte[] buf = new byte[64 * 1024];
                int n;
                while ((n = in.read(buf)) > 0) sb.append(new String(buf, 0, n, "UTF-8"));
            } catch (Throwable ignored) {
            }
            sb.append('\n');
        }
        return sb.toString();
    }

    /** Копия журнала в cache/logs-<дата>.txt — её отдаём в шаринг. */
    public static File export() throws IOException {
        File out = new File(app.getCacheDir(), "dsh-logs-" + day() + ".txt");
        try (FileOutputStream os = new FileOutputStream(out)) {
            os.write(dump().getBytes("UTF-8"));
        }
        return out;
    }

    public static void clear() {
        File[] files = dir().listFiles();
        if (files == null) return;
        for (File f : files) {
            if (f.isFile() && f.getName().endsWith(".log")) f.delete();
        }
        i("app", "журнал очищен вручную");
    }
}
