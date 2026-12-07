package ru.x1o.dsh;

import android.service.notification.NotificationListenerService;
import android.service.notification.StatusBarNotification;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Уведомления: агент видит, что пришло на телефон, и может смахнуть шторку.
 * Требует доступа к уведомлениям (настройки Android → «Доступ к уведомлениям»).
 */
public class NotificationAgent extends NotificationListenerService {

    private static final String TAG = "DshNotif";
    private static volatile NotificationAgent instance;

    public static boolean connected() {
        return instance != null;
    }

    @Override
    public void onListenerConnected() {
        instance = this;
        Log.i(TAG, "listener connected");
    }

    @Override
    public void onListenerDisconnected() {
        if (instance == this) instance = null;
        super.onListenerDisconnected();
    }

    @Override
    public void onDestroy() {
        if (instance == this) instance = null;
        super.onDestroy();
    }

    public static JSONArray list() {
        JSONArray out = new JSONArray();
        NotificationAgent agent = instance;
        if (agent == null) return out;
        StatusBarNotification[] items;
        try {
            items = agent.getActiveNotifications();
        } catch (Throwable t) {
            return out;
        }
        if (items == null) return out;
        for (StatusBarNotification sbn : items) {
            try {
                JSONObject o = new JSONObject();
                o.put("pkg", sbn.getPackageName());
                o.put("post", sbn.getPostTime());
                android.app.Notification n = sbn.getNotification();
                if (n != null) {
                    if (n.extras != null) {
                        CharSequence title = n.extras.getCharSequence(android.app.Notification.EXTRA_TITLE);
                        CharSequence text = n.extras.getCharSequence(android.app.Notification.EXTRA_TEXT);
                        if (title != null) o.put("title", title.toString());
                        if (text != null) o.put("text", text.toString());
                    }
                    if (n.getChannelId() != null) o.put("channel", n.getChannelId());
                }
                out.put(o);
            } catch (Throwable ignored) {
            }
        }
        return out;
    }

    public static int clearAll() {
        NotificationAgent agent = instance;
        if (agent == null) return -1;
        try {
            StatusBarNotification[] items = agent.getActiveNotifications();
            if (items == null) return 0;
            for (StatusBarNotification sbn : items) {
                agent.cancelNotification(sbn.getKey());
            }
            return items.length;
        } catch (Throwable t) {
            return -1;
        }
    }
}
