package ru.x1o.dsh;

import android.content.Context;
import android.webkit.CookieManager;

import org.json.JSONObject;

import java.io.DataOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.UUID;

/**
 * Отправка файла в «папку обмена» x1o.ru (POST /ai/api/share/upload, multipart).
 *
 * Почему так: вкладывание в чат зависело от `input[type=file]`, которого в интерфейсе
 * нет до нажатия «прикрепить», и файл терялся. Папка обмена — тот же сервер, кука
 * входа уже есть у WebView, ограничение 4 ГБ, файл кладётся в /var/lib/x1o-share.
 */
public final class ShareUploader {

    public static final String URL_UPLOAD = "https://x1o.ru/ai/api/share/upload";

    public interface Callback {
        void done(boolean ok, String message);
    }

    private ShareUploader() {
    }

    public static void upload(final Context ctx, final File file, final Callback cb) {
        new Thread(() -> {
            long started = System.currentTimeMillis();
            HttpURLConnection conn = null;
            try {
                String boundary = "----dsh" + UUID.randomUUID().toString().replace("-", "");
                conn = (HttpURLConnection) new URL(URL_UPLOAD).openConnection();
                conn.setRequestMethod("POST");
                conn.setDoOutput(true);
                conn.setConnectTimeout(15000);
                conn.setReadTimeout(120000);
                conn.setRequestProperty("Content-Type", "multipart/form-data; boundary=" + boundary);
                String cookies = CookieManager.getInstance().getCookie("https://x1o.ru/ai/");
                if (cookies == null) cookies = CookieManager.getInstance().getCookie("https://x1o.ru/");
                if (cookies != null) conn.setRequestProperty("Cookie", cookies);

                long len = file.length();
                String head = "--" + boundary + "\r\n"
                        + "Content-Disposition: form-data; name=\"file\"; filename=\""
                        + file.getName().replace("\"", "") + "\"\r\n"
                        + "Content-Type: application/octet-stream\r\n\r\n";
                String tail = "\r\n--" + boundary + "--\r\n";
                byte[] headBytes = head.getBytes("UTF-8");
                byte[] tailBytes = tail.getBytes("UTF-8");
                // сервер читает multipart по Content-Length, поэтому длину считаем точно
                long total = headBytes.length + len + tailBytes.length;
                conn.setFixedLengthStreamingMode(total);
                try (DataOutputStream out = new DataOutputStream(
                        new java.io.BufferedOutputStream(conn.getOutputStream(), 64 * 1024))) {
                    out.write(headBytes);
                    try (FileInputStream in = new FileInputStream(file)) {
                        byte[] buf = new byte[128 * 1024];
                        int n;
                        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                    }
                    out.write(tailBytes);
                    out.flush();
                }

                int code = conn.getResponseCode();
                String body = readAll(code == 200 ? conn.getInputStream() : conn.getErrorStream());
                long ms = System.currentTimeMillis() - started;
                AppLog.i("share", "upload name=" + file.getName() + " size=" + len + "B code=" + code
                        + " ms=" + ms + " ok=" + (code == 200));
                if (code == 200) {
                    JSONObject j = new JSONObject(body);
                    boolean ok = j.optBoolean("ok", false);
                    cb.done(ok, ok ? "Файл в папке обмена: " + file.getName()
                            : "Сервер не принял файл: " + j.optString("error"));
                } else {
                    cb.done(false, "Сервер ответил " + code + (code == 302 ? " (нужен вход)" : ""));
                }
            } catch (Throwable t) {
                AppLog.e("share", "upload failed name=" + file.getName() + " size=" + file.length()
                        + "B ms=" + (System.currentTimeMillis() - started), t);
                cb.done(false, "Не удалось отправить: " + t.getMessage());
            } finally {
                if (conn != null) conn.disconnect();
            }
        }, "dsh-share-upload").start();
    }

    private static String readAll(java.io.InputStream in) {
        if (in == null) return "";
        try (java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream()) {
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            return out.toString("UTF-8");
        } catch (Throwable t) {
            return "";
        }
    }
}
