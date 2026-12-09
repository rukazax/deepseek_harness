package ru.x1o.dsh;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInstaller;
import android.util.Log;

/** Результат установки APK из сессии PackageInstaller — пишем в prefs и в лог. */
public class InstallResultReceiver extends BroadcastReceiver {

    private static final String TAG = "DshInstall";

    @Override
    public void onReceive(Context context, Intent intent) {
        int status = intent == null ? -1
                : intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
        String message = intent == null ? "" : intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE);
        try {
            SharedPreferences prefs = context.getSharedPreferences("dsh", Context.MODE_PRIVATE);
            prefs.edit()
                    .putInt("install_status", status)
                    .putString("install_message", message == null ? "" : message)
                    .putLong("install_at", System.currentTimeMillis())
                    .apply();
            Log.i(TAG, "install status=" + status + " msg=" + message);
        } catch (Throwable ignored) {
        }
    }
}
