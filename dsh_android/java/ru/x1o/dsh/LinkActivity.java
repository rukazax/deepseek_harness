package ru.x1o.dsh;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.DownloadManager;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.res.Configuration;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

import java.util.Locale;

/**
 * Отдельное окно для «дополнительных» ссылок: внешние сайты, всплывающие окна,
 * просмотрщик /browser/viewer.html (noVNC).
 *
 * В 1.8.3 сверху закреплён собственный тулбар (адрес + «✕»): раньше страница
 * перекрывала его, и закрыть окно было нечем. Веб-странице отдаётся высота
 * тулбара (DshTopInset.topPx) и мост буфера (DshClipboard), а сам WebView
 * получает фокус, чтобы системная клавиатура поднималась по вызову из JS.
 */
public class LinkActivity extends Activity {

    public static final String EXTRA_URL = "url";
    /** Без верхней полосы с доменом; только плавающая кнопка «✕» поверх страницы (как в VNC). */
    public static final String EXTRA_BARE = "bare";
    private static final int TOOLBAR_DP = 48;
    private static final int REQ_FILE = 3001;
    private static final String PREFS = "dsh";
    private static final String MODE_CHAT = "chat";
    private static final String MODE_PI = "pi";
    private static final String MODE_HERMES = "hermes";

    private WebView web;
    private LinearLayout root;
    private LinearLayout toolbar;
    private TextView title;
    private ProgressBar progress;
    private String lastUrl = "";
    private boolean bare = false;
    private boolean vnc = false;
    /** JS-мосты включены только для доверенной страницы (x1o.ru / chat.deepseek.com). */
    private boolean bridgesOn = false;
    /** Режим окна: "chat" (chat.deepseek.com), "pi" (x1o.ru/pi), "hermes" (hermes.x1o.ru) или "" (обычная ссылка). */
    private String mode = "";
    private ValueCallback<Uri[]> fileCallback;
    private int zoomMode = -1;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
        // edge-to-edge: иначе система сама отступает от статус-бара, и наш insets-padding
        // даёт двойной отступ — между строкой состояния и страницей остаётся зазор
        try {
            if (Build.VERSION.SDK_INT >= 30) {
                getWindow().setDecorFitsSystemWindows(false);
            } else {
                getWindow().getDecorView().setSystemUiVisibility(
                        View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                                | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                                | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
            }
        } catch (Throwable ignored) {
        }

        final String target = getIntent() == null ? null : getIntent().getStringExtra(EXTRA_URL);
        vnc = target != null && target.contains("/browser/");
        bare = getIntent() != null && getIntent().getBooleanExtra(EXTRA_BARE, false);
        mode = detectMode(target);
        // Ссылки на Pi/chat, пришедшие из popup/обычного openLinkWindow (без EXTRA_BARE),
        // всё равно должны быть полноэкранными окнами режима — как кнопки в шапке.
        bare = bare || isAppMode();
        zoomMode = getSharedPreferences(PREFS, Context.MODE_PRIVATE).getInt("zoom", -1);
        // Режимы Pi-agent и DeepSeek chat следуют системной теме; обычное окно ссылки — как раньше.
        boolean appMode = isAppMode();
        boolean night = isNight();
        int bg = Color.parseColor("#151517");
        int chrome = Color.parseColor("#1B1F27");
        if (appMode && !night) {
            bg = Color.parseColor("#FBFBFB");
            chrome = Color.parseColor("#FBFBFB");
        }

        root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(bg);

        toolbar = new LinearLayout(this);
        toolbar.setOrientation(LinearLayout.HORIZONTAL);
        toolbar.setGravity(Gravity.CENTER_VERTICAL);
        toolbar.setBackgroundColor(chrome);
        toolbar.setPadding(dp(12), 0, dp(4), 0);

        title = new TextView(this);
        title.setText("Ссылка");
        title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        title.setTextColor(Color.parseColor("#C9CED6"));
        title.setSingleLine(true);
        title.setEllipsize(TextUtils.TruncateAt.MIDDLE);
        toolbar.addView(title, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        TextView close = new TextView(this);
        close.setText("✕");
        close.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18);
        close.setGravity(Gravity.CENTER);
        close.setTextColor(Color.WHITE);
        close.setContentDescription("Закрыть");
        close.setOnClickListener(v -> finish());
        toolbar.addView(close, new LinearLayout.LayoutParams(dp(44), dp(40)));

        root.addView(toolbar, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(TOOLBAR_DP)));

        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setSupportZoom(true);
        s.setBuiltInZoomControls(true);
        s.setDisplayZoomControls(false);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(true);
        s.setJavaScriptCanOpenWindowsAutomatically(true);
        if (appMode) {
            // Эти настройки относятся к окнам chat/Pi; обычные ссылки и VNC оставляем как были.
            s.setSupportMultipleWindows(true);
            if (Build.VERSION.SDK_INT >= 33) s.setAlgorithmicDarkeningAllowed(false);
            s.setTextZoom(effectiveZoom());
        }

