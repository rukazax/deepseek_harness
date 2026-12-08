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
import android.os.Handler;
import android.os.Looper;
import android.util.DisplayMetrics;
import android.util.Log;
import android.view.WindowManager;

import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;

/**
 * Скриншоты через MediaProjection.
 *
 * Важно (Android 14+): на одно разрешение можно вызвать createVirtualDisplay()
 * ровно один раз — повторный вызов бросает SecurityException. Поэтому виртуальный
 * дисплей и ImageReader создаются один раз в init(), а grabPng() только забирает
 * последний кадр из уже работающего ридера. Раньше дисплей создавался на каждый
 * снимок, и второй вызов отвечал «разрешите захват экрана».
 */
public class ScreenCapture {

    private static final String TAG = "DshShot";
    private static final Object LOCK = new Object();

    private static MediaProjection projection;
    private static VirtualDisplay display;
    private static ImageReader reader;
    private static int width = 0;
    private static int height = 0;
    private static int density = 0;
    private static boolean surfaceAttached = false;
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static Runnable pendingDetach;

    public static boolean ready() {
        synchronized (LOCK) {
            return projection != null && reader != null;
        }
    }

    public static void init(Activity activity, int resultCode, Intent data) {
        synchronized (LOCK) {
            try {
                MediaProjectionManager mgr = (MediaProjectionManager)
                        activity.getSystemService(Context.MEDIA_PROJECTION_SERVICE);
                if (mgr == null) return;
                releaseLocked();
                projection = mgr.getMediaProjection(resultCode, data);
                if (projection == null) return;
                projection.registerCallback(new MediaProjection.Callback() {
                    @Override
                    public void onStop() {
                        Log.i(TAG, "projection stopped by system");
                        synchronized (LOCK) {
                            releaseLocked();
                        }
                    }
                }, null);

                DisplayMetrics dm = metrics(activity);
                width = dm.widthPixels;
                height = dm.heightPixels;
                density = dm.densityDpi;

                reader = ImageReader.newInstance(width, height, PixelFormat.RGBA_8888, 3);
                display = projection.createVirtualDisplay("dsh-shot", width, height, density,
                        DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,
                        null, null, null);
                surfaceAttached = false;
                Log.i(TAG, "projection ready " + width + "x" + height);
            } catch (Throwable t) {
                Log.w(TAG, "init failed", t);
                releaseLocked();
            }
        }
    }

    public static void release() {
        synchronized (LOCK) {
            releaseLocked();
        }
    }

    /** Включает зеркалирование только на время снимка: в простое экран не кодируется. */
    private static void attachSurfaceLocked() {
        if (display == null || reader == null) return;
        if (surfaceAttached) return;
        try {
            display.setSurface(reader.getSurface());
            surfaceAttached = true;
        } catch (Throwable t) {
            Log.w(TAG, "attach failed", t);
        }
    }

    private static void scheduleDetachLocked() {
        if (pendingDetach != null) MAIN.removeCallbacks(pendingDetach);
        pendingDetach = () -> {
            synchronized (LOCK) {
                if (display != null && surfaceAttached) {
                    try {
                        display.setSurface(null);
                    } catch (Throwable ignored) {
                    }
                    surfaceAttached = false;
                }
            }
        };
        MAIN.postDelayed(pendingDetach, 10000);
    }

    private static void releaseLocked() {
        if (pendingDetach != null) {
            MAIN.removeCallbacks(pendingDetach);
            pendingDetach = null;
        }
        surfaceAttached = false;
        if (display != null) {
            try {
                display.release();
            } catch (Throwable ignored) {
            }
            display = null;
        }
        if (reader != null) {
            try {
                reader.close();
            } catch (Throwable ignored) {
            }
            reader = null;
        }
        if (projection != null) {
            try {
                projection.stop();
            } catch (Throwable ignored) {
            }
            projection = null;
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

    /** JPEG последнего кадра: кодируется быстрее PNG и весит меньше (важно для 2156×2344). */
    public static byte[] grabJpeg(Context ctx, int quality) {
        Bitmap bmp = grabBitmap();
        if (bmp == null) return null;
        try {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            bmp.compress(Bitmap.CompressFormat.JPEG, Math.max(50, Math.min(95, quality)), out);
            return out.toByteArray();
        } finally {
            bmp.recycle();
        }
    }

    /** PNG последнего кадра; null, если разрешение не выдано или кадр не пришёл. */
    public static byte[] grabPng(Context ctx) {
        Bitmap bmp = grabBitmap();
        if (bmp == null) return null;
        try {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            bmp.compress(Bitmap.CompressFormat.PNG, 100, out);
            return out.toByteArray();
        } finally {
            bmp.recycle();
        }
    }

    private static Bitmap grabBitmap() {
        synchronized (LOCK) {
            if (projection == null || reader == null) return null;
            attachSurfaceLocked();
            Image image = null;
            try {
                long deadline = System.currentTimeMillis() + 4000;
                while (image == null && System.currentTimeMillis() < deadline) {
                    image = reader.acquireLatestImage();
                    if (image == null) Thread.sleep(50);
                }
                if (image == null) return null;
                Bitmap bitmap = toBitmap(image, width, height);
                image.close();
                image = null;
                return bitmap;
            } catch (Throwable t) {
                Log.w(TAG, "grab failed", t);
                return null;
            } finally {
                scheduleDetachLocked();
                if (image != null) {
                    try {
                        image.close();
                    } catch (Throwable ignored) {
                    }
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
