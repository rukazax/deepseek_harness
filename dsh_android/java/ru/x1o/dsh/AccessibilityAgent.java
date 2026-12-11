package ru.x1o.dsh;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.GestureDescription;
import android.graphics.Path;
import android.graphics.Rect;
import android.os.Build;
import android.os.Bundle;
import android.util.Log;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayDeque;
import java.util.Deque;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/**
 * Руки агента: жесты, ввод текста, системные кнопки и разбор экрана.
 * Работает только когда пользователь включил службу в настройках Android
 * («Специальные возможности → DSH»).
 */
public class AccessibilityAgent extends AccessibilityService {

    private static final String TAG = "DshA11y";
    private static volatile AccessibilityAgent instance;

    public static AccessibilityAgent get() {
        return instance;
    }

    @Override
    public void onServiceConnected() {
        instance = this;
        Log.i(TAG, "connected");
        // Служба умеет снимать экран сама — проекция больше не нужна. Пока она жива,
        // Honor показывает «идёт показ экрана» и блокирует системные скриншоты.
        try {
            if (ScreenCapture.ready()) {
                ScreenCapture.release();
                AppLog.i("shot", "проекция освобождена: снимает служба доступности");
            }
        } catch (Throwable t) {
            AppLog.w("shot", "не удалось освободить проекцию: " + t);
        }
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent event) {
    }

    @Override
    public void onInterrupt() {
    }

    @Override
    public void onDestroy() {
        if (instance == this) instance = null;
        super.onDestroy();
    }

    // ------------------------------------------------------------------ жесты

    private boolean gesture(Path path, long duration) {
        final CountDownLatch done = new CountDownLatch(1);
        final boolean[] ok = {false};
        GestureDescription.Builder builder = new GestureDescription.Builder()
                .addStroke(new GestureDescription.StrokeDescription(path, 0, Math.max(1, duration)));
        try {
            ok[0] = dispatchGesture(builder.build(), new GestureResultCallback() {
                @Override
                public void onCompleted(GestureDescription gestureDescription) {
                    done.countDown();
                }

                @Override
                public void onCancelled(GestureDescription gestureDescription) {
                    done.countDown();
                }
            }, null);
        } catch (Throwable t) {
            return false;
        }
        try {
            done.await(Math.max(1500, duration + 1200), TimeUnit.MILLISECONDS);
        } catch (InterruptedException ignored) {
        }
        return ok[0];
    }

    public boolean tap(int x, int y, long duration) {
        Path p = new Path();
        p.moveTo(x, y);
        p.lineTo(x + 1, y + 1);          // нулевая длина не принимается системой
        return gesture(p, Math.max(40, duration));
    }

    public boolean swipe(int x1, int y1, int x2, int y2, long duration) {
        Path p = new Path();
        p.moveTo(x1, y1);
        p.lineTo(x2, y2);
        return gesture(p, Math.max(80, duration));
    }

    // ------------------------------------------------------------------ текст

