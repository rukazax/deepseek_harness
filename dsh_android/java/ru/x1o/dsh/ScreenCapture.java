package ru.x1o.dsh;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.PixelFormat;
import android.hardware.display.DisplayManager;
import android.hardware.display.VirtualDisplay;
import android.media.Image;
import android.media.ImageReader;
import android.media.projection.MediaProjection;
import android.media.projection.MediaProjectionManager;
import android.os.Build;
import android.util.DisplayMetrics;
import android.util.Log;
import android.view.WindowManager;

import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;

/**
 * Скриншоты через MediaProjection.
 *
 * Разрешение выдаётся один раз на запуск приложения (система показывает диалог).
 * Android 14+ требует, чтобы перед захватом уже работал foreground-сервис
 * с типом mediaProjection — его поднимает ControlService.
 */
public class ScreenCapture {

    private static final String TAG = "DshShot";
    private static final Object LOCK = new Object();
    private static MediaProjection projection;
    private static int width = 0;
    private static int height = 0;
    private static int density = 0;

    public static boolean ready() {
        synchronized (LOCK) {
            return projection != null;
        }
    }

    public static void init(Activity activity, int resultCode, Intent data) {
        synchronized (LOCK) {
            try {
                MediaProjectionManager mgr = (MediaProjectionManager)
                        activity.getSystemService(Context.MEDIA_PROJECTION_SERVICE);
                if (mgr == null) return;
                release();
                projection = mgr.getMediaProjection(resultCode, data);
                if (projection == null) return;
                projection.registerCallback(new MediaProjection.Callback() {
                    @Override
                    public void onStop() {
                        synchronized (LOCK) {
                            projection = null;
                        }
                    }
                }, null);
                DisplayMetrics dm = metrics(activity);
                width = dm.widthPixels;
                height = dm.heightPixels;
                density = dm.densityDpi;
                Log.i(TAG, "projection ready " + width + "x" + height);
            } catch (Throwable t) {
                Log.w(TAG, "init failed", t);
                projection = null;
            }
        }
    }

    public static void release() {
        synchronized (LOCK) {
            if (projection != null) {
                try {
                    projection.stop();
                } catch (Throwable ignored) {
                }
                projection = null;
            }
        }
    }

    private static DisplayMetrics metrics(Context ctx) {
        DisplayMetrics dm = new DisplayMetrics();
        WindowManager wm = (WindowManager) ctx.getSystemService(Context.WINDOW_SERVICE);
        if (wm != null) {
            if (Build.VERSION.SDK_INT >= 30) {
                android.graphics.Rect r = wm.getCurrentWindowMetrics().getBounds();
                dm.widthPixels = r.width();
                dm.heightPixels = r.height();
            } else {
                wm.getDefaultDisplay().getRealMetrics(dm);
            }
        }
        dm.densityDpi = ctx.getResources().getDisplayMetrics().densityDpi;
        return dm;
    }

    /** PNG последнего кадра; null, если разрешение не выдано или захват не удался. */
    public static byte[] grabPng(Context ctx) {
        MediaProjection mp;
        int w, h, dpi;
        synchronized (LOCK) {
            mp = projection;
            if (mp == null) return null;
            DisplayMetrics dm = metrics(ctx);
            w = dm.widthPixels;
            h = dm.heightPixels;
            dpi = dm.densityDpi;
            width = w;
            height = h;
            density = dpi;
        }
        ImageReader reader = null;
        VirtualDisplay display = null;
        try {
            reader = ImageReader.newInstance(w, h, PixelFormat.RGBA_8888, 2);
            display = mp.createVirtualDisplay("dsh-shot", w, h, dpi,
                    DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, reader.getSurface(), null, null);
            Image image = null;
            long deadline = System.currentTimeMillis() + 4000;
            while (image == null && System.currentTimeMillis() < deadline) {
                image = reader.acquireLatestImage();
                if (image == null) Thread.sleep(60);
            }
            if (image == null) return null;
            Bitmap bitmap = toBitmap(image, w, h);
            image.close();
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            bitmap.compress(Bitmap.CompressFormat.PNG, 100, out);
            bitmap.recycle();
            return out.toByteArray();
        } catch (Throwable t) {
            Log.w(TAG, "grab failed", t);
            return null;
        } finally {
            if (display != null) {
                try {
                    display.release();
                } catch (Throwable ignored) {
                }
            }
            if (reader != null) {
                try {
                    reader.close();
                } catch (Throwable ignored) {
                }
            }
        }
    }

    private static Bitmap toBitmap(Image image, int w, int h) {
        Image.Plane plane = image.getPlanes()[0];
        ByteBuffer buffer = plane.getBuffer();
        int pixelStride = plane.getPixelStride();
        int rowStride = plane.getRowStride();
        int rowPadding = rowStride - pixelStride * w;
        Bitmap bitmap = Bitmap.createBitmap(w + rowPadding / pixelStride, h, Bitmap.Config.ARGB_8888);
        bitmap.copyPixelsFromBuffer(buffer);
        if (rowPadding == 0) return bitmap;
        Bitmap cropped = Bitmap.createBitmap(bitmap, 0, 0, w, h);
        bitmap.recycle();
        return cropped;
    }
}