        web.setFocusable(true);
        web.setFocusableInTouchMode(true);
        web.requestFocus(View.FOCUS_DOWN);

        CookieManager cm = CookieManager.getInstance();
        cm.setAcceptCookie(true);
        cm.setAcceptThirdPartyCookies(web, true);

        if (vnc || bare) {
            // у viewer.html своя строка с ☰ и ✕ — нативная полоса была бы второй;
            // для окна DeepSeek полосу убираем, оставляя только плавающую «✕»
            toolbar.setVisibility(View.GONE);
        }

        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, android.webkit.WebResourceRequest request) {
                Uri uri = request.getUrl();
                String scheme = uri.getScheme() == null ? "" : uri.getScheme().toLowerCase();
                if ("http".equals(scheme) || "https".equals(scheme)) {
                    applyPageBridges(uri.toString());
                    return false;
                }
                openExternal(uri);
                return true;
            }

            @Override
            public void onPageStarted(WebView view, String url, android.graphics.Bitmap favicon) {
                applyPageBridges(url);
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                lastUrl = url;
                try {
                    title.setText(String.valueOf(Uri.parse(url).getHost()));
                } catch (Throwable ignored) {
                }
                injectAppClipboard();
                injectHermesBottomPad();
                CookieManager.getInstance().flush();
            }
        });

        progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progress.setMax(100);
        progress.setVisibility(View.GONE);
        root.addView(progress, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(2)));

        web.setBackgroundColor(bg);
        FrameLayout frame = new FrameLayout(this);
        frame.addView(web, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        root.addView(frame, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        root.setClipChildren(true);

        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onProgressChanged(WebView view, int p) {
                progress.setProgress(p);
                progress.setVisibility((bare || p >= 100) ? View.GONE : View.VISIBLE);
            }

            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback,
                                             FileChooserParams params) {
                if (fileCallback != null) fileCallback.onReceiveValue(null);
                fileCallback = callback;
                try {
                    Intent intent = new Intent(Intent.ACTION_GET_CONTENT);
                    intent.addCategory(Intent.CATEGORY_OPENABLE);
                    String[] accept = params == null ? null : params.getAcceptTypes();
                    String type = "*/*";
                    if (accept != null && accept.length > 0 && accept[0] != null
                            && accept[0].contains("/")) {
                        type = accept[0].split(",")[0].trim();
                    }
                    intent.setType(type);
                    intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
                    startActivityForResult(Intent.createChooser(intent, "Выбор файла"), REQ_FILE);
                    return true;
                } catch (ActivityNotFoundException e) {
                    fileCallback = null;
                    return false;
                }
            }

            @Override
            public boolean onCreateWindow(WebView view, boolean isDialog, boolean isUserGesture,
                                          android.os.Message resultMsg) {
                // target=_blank/window.open в чате и Pi: грузим адрес в этом же окне режима
                final WebView probe = new WebView(LinkActivity.this);
                probe.setWebViewClient(new WebViewClient() {
                    @Override
                    public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest request) {
                        Uri uri = request.getUrl();
                        String scheme = uri.getScheme() == null ? ""
                                : uri.getScheme().toLowerCase(Locale.ROOT);
                        if ("http".equals(scheme) || "https".equals(scheme)) {
                            applyPageBridges(uri.toString());
                            if (web != null) web.loadUrl(uri.toString());
                        } else {
                            openExternal(uri);
                        }
                        v.postDelayed(() -> {
                            try {
                                v.destroy();
                            } catch (Throwable ignored) {
                            }
                        }, 1000);
                        return true;
                    }
                });
                try {
                    WebView.WebViewTransport transport = (WebView.WebViewTransport) resultMsg.obj;
                    transport.setWebView(probe);
                    resultMsg.sendToTarget();
                    web.postDelayed(() -> {
                        try {
                            probe.destroy();
                        } catch (Throwable ignored) {
                        }
                    }, 15000);
                    return true;
                } catch (Throwable t) {
                    return false;
                }
            }

            @Override
            public void onPermissionRequest(android.webkit.PermissionRequest request) {
                request.deny();
            }
        });

        web.setDownloadListener((url, userAgent, disposition, mime, length) -> {
            if (url.startsWith("blob:") || url.startsWith("data:")) {
                Toast.makeText(this, "Такие ссылки не скачиваются", Toast.LENGTH_SHORT).show();
                return;
            }
            String name = URLUtil.guessFileName(url, disposition, mime);
            if (url.toLowerCase().endsWith(".apk") || name.toLowerCase().endsWith(".apk")) {
                Toast.makeText(this, "Загружаю " + name + "…", Toast.LENGTH_SHORT).show();
                Updater.downloadAndInstall(this, url, name);
                return;
            }
            try {
                DownloadManager.Request req = new DownloadManager.Request(Uri.parse(url));
                String cookies = CookieManager.getInstance().getCookie(url);
                if (cookies != null) req.addRequestHeader("Cookie", cookies);
                req.setTitle(name);
                req.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
                if (Build.VERSION.SDK_INT >= 29) {
                    req.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, name);
                } else {
                    req.setDestinationInExternalFilesDir(this, Environment.DIRECTORY_DOWNLOADS, name);
                }
                ((DownloadManager) getSystemService(Context.DOWNLOAD_SERVICE)).enqueue(req);
                Toast.makeText(this, "Скачивание: " + name, Toast.LENGTH_SHORT).show();
            } catch (Exception e) {
                Toast.makeText(this, "Не удалось скачать файл", Toast.LENGTH_SHORT).show();
            }
        });

        setContentView(root);
        root.setOnApplyWindowInsetsListener((v, insets) -> {
            try {
                int top, bottom, left, right;
                if (Build.VERSION.SDK_INT >= 30) {
                    android.graphics.Insets b = insets.getInsets(
                            WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                    top = b.top;
                    bottom = b.bottom;
                    left = b.left;
                    right = b.right;
                    int ime = insets.getInsets(WindowInsets.Type.ime()).bottom;
                    if (ime > bottom) bottom = ime;
                } else {
                    top = insets.getSystemWindowInsetTop();
                    bottom = insets.getSystemWindowInsetBottom();
                    left = insets.getSystemWindowInsetLeft();
                    right = insets.getSystemWindowInsetRight();
                }
                if (bare) {
                    // Полноэкранные режимы (DeepSeek chat и Pi-agent): страница под строкой
                    // состояния, снизу только отступ под клавиатуру — как одобрено для чата.
                    // Для Hermes дополнительно учитываем системную навигационную панель:
                    // его сайдбар с «Настройками» упирается в нижний край экрана.
                    int ib = 0;
                    try {
                        if (Build.VERSION.SDK_INT >= 30) {
                            ib = insets.getInsets(WindowInsets.Type.ime()).bottom;
                            if (MODE_HERMES.equals(mode)) {
                                int nav = insets.getInsets(WindowInsets.Type.systemBars()
                                        | WindowInsets.Type.displayCutout()).bottom;
                                if (nav > ib) ib = nav;
                            }
                        } else {
                            ib = bottom;
                        }
                    } catch (Throwable ignored) {
                    }
                    root.setPadding(0, 0, 0, ib);
                } else {
                    root.setPadding(left, top, right, bottom);
                }
            } catch (Throwable ignored) {
            }
            return insets;
        });
        root.requestApplyInsets();

        if (Build.VERSION.SDK_INT >= 21) {
            Window w = getWindow();
            w.setStatusBarColor(chrome);
            w.setNavigationBarColor(bg);
        }
        if (appMode) applyBarIcons(night);

        String url = target;
        if (url == null || url.isEmpty()) {
            finish();
            return;
        }
        try {
            title.setText(String.valueOf(Uri.parse(url).getHost()));
        } catch (Throwable ignored) {
        }
        applyPageBridges(url);
        AppLog.i("vnc", "open " + url);
        web.loadUrl(url);
    }

    @Override
    public void onConfigurationChanged(Configuration newConfig) {
        super.onConfigurationChanged(newConfig);
        if (web != null) {
            if (isAppMode() && zoomMode < 0) web.getSettings().setTextZoom(effectiveZoom());
            web.requestLayout();
        }
        if (root != null) root.requestApplyInsets();
        if (isAppMode()) applyAppBars();
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != REQ_FILE) return;
        if (fileCallback == null) return;
        Uri[] results = null;
        if (resultCode == RESULT_OK && data != null) {
            ClipData clip = data.getClipData();
            if (clip != null && clip.getItemCount() > 0) {
                results = new Uri[clip.getItemCount()];
                for (int i = 0; i < clip.getItemCount(); i++) {
                    results[i] = clip.getItemAt(i).getUri();
                }
            } else if (data.getData() != null) {
                results = new Uri[]{data.getData()};
            }
        }
        fileCallback.onReceiveValue(results);
        fileCallback = null;
    }

    /** Режим по адресу: chat.deepseek.com → chat, x1o.ru/pi/ → pi, hermes.x1o.ru → hermes. */
    private String detectMode(String url) {
        if (url == null || url.isEmpty()) return "";
        try {
            Uri u = Uri.parse(url);
            String host = u.getHost() == null ? "" : u.getHost().toLowerCase(Locale.ROOT);
            String path = u.getPath() == null ? "" : u.getPath();
            if ("chat.deepseek.com".equals(host)) return MODE_CHAT;
            if ("hermes.x1o.ru".equals(host)) return MODE_HERMES;
            if ("x1o.ru".equals(host)
                    && ("/pi".equals(path) || path.startsWith("/pi/"))) {
                return MODE_PI;
            }
        } catch (Throwable ignored) {
        }
        return "";
    }

    private boolean isAppMode() {
        return MODE_CHAT.equals(mode) || MODE_PI.equals(mode) || MODE_HERMES.equals(mode);
    }

    private boolean isNight() {
        int m = getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK;
        return m == Configuration.UI_MODE_NIGHT_YES;
    }

    private int effectiveZoom() {
        return zoomMode < 0
                ? Math.round(100f * getResources().getConfiguration().fontScale)
                : Math.max(50, Math.min(300, zoomMode));
    }

    private void applyAppBars() {
        if (!isAppMode()) return;
        boolean night = isNight();
        int bg = night ? Color.parseColor("#151517") : Color.parseColor("#FBFBFB");
        int chrome = night ? Color.parseColor("#1B1F27") : Color.parseColor("#FBFBFB");
        if (root != null) root.setBackgroundColor(bg);
        if (toolbar != null) toolbar.setBackgroundColor(chrome);
        if (web != null) web.setBackgroundColor(bg);
        if (Build.VERSION.SDK_INT >= 21) {
            Window w = getWindow();
            w.setStatusBarColor(chrome);
            w.setNavigationBarColor(bg);
        }
        applyBarIcons(night);
    }

    private void applyBarIcons(boolean night) {
        try {
            Window w = getWindow();
            if (Build.VERSION.SDK_INT >= 30) {
                WindowInsetsController c = w.getInsetsController();
                if (c != null) {
                    int mask = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                            | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
                    c.setSystemBarsAppearance(night ? 0 : mask, mask);
                }
            } else {
                View decor = w.getDecorView();
                int vis = decor.getSystemUiVisibility()
                        | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                        | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                        | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION;
                if (night) {
                    vis &= ~(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR
                            | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
                } else {
                    vis |= (View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR
                            | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
                }
                decor.setSystemUiVisibility(vis);
            }
        } catch (Throwable ignored) {
        }
    }

    /** Подмена navigator.clipboard для чата и Pi: в WebView API буфера часто запрещён. */
    private void injectAppClipboard() {
        if (!isAppMode() || web == null || !isTrustedPage(lastUrl)) return;
        final String js = "(function(){"
                + "if(!window.DshClipboard||window.__dshClipboardMode)return;"
                + "window.__dshClipboardMode=1;"
                + "var impl={writeText:function(t){return new Promise(function(r){"
                + "try{window.DshClipboard.set(t==null?'':String(t));}catch(e){}r();});},"
                + "readText:function(){return new Promise(function(r){var x='';"
                + "try{x=window.DshClipboard.get()||'';}catch(e){}r(x);});}};"
                + "try{Object.defineProperty(navigator,'clipboard',{value:impl,configurable:true,writable:true,enumerable:true});}"
                + "catch(e){try{navigator.clipboard=impl;}catch(e2){}}"
                + "})();";
        web.evaluateJavascript(js, null);
    }

    /**
     * Hermes: нижний пункт сайдбара («Настройки») упирается в нижний край экрана,
     * когда системная навигационная панель скрыта (nav inset = 0). Добавляем
     * фиксированный нижний отступ странице — 48dp, чтобы пункт был виден и нажимался.
     */
    private void injectHermesBottomPad() {
        if (!MODE_HERMES.equals(mode) || web == null) return;
        final String js = "(function(){"
                + "if(window.__dshHermesPad)return;window.__dshHermesPad=1;"
                + "var s=document.createElement('style');s.id='dsh-hermes-pad';"
                + "s.textContent='body{padding-bottom:48px !important;box-sizing:border-box !important;}';"
                + "(document.head||document.documentElement).appendChild(s);"
                + "})();";
        web.evaluateJavascript(js, null);
    }

    /** Доверенные страницы: только им доступны JS-мосты приложения. */
    private boolean isTrustedPage(String url) {
        if (url == null) return false;
        try {
            Uri u = Uri.parse(url);
            String scheme = u.getScheme() == null ? "" : u.getScheme().toLowerCase(Locale.ROOT);
            if (!"https".equals(scheme)) return false;
            String host = u.getHost() == null ? "" : u.getHost().toLowerCase(Locale.ROOT);
            return "x1o.ru".equals(host) || "chat.deepseek.com".equals(host);
        } catch (Throwable ignored) {
            return false;
        }
    }

    /**
     * Регистрирует мосты только для доверенной страницы и снимает их при уходе
     * на чужой сайт: внешняя ссылка в окне «Открывать ссылки в приложении»
     * не должна получать доступ к буферу обмена, окну и отступам DSH.
     */
    private void applyPageBridges(String url) {
        if (web == null) return;
        boolean trusted = isTrustedPage(url);
        if (trusted != bridgesOn) {
            try {
                if (trusted) {
                    web.addJavascriptInterface(new ClipboardBridge(), "DshClipboard");
                    web.addJavascriptInterface(new InsetBridge(vnc), "DshTopInset");
                    web.addJavascriptInterface(new WindowBridge(), "DshWindow");
                } else {
                    web.removeJavascriptInterface("DshClipboard");
                    web.removeJavascriptInterface("DshTopInset");
                    web.removeJavascriptInterface("DshWindow");
                }
                bridgesOn = trusted;
            } catch (Throwable ignored) {
            }
        }
        AppLog.i("link", "bridges " + (trusted ? "on " : "off ") + Uri.parse(url == null ? "" : url).getHost());
    }

    @Override
    public void onBackPressed() {
        if (bare) {
            // окна DeepSeek chat и Pi-agent закрываются жестом «назад» (свайпом),
            // как и раньше для чата, а не историей страницы
            finish();
            return;
        }
        if (web != null && web.canGoBack()) {
            web.goBack();
            return;
        }
        super.onBackPressed();
    }

    @Override
    protected void onPause() {
        super.onPause();
        if (web != null) {
            web.onPause();
            CookieManager.getInstance().flush();
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (web != null) web.onResume();
    }

    @Override
    protected void onDestroy() {
        AppLog.i("vnc", "close");
        if (web != null) {
            web.removeJavascriptInterface("DshClipboard");
            web.removeJavascriptInterface("DshTopInset");
            web.removeJavascriptInterface("DshWindow");
            bridgesOn = false;
            web.destroy();
            web = null;
        }
        super.onDestroy();
    }

    private void openExternal(Uri uri) {
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, uri));
        } catch (ActivityNotFoundException e) {
            Toast.makeText(this, "Нет приложения для этой ссылки", Toast.LENGTH_SHORT).show();
        }
    }

    private int dp(int v) {
        return Math.round(getResources().getDisplayMetrics().density * v);
    }

    /** Буфер обмена для страницы: navigator.clipboard в WebView часто недоступен. */
    private class ClipboardBridge {
        @JavascriptInterface
        public String get() {
            try {
                ClipboardManager cm = (ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
                if (cm == null || !cm.hasPrimaryClip() || cm.getPrimaryClip() == null
                        || cm.getPrimaryClip().getItemCount() == 0) {
                    return "";
                }
                CharSequence text = cm.getPrimaryClip().getItemAt(0).coerceToText(LinkActivity.this);
                return text == null ? "" : text.toString();
            } catch (Throwable t) {
                return "";
            }
        }

        @JavascriptInterface
        public void set(final String text) {
            runOnUiThread(() -> {
                try {
                    ClipboardManager cm = (ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
                    if (cm != null) {
                        cm.setPrimaryClip(ClipData.newPlainText("DSH", text == null ? "" : text));
                        Toast.makeText(LinkActivity.this, "Скопировано", Toast.LENGTH_SHORT).show();
                    }
                } catch (Throwable ignored) {
                }
            });
        }
    }

    /** Высота тулбара в пикселях — страница добавляет её к padding-top (для VNC — 0). */
    private class InsetBridge {
        private final boolean vnc;

        InsetBridge(boolean vnc) {
            this.vnc = vnc;
        }

        @JavascriptInterface
        public int topPx() {
            return vnc ? 0 : dp(TOOLBAR_DP);
        }
    }

    /** Закрытие окна со страницы: viewer.html вызывает DshWindow.close() по «✕». */
    private class WindowBridge {
        @JavascriptInterface
        public void close() {
            runOnUiThread(LinkActivity.this::finish);
        }

        @JavascriptInterface
        public boolean isNative() {
            return true;
        }
    }
}