    public boolean setText(String text) {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) return false;
        AccessibilityNodeInfo target = root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if (target == null) target = root.findFocus(AccessibilityNodeInfo.FOCUS_ACCESSIBILITY);
        if (target == null) return false;
        Bundle args = new Bundle();
        args.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, text);
        return target.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args);
    }

    /** Back / Home / Recents / шторка уведомлений. */
    public boolean global(String name) {
        switch (name) {
            case "back":
                return performGlobalAction(GLOBAL_ACTION_BACK);
            case "home":
                return performGlobalAction(GLOBAL_ACTION_HOME);
            case "recents":
                return performGlobalAction(GLOBAL_ACTION_RECENTS);
            case "notifications":
                return performGlobalAction(GLOBAL_ACTION_NOTIFICATIONS);
            case "enter":
                return pressEnter();
            case "delete":
                return backspace();
            case "search":
                return performGlobalAction(GLOBAL_ACTION_QUICK_SETTINGS);
            default:
                return false;
        }
    }

    private boolean pressEnter() {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) return false;
        AccessibilityNodeInfo focus = root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if (focus == null) return false;
        if (Build.VERSION.SDK_INT >= 30) {
            if (focus.performAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_IME_ENTER.getId())) {
                return true;
            }
        }
        CharSequence text = focus.getText();
        if (text == null) return false;
        Bundle args = new Bundle();
        args.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE,
                text.toString() + "\n");
        return focus.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args);
    }

    private boolean backspace() {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) return false;
        AccessibilityNodeInfo focus = root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if (focus == null) return false;
        CharSequence text = focus.getText();
        if (text == null || text.length() == 0) return true;
        Bundle args = new Bundle();
        args.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE,
                text.subSequence(0, text.length() - 1));
        return focus.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args);
    }

    // ------------------------------------------------------------- снимок экрана

    /**
     * JPEG-снимок экрана через службу доступности (API 30+).
     *
     * Почему не MediaProjection: пока приложение держит проекцию, Honor показывает
     * «идёт показ экрана» и блокирует системные скриншоты («создание скриншотов в
     * текущем интерфейсе не разрешено»), а собственный кадр иногда не приходит вовсе.
     * Служба доступности снимает экран без уведомления и без разрешения MediaProjection.
     */
    public byte[] screenshotJpeg(int quality) {
        if (Build.VERSION.SDK_INT < 30) return null;
        final byte[][] out = new byte[1][];
        final CountDownLatch done = new CountDownLatch(1);
        try {
            takeScreenshot(android.view.Display.DEFAULT_DISPLAY,
                    getMainExecutor(), new TakeScreenshotCallback() {
                        @Override
                        public void onSuccess(ScreenshotResult result) {
                            try {
                                android.hardware.HardwareBuffer buffer = result.getHardwareBuffer();
                                android.graphics.Bitmap bmp =
                                        android.graphics.Bitmap.wrapHardwareBuffer(
                                                buffer, result.getColorSpace());
                                if (bmp != null) {
                                    android.graphics.Bitmap soft = bmp.copy(
                                            android.graphics.Bitmap.Config.ARGB_8888, false);
                                    bmp.recycle();
                                    if (soft != null) {
                                        java.io.ByteArrayOutputStream os =
                                                new java.io.ByteArrayOutputStream();
                                        soft.compress(android.graphics.Bitmap.CompressFormat.JPEG,
                                                Math.max(50, Math.min(95, quality)), os);
                                        soft.recycle();
                                        out[0] = os.toByteArray();
                                    }
                                }
                                buffer.close();
                            } catch (Throwable t) {
                                AppLog.w("shot", "a11y screenshot разбор не удался: " + t);
                            } finally {
                                done.countDown();
                            }
                        }

                        @Override
                        public void onFailure(int errorCode) {
                            AppLog.w("shot", "a11y screenshot отказ, код=" + errorCode);
                            done.countDown();
                        }
                    });
            done.await(8, TimeUnit.SECONDS);
        } catch (Throwable t) {
            AppLog.w("shot", "a11y screenshot не запустился: " + t);
        }
        return out[0];
    }

    // ------------------------------------------------------------------ экран

    /**
     * Дерево активного окна: что агент «видит» на экране.
     *
     * Системные диалоги (разрешения, установщик) часто не попадают в
     * getRootInActiveWindow — тогда перебираем getWindows(), иначе агент видит
     * пустой экран и не может ни прочитать диалог, ни нажать в нём кнопку.
     */
    public JSONArray uiDump() throws Exception {
        JSONArray out = new JSONArray();
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) {
            return uiDumpWindows();
        }
        Deque<AccessibilityNodeInfo> stack = new ArrayDeque<>();
        Deque<Integer> depth = new ArrayDeque<>();
        stack.push(root);
        depth.push(0);
        int guard = 0;
        while (!stack.isEmpty() && guard++ < 2500) {
            AccessibilityNodeInfo node = stack.pop();
            int d = depth.pop();
            JSONObject item = describe(node, d);
            if (item != null) out.put(item);
            if (d < 40) {
                for (int i = node.getChildCount() - 1; i >= 0; i--) {
                    AccessibilityNodeInfo child = node.getChild(i);
                    if (child != null) {
                        stack.push(child);
                        depth.push(d + 1);
                    }
                }
            }
        }
        return out;
    }

    /** Обход всех окон: спасает на системных диалогах, где активного корня нет. */
    private JSONArray uiDumpWindows() {
        JSONArray out = new JSONArray();
        try {
            java.util.List<android.view.accessibility.AccessibilityWindowInfo> windows = getWindows();
            for (android.view.accessibility.AccessibilityWindowInfo w : windows) {
                AccessibilityNodeInfo root = w.getRoot();
                if (root == null) continue;
                Deque<AccessibilityNodeInfo> stack = new ArrayDeque<>();
                Deque<Integer> depth = new ArrayDeque<>();
                stack.push(root);
                depth.push(0);
                int guard = 0;
                while (!stack.isEmpty() && guard++ < 2000) {
                    AccessibilityNodeInfo node = stack.pop();
                    int d = depth.pop();
                    JSONObject item = describe(node, d);
                    if (item != null) out.put(item);
                    if (d < 40) {
                        for (int i = node.getChildCount() - 1; i >= 0; i--) {
                            AccessibilityNodeInfo child = node.getChild(i);
                            if (child != null) {
                                stack.push(child);
                                depth.push(d + 1);
                            }
                        }
                    }
                }
            }
        } catch (Throwable t) {
            AppLog.w("a11y", "окна недоступны: " + t);
        }
        return out;
    }

    private JSONObject describe(AccessibilityNodeInfo node, int depth) {
        try {
            CharSequence text = node.getText();
            CharSequence desc = node.getContentDescription();
            boolean interactive = node.isClickable() || node.isEditable() || node.isFocusable();
            if ((text == null || text.length() == 0)
                    && (desc == null || desc.length() == 0) && !interactive) {
                return null;
            }
            Rect r = new Rect();
            node.getBoundsInScreen(r);
            JSONObject o = new JSONObject();
            o.put("d", depth);
            o.put("cls", node.getClassName() == null ? "" : node.getClassName().toString());
            if (text != null) o.put("text", text.toString());
            if (desc != null) o.put("desc", desc.toString());
            if (node.getViewIdResourceName() != null) o.put("id", node.getViewIdResourceName());
            o.put("b", new JSONArray(new int[]{r.left, r.top, r.right, r.bottom}));
            if (node.isClickable()) o.put("click", true);
            if (node.isEditable()) o.put("edit", true);
            if (node.isFocused()) o.put("focus", true);
            if (node.isScrollable()) o.put("scroll", true);
            if (node.isEnabled()) o.put("enabled", true);
            return o;
        } catch (Throwable t) {
            return null;
        }
    }
}
