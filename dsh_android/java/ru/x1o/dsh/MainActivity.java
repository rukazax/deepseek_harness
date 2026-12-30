package ru.x1o.dsh;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.DownloadManager;
import android.content.ActivityNotFoundException;
import android.Manifest;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.net.ConnectivityManager;
import android.net.NetworkInfo;
import android.media.projection.MediaProjectionManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.os.Environment;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.webkit.CookieManager;
import android.webkit.HttpAuthHandler;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.SslErrorHandler;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.util.Locale;

/**
 * DSH — нативная обёртка веб-интерфейса DeepSeek Harness (https://x1o.ru/dsh/).
 *
 * Заточка под складные экраны (Honor Magic V3):
 *  - активити не пересоздаётся при складывании/раскладывании (configChanges), WebView живёт дальше;
 *  - resizeableActivity + fullUser: приложение занимает и внешний, и внутренний экран без letterbox;
 *  - системные отступы (статус-бар, вырез камеры, навбар, клавиатура) считаются вручную через
 *    WindowInsets и применяются как padding, поэтому веб-страница никогда не уезжает под бар;
 *  - в страницу внедряется адаптационный слой (assets/android-adapt.js): viewport-fit=cover,
 *    отключение text-autosize/overscroll, увеличение зон нажатия мелких кнопок.
 */
public class MainActivity extends Activity {

    private static final String BASE_URL = "https://x1o.ru/dsh/";
    private static final String HOST = "x1o.ru";
    /** Второй и третий режимы приложения: отдельные полноэкранные окна WebView. */
    private static final String CHAT_URL = "https://chat.deepseek.com/";
    private static final String PI_URL = "https://x1o.ru/pi/";
    /** Доверенная ли сейчас основная страница (обновляется при навигации, читается из JS-моста). */
    private volatile boolean trustedNow = false;
    private static final int REQ_FILE = 1001;
    private static final int REQ_PROJECTION = 1002;
    private static final int REQ_NOTIFY = 1003;
    private static final int REQ_SAF = 1005;
    private static final int REQ_HEALTH = 1006;
    private static final int REQ_STEPS = 1007;
    private volatile boolean stepRequestPending = false;
    private static final String PREFS = "dsh";

    private WebView webView;
    private LinearLayout root;
    private LinearLayout topBar;
    private TextView titleView;
    private TextView statusView;
    private TextView dsChatView;
    private TextView piAgentView;
    private TextView menuView;
    private ProgressBar progress;
    private View errorPanel;

    private SharedPreferences prefs;
    private String adaptJs;

    private ValueCallback<Uri[]> fileCallback;
    private boolean barVisible = false;
    private boolean showingError = false;
    private int themeColor = Color.parseColor("#FBFBFB");
    private static final int COLOR_DAY = Color.parseColor("#FBFBFB");
    private static final int COLOR_NIGHT = Color.parseColor("#151517");
    private boolean darkTheme = false;

    /** -1 = как в системе (масштаб шрифта ОС), иначе конкретный процент. */
    private int zoomMode = -1;
    private boolean deskFull = true;
    private boolean fullscreen = false;
    private boolean linksInApp = true;

    /** Файлы, присланные через «Поделиться»: {name, type, path}. */
    private final java.util.List<String[]> shareItems = new java.util.ArrayList<>();
    private boolean pendingAttach = false;
    private volatile String pendingPathHint = null;
    private boolean pendingShareAsk = false;
    private boolean pageReady = false;
    private static final long MAX_SHARE_BYTES = 15L * 1024 * 1024;

    private long lastBackAt = 0L;
    private float touchStartY = 0f;
    private boolean edgeTracking = false;

    // ------------------------------------------------------------------ lifecycle

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        AppLog.i("activity", "onCreate");
        prefs = getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        barVisible = prefs.getBoolean("bar", false);   // по умолчанию экран без шапки
        zoomMode = prefs.getInt("zoom", -1);
        deskFull = prefs.getBoolean("desk_full", true);
        fullscreen = prefs.getBoolean("fullscreen", false);
        linksInApp = prefs.getBoolean("links_in_app", true);
        adaptJs = readAsset("android-adapt.js");
        themeColor = isNight() ? COLOR_NIGHT : COLOR_DAY;

        current = this;
        enableEdgeToEdge();
        buildUi();
        configureWebView();
        applyTextZoom(zoomMode);
        applyChromeColor(themeColor, darkTheme);
        applyNightToWebView();
        applyFullscreen();

        if (getIntent() != null && getIntent().getBooleanExtra("ask_projection", false)) {
            webView.postDelayed(this::requestProjection, 400);
        }
        if (getIntent() != null && getIntent().getBooleanExtra("ask_files", false)) {
            webView.postDelayed(this::openAllFilesSettings, 500);
        }
        if (getIntent() != null) handleShareIntent(getIntent());

        boolean restored = savedInstanceState != null && webView.restoreState(savedInstanceState) != null;
        if (!restored) webView.loadUrl(BASE_URL);
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        super.onSaveInstanceState(outState);
        if (webView != null) webView.saveState(outState);
    }

    @Override
    protected void onPause() {
        super.onPause();
        AppLog.i("activity", "onPause");
        if (webView != null) {
            webView.onPause();
            CookieManager.getInstance().flush();
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        AppLog.i("activity", "onResume");
        if (webView != null) webView.onResume();
        if (pendingPathHint != null) {
            final String hint = pendingPathHint;
            pendingPathHint = null;
            webView.postDelayed(() -> insertSharePath(hint), 600);
        }
        maybeCheckUpdates(false);
        showFirstRunHint();
        // Автоматический запрос MediaProjection убран: он повторялся при каждом входе в
        // приложение и раздражал владельца. Разрешение запрашивается только по явному
        // включению переключателя «Скриншоты» в настройках (и не нужно, если жива служба
        // доступности — она снимает экран без MediaProjection).
        // мост может открыть настройки или сразу диалог разрешения (команда phone health)
        Intent incoming = getIntent();
        if (incoming != null) {
            if (incoming.getBooleanExtra("open_settings", false)) {
                incoming.removeExtra("open_settings");
                webView.postDelayed(this::showControlDialog, 800);
            }
            if (incoming.getBooleanExtra("grant_steps", false)) {
                incoming.removeExtra("grant_steps");
                webView.postDelayed(this::requestStepPermission, 800);
            }
        }
        // Без службы доступности не работают тапы, разбор экрана и скриншоты с сервера.
        // Автоматически открывать настройки нельзя (перехватывает экран), поэтому
        // показываем подсказку с кнопкой — не чаще раза в 30 минут.
        if (ControlService.isRunning() && AccessibilityAgent.get() == null) {
            AppLog.w("a11y", "служба доступности выключена: тапы, ui и скриншоты недоступны");
            long lastHint = prefs.getLong("a11y_hint_at", 0L);
            if (System.currentTimeMillis() - lastHint > 24L * 60L * 60L * 1000L) {
                prefs.edit().putLong("a11y_hint_at", System.currentTimeMillis()).apply();
                new AlertDialog.Builder(this)
                        .setTitle("Специальные возможности выключены")
                        .setMessage("Без службы «DSH» не работают нажатия, разбор экрана "
                                + "и скриншоты по команде с сервера.\n\n"
                                + "Настройки → Специальные возможности → Загруженные службы → "
                                + "DSH → включить (Honor может сбросить после обновления "
                                + "приложения или перезагрузки).")
                        .setPositiveButton("Открыть настройки", (d, w) -> openAccessibilitySettings())
                        .setNegativeButton("Позже", null)
                        .show();
            }
        }

        // Молча считать шаги нельзя, но и автоматический запрос не годится: на Honor
        // диалог, показанный не по тапу, залипает. Подсказываем в журнале и запускаем
        // службу только когда разрешение уже есть.
        if (StepCounter.enabled(this) && !StepCounter.permissionGranted(this)) {
            AppLog.w("steps", "сбор шагов включён, но ACTIVITY_RECOGNITION нет — нужен тап «Шаги с сенсора» в настройках");
        } else if (StepCounter.enabled(this)) {
            StepService.start(this);
        }
        // Автостарт службы управления: Android убивает foreground-службу при агрессивной
        // экономии батареи, и мост «пропадает». Если владелец включал управление —
        // поднимаем службу при каждом возврате в приложение.
        try {
            boolean autostart = prefs != null
                    && (prefs.getBoolean("ctrl_autostart", false)
                        || !prefs.getString("ctrl_token", "").isEmpty());   // миграция: токен уже был
            if (autostart && !ControlService.isRunning()) {
                startControl();
            }
        } catch (Throwable ignored) {
        }
    }

    @Override
    public void onTrimMemory(int level) {
        super.onTrimMemory(level);
        if (level >= TRIM_MEMORY_RUNNING_LOW && webView != null) {
            try {
                webView.freeMemory();
            } catch (Throwable ignored) {
            }
        }
    }

    @Override
    protected void onDestroy() {
        if (webView != null) {
            webView.removeJavascriptInterface("DshAndroid");
            webView.setWebChromeClient(null);
            webView.setWebViewClient(null);
            webView.destroy();
            webView = null;
        }
        super.onDestroy();
    }

    /** Складывание/раскладывание и поворот: ничего не пересоздаём, только пересчитываем отступы. */
    @Override
    public void onConfigurationChanged(Configuration newConfig) {
        super.onConfigurationChanged(newConfig);
        if (root != null) root.requestApplyInsets();
        if (webView != null) webView.requestLayout();
        updateBarForWidth();
        applyNightToWebView();
        if (zoomMode < 0) applyTextZoom(zoomMode);   // масштаб шрифта системы мог измениться
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        if (intent != null && intent.getBooleanExtra("ask_projection", false) && webView != null) {
            webView.postDelayed(this::requestProjection, 300);
        }
        if (intent != null && webView != null) {
            if (intent.getBooleanExtra("open_settings", false)) {
                intent.removeExtra("open_settings");
                webView.postDelayed(this::showControlDialog, 600);
            }
            if (intent.getBooleanExtra("grant_steps", false)) {
                intent.removeExtra("grant_steps");
                webView.postDelayed(this::requestStepPermission, 600);
            }
        }
        if (intent != null) handleShareIntent(intent);
    }

    @Override
    public void onBackPressed() {
        if (showingError) {
            hideError();
            return;
        }
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
            return;
        }
        long now = System.currentTimeMillis();
        if (now - lastBackAt < 2000) {
            super.onBackPressed();
        } else {
            lastBackAt = now;
            toast("Нажмите «назад» ещё раз, чтобы выйти");
        }
    }

    /** Рисуем под системными барами всегда: отступы считаем сами (одинаково на Android 8…15). */
    private void enableEdgeToEdge() {
        try {
            applyEdgeToEdgeFlags();
        } catch (Throwable ignored) {
            // OEM-прошивка может не поддержать флаги — приложение всё равно должно стартовать
        }
    }

    private void applyEdgeToEdgeFlags() {
        Window w = getWindow();
        if (Build.VERSION.SDK_INT >= 30) {
            w.setDecorFitsSystemWindows(false);
        } else {
            w.getDecorView().setSystemUiVisibility(
                    View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                            | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                            | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
        }
    }

    // ------------------------------------------------------------------ UI

    private void buildUi() {
        root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(themeColor);

        topBar = new LinearLayout(this);
        topBar.setOrientation(LinearLayout.HORIZONTAL);
        topBar.setGravity(Gravity.CENTER_VERTICAL);
        int pad = dp(8);
        topBar.setPadding(pad, 0, dp(4), 0);
        topBar.setBackgroundColor(themeColor);

        titleView = new TextView(this);
        titleView.setText("DSH");
        titleView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        titleView.setTypeface(titleView.getTypeface(), android.graphics.Typeface.BOLD);
        titleView.setLetterSpacing(0.04f);
        titleView.setTextColor(darkTheme ? Color.WHITE : Color.parseColor("#2F333B"));
        topBar.addView(titleView, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        statusView = new TextView(this);
        statusView.setText("x1o.ru");
        statusView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 10);
        statusView.setPadding(dp(6), 0, 0, 0);
        statusView.setSingleLine(true);
        statusView.setTextColor(darkTheme ? Color.parseColor("#9BA3AE") : Color.parseColor("#6B7280"));
        topBar.addView(statusView, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        updateBarForWidth();

        // Кнопка «DeepSeek chat» с голубой иконкой — левее «Pi-agent» и «Настройки DSH».
        TextView dsChat = new TextView(this);
        dsChatView = dsChat;
        dsChat.setText("DeepSeek chat");
        dsChat.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11);
        dsChat.setGravity(Gravity.CENTER_VERTICAL);
        dsChat.setSingleLine(true);
        // надпись тем же цветом, что и стандартная иконка DeepSeek (фирменный синий)
        dsChat.setTextColor(Color.parseColor("#4D6BFE"));
        dsChat.setCompoundDrawablePadding(dp(3));
        try {
            android.graphics.drawable.Drawable icon = getResources().getDrawable(R.drawable.ic_deepseek, getTheme());
            int iw = dp(15), ih = dp(11);
            icon.setBounds(0, 0, iw, ih);
            dsChat.setCompoundDrawables(icon, null, null, null);
        } catch (Throwable ignored) {
        }
        dsChat.setPadding(dp(7), 0, dp(7), 0);
        dsChat.setBackground(settingsChip(darkTheme));
        dsChat.setContentDescription("DeepSeek chat");
        dsChat.setOnClickListener(v -> openDeepSeekChat());
        LinearLayout.LayoutParams dsLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, dp(28));
        dsLp.rightMargin = dp(3);
        topBar.addView(dsChat, dsLp);

        // Кнопка «Pi-agent» — правее «DeepSeek chat»: фирменная полоса Pi в цвете Pi.
        TextView piAgent = new TextView(this);
        piAgentView = piAgent;
        piAgent.setText("Pi-agent");
        piAgent.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11);
        piAgent.setGravity(Gravity.CENTER_VERTICAL);
        piAgent.setSingleLine(true);
        piAgent.setTextColor(piColor(darkTheme));
        piAgent.setCompoundDrawablePadding(dp(3));
        try {
            android.graphics.drawable.Drawable logo = getResources()
                    .getDrawable(R.drawable.ic_pi, getTheme()).mutate();
            logo.setBounds(0, 0, dp(15), dp(3));
            logo.setTint(piColor(darkTheme));
            piAgent.setCompoundDrawables(logo, null, null, null);
        } catch (Throwable ignored) {
        }
        piAgent.setPadding(dp(7), 0, dp(7), 0);
        piAgent.setBackground(settingsChip(darkTheme));
        piAgent.setContentDescription("Pi-agent");
        piAgent.setOnClickListener(v -> openPiAgent());
        LinearLayout.LayoutParams piLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, dp(28));
        piLp.rightMargin = dp(3);
        topBar.addView(piAgent, piLp);

        TextView menu = new TextView(this);
        menuView = menu;
        menu.setText("Настройки DSH");
        menu.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11);
        menu.setGravity(Gravity.CENTER_VERTICAL);
        menu.setSingleLine(true);
        menu.setTextColor(darkTheme ? Color.parseColor("#E7E9EC") : Color.parseColor("#2F333B"));
        menu.setCompoundDrawablePadding(dp(3));
        try {
            android.graphics.drawable.Drawable gearIcon = getResources().getDrawable(R.drawable.ic_deepseek, getTheme()).mutate();
            gearIcon.setBounds(0, 0, dp(15), dp(11));
            gearIcon.setTint(darkTheme ? Color.parseColor("#E7E9EC") : Color.parseColor("#2F333B"));
            menu.setCompoundDrawables(gearIcon, null, null, null);
        } catch (Throwable ignored) {
        }
        menu.setPadding(dp(7), 0, dp(8), 0);
        menu.setBackground(settingsChip(darkTheme));
        menu.setOnClickListener(v -> {
            setBarVisible(false);      // панель сворачивается сразу, как только открыли настройки
            showMenu();
        });
        topBar.addView(menu, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(28)));

        LinearLayout.LayoutParams barLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(36));
        root.addView(topBar, barLp);
        topBar.setVisibility(barVisible ? View.VISIBLE : View.GONE);

        progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progress.setMax(100);
        progress.setIndeterminate(false);
        progress.setVisibility(View.GONE);
        root.addView(progress, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(2)));

        webView = new WebView(this);
        webView.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        root.addView(webView);

        errorPanel = buildErrorPanel();
        root.addView(errorPanel, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        errorPanel.setVisibility(View.GONE);

        setContentView(root);

        root.setOnApplyWindowInsetsListener((v, insets) -> {
            applyInsets(insets);
            return insets;
        });
        root.requestApplyInsets();
    }

    private View buildErrorPanel() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER);
        box.setBackgroundColor(themeColor);
        box.setPadding(dp(24), dp(24), dp(24), dp(24));

        TextView t = new TextView(this);
        t.setText("Нет связи с x1o.ru");
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        t.setTextColor(darkTheme ? Color.WHITE : Color.parseColor("#2F333B"));
        t.setGravity(Gravity.CENTER);
        box.addView(t);

        TextView d = new TextView(this);
        d.setText("Проверьте интернет или повторите позже.");
        d.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        d.setPadding(0, dp(8), 0, dp(20));
        d.setTextColor(darkTheme ? Color.parseColor("#9BA3AE") : Color.parseColor("#6B7280"));
        d.setGravity(Gravity.CENTER);
        box.addView(d);

        TextView retry = new TextView(this);
        retry.setText("Повторить");
        retry.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        retry.setGravity(Gravity.CENTER);
        retry.setPadding(dp(24), dp(12), dp(24), dp(12));
        retry.setTextColor(Color.WHITE);
        retry.setBackgroundColor(Color.parseColor("#2F333B"));
        retry.setOnClickListener(v -> {
            hideError();
            webView.reload();
        });
        box.addView(retry);
        return box;
    }

    private void applyInsets(WindowInsets insets) {
        try {
            computeInsets(insets);
        } catch (Throwable ignored) {
        }
    }

    private void computeInsets(WindowInsets insets) {
        int top, bottom, left, right, ime = 0;
        if (Build.VERSION.SDK_INT >= 30) {
            android.graphics.Insets bars = insets.getInsets(
                    WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
            top = bars.top;
            bottom = bars.bottom;
            left = bars.left;
            right = bars.right;
            ime = insets.getInsets(WindowInsets.Type.ime()).bottom;
        } else {
            top = insets.getSystemWindowInsetTop();
            bottom = insets.getSystemWindowInsetBottom();
            left = insets.getSystemWindowInsetLeft();
            right = insets.getSystemWindowInsetRight();
        }
        if (ime > bottom) bottom = ime;
        if (root.getPaddingTop() != top || root.getPaddingBottom() != bottom
                || root.getPaddingLeft() != left || root.getPaddingRight() != right) {
            root.setPadding(left, top, right, bottom);
        }
    }

    // ------------------------------------------------------------------ WebView

    @SuppressLint("SetJavaScriptEnabled")
    private void configureWebView() {
        WebSettings s = webView.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setSupportZoom(true);
        s.setBuiltInZoomControls(true);
        s.setDisplayZoomControls(false);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(true);
        s.setGeolocationEnabled(false);
        if (Build.VERSION.SDK_INT >= 33) s.setAlgorithmicDarkeningAllowed(false);

        s.setSupportMultipleWindows(true);
        s.setJavaScriptCanOpenWindowsAutomatically(true);
        webView.setVerticalScrollBarEnabled(false);
        webView.setHorizontalScrollBarEnabled(false);
        webView.setOverScrollMode(View.OVER_SCROLL_NEVER);
        webView.setBackgroundColor(themeColor);
        webView.addJavascriptInterface(new Bridge(), "DshAndroid");

        CookieManager cm = CookieManager.getInstance();
        cm.setAcceptCookie(true);
        cm.setAcceptThirdPartyCookies(webView, true);

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return route(request.getUrl());
            }

            @Override
            public void onPageStarted(WebView view, String url, android.graphics.Bitmap favicon) {
                trustedNow = isTrustedHost(url);
                progress.setVisibility(View.VISIBLE);
                pageReady = false;
            }

            @Override
            public void onPageCommitVisible(WebView view, String url) {
                injectAdaptation();
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                trustedNow = isTrustedHost(url);
                progress.setVisibility(View.GONE);
                injectAdaptation();
                applyNightToWebView();
                CookieManager.getInstance().flush();
                pageReady = true;
                if (pendingShareAsk) {
                    pendingShareAsk = false;
                    webView.postDelayed(MainActivity.this::askShareTarget, 700);
                }
                if (pendingAttach) {
                    pendingAttach = false;
                    webView.postDelayed(MainActivity.this::shareToChat, 800);
                }
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) {
                    AppLog.e("webview", "error " + error.getErrorCode() + " " + error.getDescription()
                            + " url=" + request.getUrl());
                    showError();
                }
            }

            @Override
            public void onReceivedHttpAuthRequest(WebView view, HttpAuthHandler handler, String host, String realm) {
                askCredentials(handler, host, realm);
            }

            @Override
            public void onReceivedSslError(WebView view, SslErrorHandler handler, android.net.http.SslError error) {
                handler.cancel();
                showError();
            }
        });

        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onProgressChanged(WebView view, int newProgress) {
                progress.setProgress(newProgress);
                if (newProgress >= 100) progress.setVisibility(View.GONE);
            }

            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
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
            public void onPermissionRequest(PermissionRequest request) {
                request.deny();
            }

            @Override
            public boolean onConsoleMessage(android.webkit.ConsoleMessage m) {
                if (m == null) return false;
                String msg = m.message() == null ? "" : m.message();
                // ResizeObserver-цикл — безобидный шум самого веб-интерфейса
                if (msg.contains("ResizeObserver loop")) return false;
                if (m.messageLevel() == android.webkit.ConsoleMessage.MessageLevel.ERROR) {
                    AppLog.w("js", msg + " @" + m.sourceId() + ":" + m.lineNumber());
                }
                return false;
            }

            @Override
            public boolean onCreateWindow(WebView view, boolean isDialog, boolean isUserGesture,
                                          android.os.Message resultMsg) {
                // target=_blank и window.open: перехватываем адрес и открываем своё окно
                final WebView probe = new WebView(MainActivity.this);
                probe.setWebViewClient(new WebViewClient() {
                    @Override
                    public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest request) {
                        openLinkWindow(request.getUrl().toString());
                        v.postDelayed(() -> {
                            try {
                                v.destroy();
                            } catch (Throwable ignored) {
                            }
                        }, 1500);
                        return true;
                    }
                });
                attachDownloadListener(probe);
                try {
                    WebView.WebViewTransport transport = (WebView.WebViewTransport) resultMsg.obj;
                    transport.setWebView(probe);
                    resultMsg.sendToTarget();
                    webView.postDelayed(() -> {
                        try {
                            probe.destroy();
                        } catch (Throwable ignored) {
                        }
                    }, 15000);                 // страховка от утечки, если окно так и не открылось
                    return true;
                } catch (Throwable t) {
                    return false;
                }
            }
        });

        attachDownloadListener(webView);

        // Скрытая верхняя панель: свайп вниз от верхней кромки возвращает её.
        webView.setOnTouchListener((v, event) -> {
            if (barVisible) return false;
            switch (event.getActionMasked()) {
                case MotionEvent.ACTION_DOWN:
                    touchStartY = event.getY();
                    edgeTracking = touchStartY < dp(56);
                    break;
                case MotionEvent.ACTION_MOVE:
                    if (edgeTracking && event.getY() - touchStartY > dp(56)) {
                        edgeTracking = false;
                        setBarVisible(true);
                    }
                    break;
                default:
                    edgeTracking = false;
                    break;
            }
            return false;
        });
    }

    /**
     * Куда отдавать ссылку:
     *  - не http(s) (mailto, tel, intent) — во внешнее приложение;
     *  - /browser/ (noVNC) — всегда в отдельное окно: внутри превью DSH
     *    страница не открывает WebSocket;
     *  - свой домен — остаётся в текущем WebView (интерфейс DSH);
     *  - остальное — в отдельное окно приложения (или в системный браузер, если так выбрано).
     */
    private boolean route(Uri uri) {
        if (uri == null) return false;
        String scheme = uri.getScheme() == null ? "" : uri.getScheme().toLowerCase(Locale.ROOT);
        String host = uri.getHost() == null ? "" : uri.getHost().toLowerCase(Locale.ROOT);
        String path = uri.getPath() == null ? "" : uri.getPath();

        if ("data".equals(scheme) || "blob".equals(scheme) || "about".equals(scheme)) {
            return false;                      // отдаём WebView, наружу такое не открыть
        }
        if (!"http".equals(scheme) && !"https".equals(scheme)) {
            openExternal(uri);
            return true;
        }
        if (path.toLowerCase(Locale.ROOT).endsWith(".apk")) {
            toast("Загружаю APK…");
            Updater.downloadAndInstall(this, uri.toString(), "dsh.apk");
            return true;
        }
        if (path.startsWith("/browser")) {
            openLinkWindow(uri.toString());
            return true;
        }
        if (needsChrome(path)) {
            // noVNC и одноразовый вход /_auth/auto требуют полноценного движка Chrome:
            // внутри WebView websockify не поднимается, а редирект «съедается» молча
            openInChrome(uri);
            return true;
        }
        // Ссылки на режимы из чата DSH открываем в их собственном окне, а не
        // уводим основной WebView с интерфейса DeepSeek Harness.
        if (HOST.equals(host) && ("/pi".equals(path) || path.startsWith("/pi/"))) {
            openPiAgent();
            return true;
        }
        if ("chat.deepseek.com".equals(host)) {
            openDeepSeekChat();
            return true;
        }
        // Hermes (иконка в боковой панели DSH) — полноэкранное окно без полосы
        // с доменом и «✕», как Pi-agent и DeepSeek chat.
        if ("hermes.x1o.ru".equals(host)) {
            openLinkWindow(uri.toString(), true);
            return true;
        }
        if (HOST.equals(host)) return false;
        if (linksInApp) {
            openLinkWindow(uri.toString());
        } else {
            openExternal(uri);
        }
        return true;
    }

    /** Ссылки, которые обязаны открываться в системном Chrome, а не внутри WebView. */
    private boolean needsChrome(String path) {
        // 1.8.1: noVNC собран без ES-модулей (/browser/viewer.html) и работает в WebView,
        // поэтому /browser/* оставляем внутри приложения. Но одноразовый вход /_auth/auto
        // в WebView бесполезен (cookie выдаётся редиректом и «съедается») — такие ссылки
        // по-прежнему уходят во внешний Chrome.
        if (path == null) return false;
        return path.toLowerCase(Locale.ROOT).startsWith("/_auth");
    }

    /**
     * Открывает ссылку в Chrome. Именно внешний браузер: noVNC требует отдельного
     * процесса и WebSocket, а /_auth/auto выдаёт одноразовый cookie — в WebView
     * это ломается (кнопка «Рабочий стол» в шапке DSH).
     */
    private void openInChrome(Uri uri) {
        try {
            Intent i = new Intent(Intent.ACTION_VIEW, uri);
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            i.setPackage("com.android.chrome");
            startActivity(i);
            return;
        } catch (Throwable ignored) {
        }
        try {
            Intent i = new Intent(Intent.ACTION_VIEW, uri);
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            if (Build.VERSION.SDK_INT >= 24) {
                i.addFlags(Intent.FLAG_ACTIVITY_REQUIRE_NON_BROWSER);   // не наш WebView
            }
            startActivity(Intent.createChooser(i, "Открыть в браузере"));
        } catch (Throwable t) {
            toast("Не нашёл браузер для этой ссылки");
        }
    }

    private void openLinkWindow(String url) {
        openLinkWindow(url, false);
    }

    private void openLinkWindow(String url, boolean bare) {
        try {
            Uri u = Uri.parse(url);
            String p = u.getPath() == null ? "" : u.getPath();
            if (needsChrome(p)) {
                openInChrome(u);
                return;
            }
        } catch (Throwable ignored) {
        }
        try {
            Intent i = new Intent(this, LinkActivity.class);
            i.putExtra(LinkActivity.EXTRA_URL, url);
            if (bare) i.putExtra(LinkActivity.EXTRA_BARE, true);
            startActivity(i);
        } catch (Throwable t) {
            openExternal(Uri.parse(url));
        }
    }

    /** Скачивание: APK — сразу в установщик, остальное — системным DownloadManager. */
    private void attachDownloadListener(final WebView view) {
        view.setDownloadListener((url, userAgent, contentDisposition, mimeType, contentLength) -> {
            if (url.startsWith("blob:") || url.startsWith("data:")) {
                toast("Такие ссылки не скачиваются в приложении");
                return;
            }
            String name = URLUtil.guessFileName(url, contentDisposition, mimeType);
            boolean isApk = url.toLowerCase(Locale.ROOT).endsWith(".apk")
                    || name.toLowerCase(Locale.ROOT).endsWith(".apk")
                    || (mimeType != null && mimeType.contains("android.package"));
            if (isApk) {
                toast("Загружаю " + name + "…");
                Updater.downloadAndInstall(this, url, name);
                return;
            }
            try {
                DownloadManager.Request req = new DownloadManager.Request(Uri.parse(url));
                String cookies = CookieManager.getInstance().getCookie(url);
                if (cookies != null) req.addRequestHeader("Cookie", cookies);
                if (userAgent != null) req.addRequestHeader("User-Agent", userAgent);
                req.setTitle(name);
                req.setDescription("Загрузка из DSH");
                req.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
                if (Build.VERSION.SDK_INT >= 29) {
                    req.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, name);
                } else {
                    java.io.File dir = getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS);
                    req.setDestinationInExternalFilesDir(this, Environment.DIRECTORY_DOWNLOADS,
                            dir == null ? name : new java.io.File(dir, name).getName());
                }
                ((DownloadManager) getSystemService(Context.DOWNLOAD_SERVICE)).enqueue(req);
                toast("Скачивание: " + name);
            } catch (Exception e) {
                toast("Не удалось скачать файл");
            }
        });
    }

    private void injectAdaptation() {
        if (webView == null || adaptJs == null || adaptJs.isEmpty()) return;
        // флаг читает адаптер: разворачивать ли «Рабочий стол» на весь экран
        webView.evaluateJavascript(
                "window.__dshDeskFull=" + (deskFull ? "true" : "false") + ";\n" + adaptJs, null);
    }

    /**
     * Масштаб текста без верхнего потолка: либо процент пользователя (50…300),
     * либо «как в системе» — тогда берётся fontScale из настроек Android.
     */
    private void applyTextZoom(int mode) {
        zoomMode = mode;
        if (webView == null) return;
        int zoom = mode < 0
                ? Math.round(100f * getResources().getConfiguration().fontScale)
                : Math.max(50, Math.min(300, mode));
        webView.getSettings().setTextZoom(zoom);
        prefs.edit().putInt("zoom", mode).apply();
    }

    /** Полный экран: статус-бар скрыт, вернуть его можно свайпом сверху. */
    private void applyFullscreen() {
        try {
            if (Build.VERSION.SDK_INT >= 30) {
                WindowInsetsController c = getWindow().getInsetsController();
                if (c != null) {
                    if (fullscreen) {
                        c.setSystemBarsBehavior(
                                WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
                        c.hide(WindowInsets.Type.statusBars());
                    } else {
                        c.show(WindowInsets.Type.statusBars());
                    }
                }
            } else {
                View decor = getWindow().getDecorView();
                int vis = decor.getSystemUiVisibility();
                if (fullscreen) vis |= View.SYSTEM_UI_FLAG_FULLSCREEN;
                else vis &= ~View.SYSTEM_UI_FLAG_FULLSCREEN;
                decor.setSystemUiVisibility(vis);
            }
            if (root != null) root.requestApplyInsets();
        } catch (Throwable ignored) {
        }
    }

    private boolean ignoresBattery() {
        try {
            android.os.PowerManager pm = (android.os.PowerManager) getSystemService(POWER_SERVICE);
            return Build.VERSION.SDK_INT < 23 || (pm != null && pm.isIgnoringBatteryOptimizations(getPackageName()));
        } catch (Throwable t) {
            return true;
        }
    }

    private boolean isNight() {
        int mode = getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK;
        return mode == Configuration.UI_MODE_NIGHT_YES;
    }

    /**
     * Складной экран и системная тема: WebView должен докладывать странице
     * prefers-color-scheme так же, как система, иначе автоматическая тема DSH
     * не переключается. На API 29–32 задаём схему явно, на 33+ её определяет
     * ночная тема активити, а страницу дополнительно поправляет JS-слой.
     */
    private void applyNightToWebView() {
        if (webView == null) return;
        boolean night = isNight();
        if (Build.VERSION.SDK_INT >= 29 && Build.VERSION.SDK_INT < 33) {
            try {
                webView.getSettings().setForceDark(
                        night ? WebSettings.FORCE_DARK_ON : WebSettings.FORCE_DARK_OFF);
            } catch (Throwable ignored) {
            }
        }
        try {
            webView.setBackgroundColor(night ? COLOR_NIGHT : COLOR_DAY);
            webView.evaluateJavascript(
                    "window.__dshSetNight&&window.__dshSetNight(" + night + ")", null);
        } catch (Throwable ignored) {
        }
    }

    // ------------------------------------------------------------------ theme / chrome

    private void applyChromeColor(int color, boolean dark) {
        try {
            applyChromeColorInner(color, dark);
        } catch (Throwable ignored) {
        }
    }

    private void applyChromeColorInner(int color, boolean dark) {
        themeColor = color;
        darkTheme = dark;
        Window w = getWindow();
        w.setBackgroundDrawable(new ColorDrawable(color));
        if (root != null) root.setBackgroundColor(color);
        if (topBar != null) {
            topBar.setBackgroundColor(color);
            titleView.setTextColor(dark ? Color.WHITE : Color.parseColor("#2F333B"));
            statusView.setTextColor(dark ? Color.parseColor("#9BA3AE") : Color.parseColor("#6B7280"));
        }
        // Режимные кнопки и настройки: тот же цвет темы, что у шапки.
        if (dsChatView != null) {
            dsChatView.setBackground(settingsChip(dark));
            dsChatView.setTextColor(Color.parseColor("#4D6BFE"));
        }
        if (piAgentView != null) {
            piAgentView.setBackground(settingsChip(dark));
            piAgentView.setTextColor(piColor(dark));
            tintCompoundIcon(piAgentView, piColor(dark));
        }
        if (menuView != null) {
            int fg = dark ? Color.parseColor("#E7E9EC") : Color.parseColor("#2F333B");
            menuView.setBackground(settingsChip(dark));
            menuView.setTextColor(fg);
            tintCompoundIcon(menuView, fg);
        }
        if (webView != null) webView.setBackgroundColor(color);

        int flags = dark ? 0
                : (Build.VERSION.SDK_INT >= 30
                    ? WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS
                    : 0);
        if (Build.VERSION.SDK_INT >= 30) {
            WindowInsetsController c = w.getInsetsController();
            if (c != null) {
                c.setSystemBarsAppearance(flags,
                        WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS);
            }
        } else {
            View decor = w.getDecorView();
            // сохраняем edge-to-edge флаги: их выставил enableEdgeToEdge()
            int vis = decor.getSystemUiVisibility()
                    | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                    | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                    | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION;
            if (dark) vis &= ~View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
            else vis |= View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
            decor.setSystemUiVisibility(vis);
        }
        if (Build.VERSION.SDK_INT >= 21) {
            w.setStatusBarColor(color);
            w.setNavigationBarColor(color);
        }
    }

    // ------------------------------------------------------------------ menu / actions

    /** Фирменный цвет Pi: #008C82 на светлом фоне, #00F0D8 на тёмном (как favicon PI WEB). */
    private int piColor(boolean dark) {
        return dark ? Color.parseColor("#00F0D8") : Color.parseColor("#008C82");
    }

    private void tintCompoundIcon(TextView v, int color) {
        try {
            android.graphics.drawable.Drawable[] dl = v.getCompoundDrawables();
            if (dl != null && dl.length > 0 && dl[0] != null) dl[0].mutate().setTint(color);
        } catch (Throwable ignored) {
        }
    }

    /** Окно чата DeepSeek внутри приложения (отдельный WebView, свой логин). */
    private void openDeepSeekChat() {
        // как и у «Настройки DSH»: верхняя панель сворачивается при открытии окна,
        // чтобы после закрытия по «✕» она не оставалась висеть
        setBarVisible(false);
        // без верхней полосы: полноэкранная страница и только плавающая «✕»
        openLinkWindow(CHAT_URL, true);
    }

    /** Окно PI WEB (Pi-agent) внутри приложения: x1o.ru/pi/ за тем же входом x1o-gate. */
    private void openPiAgent() {
        setBarVisible(false);
        openLinkWindow(PI_URL, true);
    }

    /** Заголовок подменю настроек со стрелкой «←» — возврат в основное меню. */
    private android.view.View backTitle(String title, final android.widget.TextView[] backOut) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(12), dp(10), dp(16), dp(2));
        TextView back = new TextView(this);
        back.setText("←");
        back.setTextSize(TypedValue.COMPLEX_UNIT_SP, 22);
        back.setPadding(dp(10), dp(6), dp(18), dp(6));
        back.setTextColor(darkTheme ? Color.parseColor("#E7E9EC") : Color.parseColor("#2F333B"));
        back.setContentDescription("Назад");
        row.addView(back);
        TextView t = new TextView(this);
        t.setText(title);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18);
        t.setTextColor(darkTheme ? Color.WHITE : Color.parseColor("#2F333B"));
        row.addView(t);
        if (backOut != null) backOut[0] = back;
        return row;
    }

    /** Привязать стрелку «←» к диалогу: закрыть подменю и вернуть основное меню настроек. */
    private void wireBack(final AlertDialog dlg, final TextView back) {
        if (back == null) return;
        back.setOnClickListener(v -> {
            try {
                dlg.dismiss();
            } catch (Throwable ignored) {
            }
            showMenu();
        });
    }

    /** Диалог подменю настроек с заголовком «← Заголовок». */
    private AlertDialog.Builder settingsSubmenu(String title, final TextView[] backOut) {
        AlertDialog.Builder b = new AlertDialog.Builder(this);
        b.setCustomTitle(backTitle(title, backOut));
        return b;
    }

    /** Заголовок диалога с кнопкой «✕» справа (закрывает меню настроек). */
    private android.view.View closeTitle(String title, final android.widget.TextView[] closeOut) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(18), dp(12), dp(8), dp(2));
        TextView t = new TextView(this);
        t.setText(title);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18);
        t.setTextColor(darkTheme ? Color.WHITE : Color.parseColor("#2F333B"));
        row.addView(t, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        TextView x = new TextView(this);
        x.setText("✕");
        x.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18);
        x.setGravity(Gravity.CENTER);
        x.setPadding(dp(12), dp(4), dp(12), dp(4));
        x.setTextColor(darkTheme ? Color.parseColor("#E7E9EC") : Color.parseColor("#2F333B"));
        x.setContentDescription("Закрыть");
        row.addView(x);
        if (closeOut != null) closeOut[0] = x;
        return row;
    }

    private void showMenu() {
        final String[] items = {
                "Размер текста",
                ControlService.isRunning() ? "Управление с сервера · включено" : "Управление с сервера",
                fullscreen ? "Показать статус-бар" : "Полный экран (без статус-бара)",
                linksInApp ? "Открывать ссылки: в приложении" : "Открывать ссылки: в браузере",
                "Обновить приложение",
                barVisible ? "Скрыть верхнюю панель" : "Показать верхнюю панель",
                "Чат DeepSeek",
                "Pi-agent",
                "О приложении"
        };
        final android.widget.TextView[] menuClose = new android.widget.TextView[1];
        AlertDialog.Builder menuBuilder = new AlertDialog.Builder(this);
        menuBuilder.setCustomTitle(closeTitle("Настройки DSH", menuClose));
        menuBuilder.setItems(items, (d, which) -> {
                    switch (which) {
                        case 0:
                            chooseZoom();
                            break;
                        case 1:
                            showControlDialog();
                            break;
                        case 2:
                            fullscreen = !fullscreen;
                            prefs.edit().putBoolean("fullscreen", fullscreen).apply();
                            applyFullscreen();
                            break;
                        case 3:
                            linksInApp = !linksInApp;
                            prefs.edit().putBoolean("links_in_app", linksInApp).apply();
                            toast(linksInApp ? "Ссылки будут открываться в приложении" : "Ссылки будут открываться в браузере");
                            break;
                        case 4:
                            maybeCheckUpdates(true);
                            break;
                        case 5:
                            setBarVisible(!barVisible);
                            break;
                        case 6:
                            openDeepSeekChat();
                            break;
                        case 7:
                            openPiAgent();
                            break;
                        default: {
                            final android.widget.TextView[] back = new android.widget.TextView[1];
                            AlertDialog.Builder b = settingsSubmenu("О приложении", back);
                            b.setMessage("Версия " + AppInfo.VERSION + "\nОбёртка веб-интерфейса DeepSeek Harness.\n\n"
                                    + "• сохраняет сессию входа\n"
                                    + "• не перезагружается при складывании экрана\n"
                                    + "• шапка скрыта: свайп вниз от верхней кромки открывает меню\n"
                                    + "• учитывает вырез камеры, навбар и клавиатуру\n"
                                    + "• увеличивает зоны нажатия мелких кнопок\n"
                                    + "• три режима: DeepSeek Harness, DeepSeek chat, Pi-agent\n"
                                    + "• ссылки открываются в отдельном окне приложения")
                                    .setPositiveButton("ОК", null);
                            AlertDialog dlg = b.create();
                            wireBack(dlg, back[0]);
                            dlg.show();
                            break;
                        }
                    }
                });
        AlertDialog menuDlg = menuBuilder.create();
        if (menuClose[0] != null) {
            menuClose[0].setOnClickListener(v -> {
                try {
                    menuDlg.dismiss();
                } catch (Throwable ignored) {
                }
            });
        }
        menuDlg.show();
    }

    /** Ползунок 50…300 % без фиксированных «ступенек» + режим «как в системе». */
    private void chooseZoom() {
        int current = zoomMode < 0
                ? Math.round(100f * getResources().getConfiguration().fontScale)
                : zoomMode;
        current = Math.max(50, Math.min(300, current));

        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(24), dp(18), dp(24), dp(4));

        final TextView label = new TextView(this);
        label.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        label.setText((zoomMode < 0 ? "Как в системе · " : "") + current + "%");
        box.addView(label);

        final android.widget.SeekBar bar = new android.widget.SeekBar(this);
        bar.setMax(250);                      // 50…300 %
        bar.setProgress(current - 50);
        bar.setOnSeekBarChangeListener(new android.widget.SeekBar.OnSeekBarChangeListener() {
            @Override
            public void onProgressChanged(android.widget.SeekBar sb, int progress, boolean fromUser) {
                label.setText((progress + 50) + "%");
            }

            @Override
            public void onStartTrackingTouch(android.widget.SeekBar sb) {
            }

            @Override
            public void onStopTrackingTouch(android.widget.SeekBar sb) {
            }
        });
        box.addView(bar);

        final android.widget.TextView[] back = new android.widget.TextView[1];
        AlertDialog.Builder b = settingsSubmenu("Размер текста", back);
        b.setView(box)
                .setPositiveButton("Применить", (d, w) -> applyTextZoom(bar.getProgress() + 50))
                .setNeutralButton("Как в системе", (d, w) -> applyTextZoom(-1))
                .setNegativeButton("Отмена", null);
        AlertDialog dlg = b.create();
        wireBack(dlg, back[0]);
        dlg.show();
    }

    private void setBarVisible(boolean visible) {
        barVisible = visible;
        prefs.edit().putBoolean("bar", visible).apply();
        if (topBar != null) topBar.setVisibility(visible ? View.VISIBLE : View.GONE);
        if (!visible) toast("Панель скрыта: свайп вниз от верхней кромки вернёт её");
    }

    /** На узком внешнем экране прячем декоративный «x1o.ru», чтобы три кнопки режимов поместились. */
    private void updateBarForWidth() {
        if (statusView == null) return;
        try {
            int widthDp = getResources().getConfiguration().screenWidthDp;
            // На узком экране текст убираем, но view остаётся распоркой weight=1 —
            // кнопки режимов прижаты вправо и не съезжают к заголовку.
            statusView.setText(widthDp >= 400 ? "x1o.ru" : "");
        } catch (Throwable ignored) {
        }
    }

    // ------------------------------------------------------------------ «Поделиться» из других приложений

    private void handleShareIntent(Intent intent) {
        String action = intent.getAction();
        if (!Intent.ACTION_SEND.equals(action) && !Intent.ACTION_SEND_MULTIPLE.equals(action)) return;
        java.util.ArrayList<Uri> uris = new java.util.ArrayList<>();
        if (Intent.ACTION_SEND.equals(action)) {
            Uri one = intent.getParcelableExtra(Intent.EXTRA_STREAM);
            if (one != null) uris.add(one);
        } else {
            java.util.ArrayList<Uri> many = intent.getParcelableArrayListExtra(Intent.EXTRA_STREAM);
            if (many != null) uris.addAll(many);
        }
        if (uris.isEmpty() && intent.getClipData() != null) {
            for (int i = 0; i < intent.getClipData().getItemCount(); i++) {
                uris.add(intent.getClipData().getItemAt(i).getUri());
            }
        }
        if (uris.isEmpty()) return;
        copyShared(uris);
        if (shareItems.isEmpty()) return;
        if (pageReady) askShareTarget();
        else pendingShareAsk = true;      // страница ещё грузится — спросим после onPageFinished
    }

    private String displayName(Uri uri) {
        try (android.database.Cursor c = getContentResolver().query(uri,
                new String[]{android.provider.OpenableColumns.DISPLAY_NAME}, null, null, null)) {
            if (c != null && c.moveToFirst() && !c.isNull(0)) return c.getString(0);
        } catch (Throwable ignored) {
        }
        String last = uri.getLastPathSegment();
        return last == null ? "file" : last;
    }

    private void copyShared(java.util.List<Uri> uris) {
        shareItems.clear();
        File dir = new File(getCacheDir(), "share");
        if (!dir.exists() && !dir.mkdirs()) {
            toast("Нет места для приёма файлов");
            return;
        }
        long now = System.currentTimeMillis();
        File[] old = dir.listFiles();
        if (old != null) {
            for (File f : old) {
                if (now - f.lastModified() > 7L * 24L * 60 * 60 * 1000) f.delete();
            }
        }
        long total = 0;
        for (Uri uri : uris) {
            String name = displayName(uri);
            File out = new File(dir, System.currentTimeMillis() + "-" + name.replace('/', '_'));
            try (java.io.InputStream in = getContentResolver().openInputStream(uri);
                 java.io.FileOutputStream os = new java.io.FileOutputStream(out)) {
                if (in == null) throw new java.io.IOException("пустой поток");
                byte[] buf = new byte[128 * 1024];
                int n;
                while ((n = in.read(buf)) > 0) {
                    total += n;
                    if (total > MAX_SHARE_BYTES) throw new java.io.IOException("больше 30 МБ");
                    os.write(buf, 0, n);
                }
                shareItems.add(new String[]{name, getContentResolver().getType(uri), out.getAbsolutePath()});
            } catch (Throwable t) {
                out.delete();
                toast("Не удалось прочитать «" + name + "»: " + t.getMessage());
            }
        }
    }

    /** Список чатов DSH и выбор, куда отправить присланные файлы. */
    private void askShareTarget() {
        String what = shareItems.size() == 1 ? shareItems.get(0)[0] : shareItems.size() + " файла(ов)";
        final String[] items = {
                "В папку обмена x1o.ru",
                "В текущий чат (вложением)"
        };
        new AlertDialog.Builder(this)
                .setTitle("Куда отправить: " + what)
                .setItems(items, (d, which) -> {
                    if (which == 0) shareToFolder();
                    else shareToChat();
                })
                .setNegativeButton("Отмена", null)
                .show();
    }

    /** Надёжный путь: файл уходит в /var/lib/x1o-share на сервере (кука входа уже есть). */
    private void shareToFolder() {
        final int[] left = {shareItems.size()};
        final boolean[] failed = {false};
        final java.util.List<String> names = new java.util.ArrayList<>();
        for (final String[] item : shareItems) {
            final java.io.File f = new java.io.File(item[2]);
            ShareUploader.upload(this, f, (ok, message) -> runOnUiThread(() -> {
                if (!ok) failed[0] = true;
                else names.add(f.getName());
                toast(message);
                if (--left[0] == 0) {
                    AppLog.i("share", "folder done failed=" + failed[0] + " files=" + names.size());
                    if (!failed[0]) {
                        StringBuilder paths = new StringBuilder();
                        for (String n : names) {
                            if (paths.length() > 0) paths.append(' ');
                            paths.append("/var/lib/x1o-share/").append(n);
                        }
                        pendingPathHint = paths.toString();
                        runOnUiThread(() -> {
                            if (isResumed()) insertSharePath(pendingPathHint);
                        });
                        shareItems.clear();
                    }
                }
            }));
        }
    }

    /** Возврат в приложение после шита: только здесь WebView снова в фокусе. */
    private boolean isResumed() {
        return webView != null && webView.hasWindowFocus();
    }

    /**
     * Подсказка пути в поле ввода DSH. Пробуем три способа подряд (execCommand,
     * синтетическая вставка, beforeinput) и пишем в журнал, какой сработал —
     * в WebView execCommand иногда возвращает true, но текст не остаётся.
     */
    private void insertSharePath(final String paths) {
        insertSharePath(paths, 0);
    }

    private void insertSharePath(final String paths, final int attempt) {
        final String safe = paths.replace("\\", "\\\\").replace("'", "\\'");
        final int delay = attempt == 0 ? 800 : 1500;
        webView.postDelayed(() -> {
            if (webView == null) return;
            webView.requestFocus();
            String js = "(function(){var text='" + safe + " ';"
                    + "var el=document.querySelector('[contenteditable=\"true\"]')"
                    + "||document.querySelector('[role=\"textbox\"]')"
                    + "||document.querySelector('textarea');"
                    + "if(!el) return 'no-composer';"
                    + "if(!document.hasFocus()) return 'nofocus';"
                    + "var before=(el.innerText||el.value||'').length;"
                    + "function has(){return ((el.innerText||el.value||'').indexOf('" + safe + "')>=0);}"
                    + "function put(t){"
                    + " try{el.focus();var s=window.getSelection();var r=document.createRange();"
                    + " r.selectNodeContents(el);r.collapse(false);s.removeAllRanges();s.addRange(r);}catch(e){}"
                    + " try{document.execCommand('insertText',false,t);}catch(e){}"
                    + " if(has())return 'exec';"
                    + " try{var dt=new DataTransfer();dt.setData('text/plain',t);"
                    + " el.dispatchEvent(new ClipboardEvent('paste',{bubbles:true,cancelable:true,clipboardData:dt}));}catch(e){}"
                    + " if(has())return 'paste';"
                    + " try{el.dispatchEvent(new InputEvent('beforeinput',{bubbles:true,cancelable:true,inputType:'insertText',data:t}));"
                    + " el.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText',data:t}));}catch(e){}"
                    + " if(has())return 'beforeinput';"
                    + " if(el.tagName==='TEXTAREA'||el.tagName==='INPUT'){el.value=(el.value||'')+t;"
                    + " el.dispatchEvent(new Event('input',{bubbles:true}));}"
                    + " return has()?'value':'no';}"
                    + "var how=put(text);"
                    + "var after=(el.innerText||el.value||'').length;"
                    + "return how+':'+before+'->'+after+':'+el.tagName+':'+(el.className||'').toString().slice(0,24);})()";
            webView.evaluateJavascript(js, v -> {
                AppLog.i("share", "path hint[" + attempt + "] " + v);
                boolean noFocus = v != null && v.contains("nofocus");
                if (noFocus && attempt < 5) {
                    insertSharePath(paths, attempt + 1);
                    return;
                }
                if (v != null && (v.contains("exec") || v.contains("paste")
                        || v.contains("beforeinput") || v.contains("value"))) {
                    toast("Путь вставлен в поле ввода — нажмите «Отправить»");
                } else if (v != null && v.contains("no-composer")) {
                    toast("Поле ввода не найдено — путь в буфере");
                    copyPathToClipboard(paths);
                } else {
                    toast("Путь скопирован — вставьте кнопкой «Вставить»");
                    copyPathToClipboard(paths);
                }
            });
        }, 800);
    }

    private void copyPathToClipboard(String paths) {
        try {
            android.content.ClipboardManager cm = (android.content.ClipboardManager)
                    getSystemService(CLIPBOARD_SERVICE);
            if (cm != null) {
                cm.setPrimaryClip(android.content.ClipData.newPlainText("DSH", paths));
            }
        } catch (Throwable ignored) {
        }
    }

    /** Второй путь: вложить в текущий чат. Кнопку «прикрепить» нажимаем сами. */
    private void shareToChat() {
        if (totalShareBytes() > 12L * 1024 * 1024) {
            toast("Больше 12 МБ — отправьте в папку обмена");
            return;
        }
        String js = "(async()=>{"
                + "const list=" + shareListJson() + ";"
                + "const pick=(sel,pred)=>{const els=[...document.querySelectorAll(sel)];"
                + "return els.find(pred)||null;};"
                + "let input=document.querySelector('input[type=file]');"
                + "if(!input){const btn=pick('button,[role=button]',b=>{"
                + "const s=((b.getAttribute('aria-label')||'')+' '+(b.getAttribute('title')||'')).toLowerCase();"
                + "return /add files|прикреп|добав.*файл|attach|paperclip/.test(s);});"
                + "if(btn) btn.click();"
                + "const t0=Date.now();"
                + "while(!input && Date.now()-t0<6000){await new Promise(r=>setTimeout(r,200));"
                + "input=document.querySelector('input[type=file]');}}"
                + "if(!input) return 'no-input';"
                + "const dt=new DataTransfer();"
                + "for(let i=0;i<list.length;i++){"
                + "const parts=[];let off=0;"
                + "while(off<list[i].size){const chunk=DshAndroid.readSharedChunk(i,off,4194304);"
                + "if(!chunk)break;const bin=atob(chunk);const u=new Uint8Array(bin.length);"
                + "for(let k=0;k<bin.length;k++)u[k]=bin.charCodeAt(k);parts.push(u);off+=u.length;}"
                + "dt.items.add(new File(parts,list[i].name,{type:list[i].type}));}"
                + "input.files=dt.files;input.dispatchEvent(new Event('change',{bubbles:true}));"
                + "return 'ok:'+list.length;})()";
        webView.evaluateJavascript(js + ".then(function(r){DshAndroid.shareResult(r);})"
                + ".catch(function(e){DshAndroid.shareResult('err:'+e);})", null);
    }

    private long totalShareBytes() {
        long sum = 0;
        for (String[] it : shareItems) {
            try {
                sum += new java.io.File(it[2]).length();
            } catch (Throwable ignored) {
            }
        }
        return sum;
    }

    private String shareListJson() {
        org.json.JSONArray arr = new org.json.JSONArray();
        for (String[] it : shareItems) {
            try {
                arr.put(new org.json.JSONObject()
                        .put("name", it[0])
                        .put("type", it[1] == null ? "application/octet-stream" : it[1])
                        .put("size", new java.io.File(it[2]).length()));
            } catch (Throwable ignored) {
            }
        }
        return arr.toString();
    }

    // ------------------------------------------------------------------ управление с сервера

    private String controlStatus() {
        boolean a11y = AccessibilityAgent.get() != null;
        boolean notif = NotificationAgent.connected();
        boolean shot = ScreenCapture.ready();
        String token = prefs.getString("ctrl_token", "");
        boolean auto = prefs.getBoolean("ctrl_autostart", false) || !token.isEmpty();
        return "Служба: " + (ControlService.isRunning() ? "включена" : "выключена") + "\n"
                + "Автозапуск: " + (auto ? "включён" : "выключен") + "\n"
                + "Токен: " + (token.isEmpty() ? "не задан" : "задан") + "\n"
                + "Спец. возможности: " + (a11y ? "включены" : "выключены") + "\n"
                + "Доступ к уведомлениям: " + (notif ? "есть" : "нет") + "\n"
                + "Захват экрана: " + (shot ? "разрешён" : "нет") + "\n"
                + "Батарея: " + (ignoresBattery() ? "без ограничений" : "оптимизируется (Honor выгрузит)");
    }

    /** Диалог подключения телефона к мосту x1o.ru (паринг токеном). */
    private void showControlDialog() {
        final String token = prefs.getString("ctrl_token", "");
        final boolean safOn = !prefs.getString("saf_tree", "").isEmpty();
        final boolean allFiles = allFilesGranted();

        // локальное состояние: меняется переключателями, применяется только «Сохранить»
        final boolean[] stService = {ControlService.isRunning() || !token.isEmpty()};
        final boolean[] stBattery = {ignoresBattery()};
        final boolean[] stOverlay = {Settings.canDrawOverlays(this)};
        final boolean[] stA11y = {AccessibilityAgent.get() != null};
        final boolean[] stNotif = {NotificationAgent.connected()};
        final boolean a11yOn = AccessibilityAgent.get() != null;
        // скриншоты работают и без MediaProjection — через службу доступности
        final boolean[] stShot = {ScreenCapture.ready() || a11yOn};
        final boolean[] stFiles = {allFiles};
        final boolean[] stSaf = {safOn};

        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(20), dp(4), dp(20), dp(4));

        TextView hint = new TextView(this);
        hint.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        hint.setTextColor(darkTheme ? Color.parseColor("#9BA3AE") : Color.parseColor("#6B7280"));
        hint.setText("Переключайте пункты и нажмите «Сохранить» — диалог не закроется. Версия "
                + AppInfo.VERSION);
        box.addView(hint);

        final EditText tokenField = new EditText(this);
        tokenField.setHint("Токен из сообщения «DSH: управление»");
        tokenField.setText(token);
        tokenField.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13);
        tokenField.setTextIsSelectable(true);
        tokenField.setLongClickable(true);
        tokenField.setFocusableInTouchMode(true);
        tokenField.setInputType(android.text.InputType.TYPE_CLASS_TEXT
                | android.text.InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        tokenField.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_DONE);

        LinearLayout tokenRow = new LinearLayout(this);
        tokenRow.setOrientation(LinearLayout.HORIZONTAL);
        tokenRow.setGravity(Gravity.CENTER_VERTICAL);
        tokenRow.addView(tokenField, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        TextView pasteBtn = new TextView(this);
        pasteBtn.setText("Вставить");
        pasteBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        pasteBtn.setGravity(Gravity.CENTER);
        pasteBtn.setPadding(dp(12), dp(8), dp(12), dp(8));
        pasteBtn.setTextColor(darkTheme ? Color.parseColor("#E7E9EC") : Color.parseColor("#2F333B"));
        pasteBtn.setBackground(settingsChip(darkTheme));
        pasteBtn.setOnClickListener(v -> pasteInto(tokenField));
        LinearLayout.LayoutParams pasteLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        pasteLp.leftMargin = dp(8);
        tokenRow.addView(pasteBtn, pasteLp);
        box.addView(tokenRow);

        final java.util.List<android.widget.Switch> switches = new java.util.ArrayList<>();

        final android.widget.Switch service = addSwitchRow(box, switches, "Служба управления",
                "мост с сервером: команды, скриншоты, файлы", stService[0],
                (b, on) -> stService[0] = on);
        final android.widget.Switch battery = addSwitchRow(box, switches, "Не экономить батарею",
                "без этого MagicOS выгружает службу", stBattery[0], (b, on) -> stBattery[0] = on);
        final android.widget.Switch overlay = addSwitchRow(box, switches, "Поверх других приложений",
                "нужно, чтобы открывать приложения с сервера", stOverlay[0],
                (b, on) -> stOverlay[0] = on);
        final android.widget.Switch a11y = addSwitchRow(box, switches, "Специальные возможности",
                "жесты, ввод текста, разбор экрана", stA11y[0], (b, on) -> stA11y[0] = on);
        final android.widget.Switch notif = addSwitchRow(box, switches, "Доступ к уведомлениям",
                "чтение и сброс уведомлений", stNotif[0], (b, on) -> stNotif[0] = on);
        // «Скриншоты» показываем только когда служба доступности выключена: она и есть
        // штатный путь съёмки, а переключатель при живой службе — лишний и сбивал с толку.
        final android.widget.Switch shot = a11yOn ? null
                : addSwitchRow(box, switches, "Скриншоты",
                        "нужно разрешение MediaProjection (запасной путь)",
                        stShot[0], (b, on) -> stShot[0] = on);
        final android.widget.Switch files = addSwitchRow(box, switches, "Все файлы",
                "прямое чтение filehash/pull", stFiles[0], (b, on) -> stFiles[0] = on);
        final android.widget.Switch saf = addSwitchRow(box, switches, "Папка для файлов (SAF)",
                "альтернатива «Все файлы» без широкого доступа", stSaf[0],
                (b, on) -> stSaf[0] = on);

        final boolean[] stDeskFull = {deskFull};
        final android.widget.Switch desk = addSwitchRow(box, switches, "Рабочий стол на весь экран",
                "панель VNC занимает весь телефон, без чата и шапки", stDeskFull[0],
                (b, on) -> stDeskFull[0] = on);

        final boolean[] stSteps = {StepCounter.enabled(this)};
        final android.widget.Switch steps = addSwitchRow(box, switches, "Шаги с сенсора",
                "работает без Health Connect, отправка раз в час", stSteps[0],
                (b, on) -> stSteps[0] = on);

        box.addView(link("Журнал: поделиться — " + AppLog.describe(), v -> shareLogs()));
        box.addView(link("Журнал: очистить", v -> {
            AppLog.clear();
            toast("Журнал очищен");
        }));
        box.addView(link("Автозапуск в Honor (настройки)", v -> {
            try {
                startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                        Uri.parse("package:" + getPackageName())));
            } catch (Throwable t) {
                toast("Раздел не открылся");
            }
        }));

        ScrollView scroller = new ScrollView(this);
        scroller.setFillViewport(false);
        scroller.addView(box, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        final android.widget.TextView[] back = new android.widget.TextView[1];
        AlertDialog.Builder b = settingsSubmenu("Управление с сервера", back);
        b.setView(scroller)
                .setPositiveButton("Сохранить", (d, w) -> {
                    prefs.edit().putString("ctrl_token", tokenField.getText().toString().trim()).apply();
                    applyControlSettings(stService[0], stBattery[0], stOverlay[0], stA11y[0],
                            stNotif[0], shot != null && stShot[0], stFiles[0], stSaf[0], safOn,
                            stSteps[0], stDeskFull[0]);
                })
                .setNegativeButton("Отмена", null);
        AlertDialog dlg = b.create();
        wireBack(dlg, back[0]);
        dlg.show();
    }

    /** Применяет выбранное в диалоге: служба и SAF — сразу, системные разрешения — экранами. */
    private void applyControlSettings(boolean service, boolean battery, boolean overlay,
                                      boolean a11y, boolean notif, boolean shot,
                                      boolean files, boolean saf, boolean safWasOn,
                                      boolean stepsOn, boolean deskFullOn) {
        if (service) {
            if (!prefs.getString("ctrl_token", "").isEmpty()) {
                prefs.edit().putBoolean("ctrl_autostart", true).apply();
                ensureNotificationPermission();
                startControl();
            } else {
                toast("Для службы нужен токен");
            }
        } else {
            prefs.edit().putBoolean("ctrl_autostart", false).apply();
            stopService(new Intent(this, ControlService.class));
        }

        if (saf != safWasOn) {
            if (saf) pickSafTree();
            else prefs.edit().putString("saf_tree", "").apply();
        }

        // Скриншоты: при живой службе доступности разрешение MediaProjection не нужно —
        // именно из-за него система считала приложение «показывающим экран».
        boolean a11yReady = AccessibilityAgent.get() != null;
        if (shot) {
            if (a11yReady) {
                toast("Скриншоты работают через службу доступности");
                if (ScreenCapture.ready()) ScreenCapture.release();
            } else if (!ScreenCapture.ready()) {
                webView.postDelayed(this::requestProjection, 400);
            }
        } else if (ScreenCapture.ready()) {
            ScreenCapture.release();
        }

        if (deskFullOn != deskFull) {
            deskFull = deskFullOn;
            prefs.edit().putBoolean("desk_full", deskFull).apply();
            if (webView != null) {
                webView.evaluateJavascript("window.__dshSetDeskFull && window.__dshSetDeskFull("
                        + (deskFull ? "true" : "false") + ")", null);
            }
            toast(deskFull ? "Рабочий стол на весь экран" : "Рабочий стол в обычной панели");
        }

        if (stepsOn != StepCounter.enabled(this)) {
            if (stepsOn && !StepCounter.permissionGranted(this)) {
                toast("Разрешите физическую активность");
                StepCounter.setEnabled(this, true);
                requestStepPermission();
            } else {
                StepCounter.setEnabled(this, stepsOn);
                if (stepsOn) StepService.start(this);
                else StepService.stop(this);
            }
        }

        java.util.List<String> todo = new java.util.ArrayList<>();
        if (battery && !ignoresBattery()) todo.add("battery");
        if (overlay && !Settings.canDrawOverlays(this)) todo.add("overlay");
        if (a11y && AccessibilityAgent.get() == null) todo.add("a11y");
        if (notif && !NotificationAgent.connected()) todo.add("notif");
        if (files && !allFilesGranted()) todo.add("files");

        if (!todo.isEmpty()) {
            toast("Открою настройки: " + todo.size() + " пункт(а) — включите их и вернитесь");
            String first = todo.get(0);
            if ("battery".equals(first)) askIgnoreBattery();
            else if ("overlay".equals(first)) openOverlaySettings();
            else if ("a11y".equals(first)) openAccessibilitySettings();
            else if ("notif".equals(first)) openNotificationAccessSettings();
            else openAllFilesSettings();
        } else {
            toast("Настройки сохранены");
        }
    }

    private boolean allFilesGranted() {
        try {
            return Build.VERSION.SDK_INT < 30 || android.os.Environment.isExternalStorageManager();
        } catch (Throwable t) {
            return true;
        }
    }

    private void openOverlaySettings() {
        try {
            startActivity(new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                    Uri.parse("package:" + getPackageName())));
        } catch (Throwable t) {
            toast("Раздел не открылся");
        }
    }

    private void openAccessibilitySettings() {
        // сначала пытаемся открыть карточку именно DSH (скрытое, но поддерживаемое действие)
        try {
            android.content.ComponentName cn =
                    new android.content.ComponentName(this, AccessibilityAgent.class);
            Intent details = new Intent("android.settings.ACCESSIBILITY_DETAILS_SETTINGS");
            details.putExtra(Intent.EXTRA_COMPONENT_NAME, cn);
            startActivity(details);
            AppLog.i("a11y", "открыта карточка службы DSH в настройках");
            return;
        } catch (Throwable ignored) {
        }
        try {
            startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS));
        } catch (Throwable t) {
            toast("Раздел не открылся");
        }
    }

    private void openNotificationAccessSettings() {
        try {
            startActivity(new Intent("android.settings.ACTION_NOTIFICATION_LISTENER_SETTINGS"));
        } catch (Throwable t) {
            toast("Раздел не открылся");
        }
    }

    /** Системная карточка приложения: там включают «Физическую активность» вручную. */
    private void openAppDetails() {
        try {
            startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                    Uri.parse("package:" + getPackageName())));
        } catch (Throwable t) {
            AppLog.w("steps", "настройки приложения не открылись: " + t);
            toast("Раздел не открылся");
        }
    }

    /** Живая активность: через неё мост выполняет JS в странице (диагностика). */
    private static volatile MainActivity current;

    /**
     * Выполнить выражение в главном WebView и вернуть результат.
     *
     * Нужно для разбора вёрстки с сервера (`phone js`): померить прямоугольники,
     * provерить computed style, не пересобирая APK. Возвращает null, если ответа нет.
     */
    public static String evalJsSync(String code, long timeoutMs) {
        MainActivity a = current;
        if (a == null || a.webView == null || code == null || code.isEmpty()) return null;
        final String[] out = new String[1];
        final java.util.concurrent.CountDownLatch latch =
                new java.util.concurrent.CountDownLatch(1);
        a.webView.post(() -> {
            try {
                a.webView.evaluateJavascript(code, value -> {
                    out[0] = value;
                    latch.countDown();
                });
            } catch (Throwable t) {
                AppLog.w("js", "evaluateJavascript не удалось: " + t);
                latch.countDown();
            }
        });
        try {
            if (!latch.await(timeoutMs, java.util.concurrent.TimeUnit.MILLISECONDS)) {
                AppLog.w("js", "нет ответа за " + timeoutMs + " мс");
                return null;
            }
        } catch (InterruptedException ie) {
            return null;
        }
        return out[0];
    }

    /**
     * Разрешение на физическую активность: без него сенсор шагов не читается.
     *
     * Запрос идёт только по явному тапу и только из активной (RESUMED) активности:
     * на Honor диалог, показанный из фона или из приостановленной активности,
     * рисуется, но не принимает касания — «залипшее окно». Перед запросом служба
     * шагов останавливается, чтобы фоновый старт не показал второе окно.
     */
    private void requestStepPermission() {
        if (StepCounter.permissionGranted(this)) {
            StepCounter.setEnabled(this, true);
            StepService.start(this);
            toast("Доступ к физической активности уже есть");
            AppLog.i("steps", "ACTIVITY_RECOGNITION granted=true (уже было)");
            return;
        }
        if (isFinishing() || isDestroyed()) {
            AppLog.w("steps", "запрос разрешения отменён: активность закрывается");
            return;
        }
        if (stepRequestPending) {
            AppLog.w("steps", "запрос разрешения уже показан — второй не открываю");
            toast("Диалог уже открыт");
            return;
        }
        StepService.stop(this);
        stepRequestPending = true;
        AppLog.i("steps", "requested ACTIVITY_RECOGNITION");
        try {
            requestPermissions(new String[]{"android.permission.ACTIVITY_RECOGNITION"}, REQ_STEPS);
            boolean focused = getWindow() != null && getWindow().getDecorView().hasWindowFocus();
            AppLog.i("steps", "dialog shown (activity=MainActivity, resumed=true, focus="
                    + focused + ")");
        } catch (Throwable t) {
            stepRequestPending = false;
            AppLog.e("steps", "диалог разрешения не открылся", t);
            toast("Диалог не открылся — откройте настройки приложения");
        }
    }

    /** Сколько насчитал аппаратный счётчик и когда уходили данные. */
    private void showStepsState() {
        final android.widget.TextView text = new android.widget.TextView(this);
        JSONObject diag = StepCounter.snapshot(this);
        try {
            diag.put("version", AppInfo.VERSION);
            diag.put("sdk", Build.VERSION.SDK_INT);
            diag.put("rationale", shouldShowRequestPermissionRationale(
                    "android.permission.ACTIVITY_RECOGNITION"));
            diag.put("service_running", StepService.isRunning());
            diag.put("control_running", ControlService.isRunning());
            diag.put("shot_granted", ScreenCapture.ready());
        } catch (Throwable ignored) {
        }
        try {
            text.setText(diag.toString(2));
        } catch (Throwable t) {
            text.setText(diag.toString());
        }
        text.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        text.setTextIsSelectable(true);
        text.setPadding(dp(20), dp(8), dp(20), dp(8));
        ScrollView sc = new ScrollView(this);
        sc.addView(text);
        boolean grantedNow = StepCounter.permissionGranted(this);
        AlertDialog.Builder b = new AlertDialog.Builder(this)
                .setTitle("Шаги с сенсора")
                .setView(sc);
        if (grantedNow) {
            b.setPositiveButton("Отправить сейчас", (d, w) ->
                    StepCounter.send(this, true, (ok, message, data) ->
                            runOnUiThread(() -> toast((ok ? "Отправлено: " : "Не вышло: ")
                                    + message))));
            b.setNeutralButton("Системные настройки", (d, w) -> openAppDetails());
        } else {
            // главная кнопка — именно разрешение: снаружи его выдать нельзя
            b.setPositiveButton("Разрешить шаги", (d, w) -> requestStepPermission());
            b.setNeutralButton("Настройки приложения", (d, w) -> openAppDetails());
        }
        b.setNegativeButton("Закрыть", null).create().show();
    }

    /** Разрешения Health Connect: системный экран выдачи (Android 14+). */
    private void requestHealthPermissions() {
        if (Build.VERSION.SDK_INT < 34) {
            toast("Health Connect есть только с Android 14");
            return;
        }
        if (!HealthAgent.supported(this)) {
            toast("Health Connect на этом телефоне недоступен");
            return;
        }
        AppLog.i("health", "запрос разрешений Health Connect");
        requestPermissions(HealthAgent.PERMISSIONS, REQ_HEALTH);
    }

    /** Состояние синхронизации здоровья + ручная проверка. */
    private void showHealthState() {
        JSONObject st = HealthSync.status(this);
        final android.widget.TextView text = new android.widget.TextView(this);
        text.setText(st.toString());
        text.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        text.setTextIsSelectable(true);
        text.setPadding(dp(20), dp(8), dp(20), dp(8));
        ScrollView sc = new ScrollView(this);
        sc.addView(text);
        new AlertDialog.Builder(this)
                .setTitle("Здоровье: Health Connect")
                .setView(sc)
                .setPositiveButton("Проверить сейчас", (d, w) -> {
                    toast("Читаю Health Connect…");
                    HealthSync.runNow(this, true, (ok, message, data) ->
                            runOnUiThread(() -> toast((ok ? "Отправлено: " : "Не вышло: ")
                                    + message)));
                })
                .setNeutralButton("Разрешения", (d, w) -> requestHealthPermissions())
                .setNegativeButton("Закрыть", null)
                .create()
                .show();
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(requestCode, permissions, results);
        if (requestCode == REQ_STEPS) {
            stepRequestPending = false;
            boolean ok = results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED;
            // строка для проверки с сервера: phone logs | grep ACTIVITY_RECOGNITION
            AppLog.i("steps", "ACTIVITY_RECOGNITION granted=" + ok);
            if (ok) {
                StepCounter.setEnabled(this, true);
                StepService.start(this);
                toast("Шаги включены");
            } else {
                boolean canAsk = true;
                try {
                    canAsk = shouldShowRequestPermissionRationale("android.permission.ACTIVITY_RECOGNITION");
                } catch (Throwable ignored) {
                }
                if (!canAsk) {
                    // отказ «больше не спрашивать»: диалога больше не будет, только настройки
                    toast("Разрешение отключено — открою настройки приложения");
                    openAppDetails();
                } else {
                    toast("Без разрешения счётчик шагов не читается");
                }
            }
            return;
        }
        if (requestCode != REQ_HEALTH) return;
        int granted = 0;
        for (int r : results) {
            if (r == PackageManager.PERMISSION_GRANTED) granted++;
        }
        AppLog.i("health", "разрешения Health Connect: " + granted + "/" + permissions.length);
        if (granted == 0) {
            toast("Разрешения не выданы — открою настройки Health Connect");
            openHealthConnectSettings();
            return;
        }
        HealthSync.setEnabled(this, true);
        toast("Разрешений: " + granted + "/" + permissions.length + " — включил синхронизацию");
        HealthSync.runNow(this, true, (ok, message, data) ->
                runOnUiThread(() -> toast((ok ? "Здоровье: " : "Здоровье не вышло: ") + message)));
    }

    /**
     * Экран Health Connect для этого приложения.
     *
     * На Honor «Здоровье и спорт» — отдельный системный модуль: обычный
     * requestPermissions он не показывает, поэтому пробуем три намерения по
     * порядку и пишем в журнал, что именно сработало.
     */
    private void openHealthConnectSettings() {
        Intent[] chain;
        String[] names;
        try {
            chain = new Intent[]{HealthAgent.manageIntent(this), HealthAgent.requestIntent(this),
                    HealthAgent.settingsIntent()};
            names = new String[]{"manage_permissions", "request_permissions", "hc_settings"};
        } catch (Throwable t) {
            AppLog.e("health", "не удалось собрать намерения Health Connect", t);
            toast("Health Connect недоступен");
            return;
        }
        for (int i = 0; i < chain.length; i++) {
            Intent intent = chain[i].addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            try {
                startActivity(intent);
                AppLog.i("health", "открыт экран Health Connect: " + names[i]);
                return;
            } catch (Throwable t) {
                AppLog.w("health", "экран " + names[i] + " не открылся: " + t);
            }
        }
        toast("Раздел Health Connect на телефоне не открылся — см. журнал");
    }

    /** Строка настройки со переключателем; возвращает Switch для мастера. */
    private android.widget.Switch addSwitchRow(LinearLayout parent,
                                               java.util.List<android.widget.Switch> all,
                                               String title, String subtitle, boolean checked,
                                               android.widget.CompoundButton.OnCheckedChangeListener onChange) {
        View row = switchRow(title, subtitle, checked, onChange);
        parent.addView(row);
        android.widget.Switch sw = null;
        try {
            sw = (android.widget.Switch) ((ViewGroup) row).getChildAt(1);
            all.add(sw);
        } catch (Throwable ignored) {
        }
        return sw;
    }

    /** Вставка из системного буфера в поле: coerceToText работает и с content-URI. */
    private void pasteInto(EditText field) {
        try {
            android.content.ClipboardManager cm = (android.content.ClipboardManager)
                    getSystemService(CLIPBOARD_SERVICE);
            if (cm == null || !cm.hasPrimaryClip() || cm.getPrimaryClip() == null
                    || cm.getPrimaryClip().getItemCount() == 0) {
                toast("Буфер пуст");
                return;
            }
            CharSequence text = cm.getPrimaryClip().getItemAt(0).coerceToText(this);
            String value = text == null ? "" : text.toString().trim();
            if (value.isEmpty()) {
                toast("Буфер пуст");
                return;
            }
            field.setText(value);
            field.setSelection(value.length());
            toast("Вставлено из буфера");
        } catch (Throwable t) {
            toast("Не удалось прочитать буфер");
        }
    }

    /** Первый запуск после обновления: показываем шапку и подсказываем жест. */
    private void showFirstRunHint() {
        try {
            String seen = prefs.getString("last_seen_version", "");
            if (AppInfo.VERSION.equals(seen)) return;
            prefs.edit().putString("last_seen_version", AppInfo.VERSION).apply();
            setBarVisible(true);
            toast("Свайп вниз от верхней кромки — меню и настройки DSH");
            webView.postDelayed(() -> {
                if (!prefs.getBoolean("bar", false)) setBarVisible(false);
            }, 5000);
        } catch (Throwable ignored) {
        }
    }

    /** Отдаёт журнал в шаринг (и копию в «Загрузки»). */
    private void shareLogs() {
        try {
            java.io.File f = AppLog.export();
            Uri uri = Updater.saveToDownloads(this, f, "text/plain");
            Intent send = new Intent(Intent.ACTION_SEND).setType("text/plain");
            send.putExtra(Intent.EXTRA_SUBJECT, "DSH logs " + AppInfo.VERSION);
            if (uri != null) {
                send.putExtra(Intent.EXTRA_STREAM, uri);
                send.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            } else {
                send.putExtra(Intent.EXTRA_TEXT, "файл: " + f.getAbsolutePath());
            }
            AppLog.i("log", "share " + f.getName() + " " + f.length() + "B");
            startActivity(Intent.createChooser(send, "Поделиться журналом"));
        } catch (Throwable t) {
            AppLog.e("log", "share failed", t);
            toast("Не удалось поделиться журналом");
        }
    }

    // ------------------------------------------------------------------ обновления

    /** Проверка манифеста версии: вручную — всегда, автоматически — не чаще раза в сутки. */
    private void maybeCheckUpdates(final boolean manual) {
        long last = prefs.getLong("update_last_check", 0L);
        if (!manual && System.currentTimeMillis() - last < 24L * 60L * 60L * 1000L) return;
        prefs.edit().putLong("update_last_check", System.currentTimeMillis()).apply();
        if (manual) toast("Проверяю обновления…");
        new Thread(() -> {
            try {
                org.json.JSONObject m = Updater.fetch();
                int remote = m.optInt("versionCode", 0);
                int current = Updater.currentVersionCode(this);
                int skipped = prefs.getInt("update_skipped", 0);
                if (remote <= current) {
                    if (manual) runOnUiThread(() -> toast("У вас последняя версия " + AppInfo.VERSION));
                    return;
                }
                if (!manual && remote == skipped) return;
                runOnUiThread(() -> showUpdateDialog(m, manual));
            } catch (Throwable t) {
                if (manual) runOnUiThread(() -> toast("Не удалось проверить: " + t.getMessage()));
            }
        }, "dsh-check").start();
    }

    private void showUpdateDialog(final org.json.JSONObject m, boolean manual) {
        final int code = m.optInt("versionCode", 0);
        final String name = m.optString("versionName", String.valueOf(code));
        final String apk = m.optString("apk", "");
        final boolean mandatory = m.optBoolean("mandatory", false);
        CharSequence text = m.optString("notesHtml", "");
        if (text.length() > 0) {
            text = android.text.Html.fromHtml(text.toString(), android.text.Html.FROM_HTML_MODE_LEGACY);
        } else {
            StringBuilder sb = new StringBuilder();
            org.json.JSONArray notes = m.optJSONArray("notes");
            if (notes != null) {
                for (int i = 0; i < notes.length(); i++) {
                    sb.append("• ").append(notes.optString(i)).append('\n');
                }
            }
            text = sb.length() == 0 ? "Новая версия приложения." : sb.toString();
        }
        final android.widget.TextView[] back = new android.widget.TextView[1];
        AlertDialog.Builder b = manual
                ? settingsSubmenu("Доступно обновление " + name, back)
                : new AlertDialog.Builder(this).setTitle("Доступно обновление " + name);
        b.setMessage(text)
                .setPositiveButton("Обновить", (d, w) -> {
                    if (apk.isEmpty()) {
                        toast("В манифесте нет ссылки на APK");
                        return;
                    }
                    if (!Updater.canInstall(this)) {
                        toast("Разрешите «Установка неизвестных приложений» для DSH");
                        Updater.openInstallSettings(this);
                        return;
                    }
                    Updater.downloadAndInstall(this, apk, "dsh-" + name + ".apk");
                    toast("Загрузка обновления пошла — подтвердите установку");
                })
                .setNegativeButton("Позже", null);
        if (!mandatory) {
            b.setNeutralButton("Пропустить версию", (d, w) -> {
                Updater.skip(this, code);
                toast("Версия " + name + " пропущена");
            });
        }
        AlertDialog dlg = b.create();
        wireBack(dlg, back[0]);
        dlg.show();
    }

    /** Закрывает диалог, если он ещё открыт (переключатели уводят в системные настройки). */
    private void dismissQuietly(AlertDialog[] holder) {
        try {
            if (holder != null && holder[0] != null && holder[0].isShowing()) holder[0].dismiss();
        } catch (Throwable ignored) {
        }
    }

    /**
     * Кнопка настроек в стиле DSH: нейтральная поверхность, тонкая рамка,
     * скругление 8 dp (--dsw-radius-sm) — без акцентного синего.
     */
    private android.graphics.drawable.Drawable settingsChip(boolean dark) {
        android.graphics.drawable.GradientDrawable bg = new android.graphics.drawable.GradientDrawable();
        bg.setShape(android.graphics.drawable.GradientDrawable.RECTANGLE);
        bg.setCornerRadius(dp(8));
        bg.setColor(Color.parseColor(dark ? "#1E222A" : "#F1F2F4"));
        bg.setStroke(dp(1), Color.parseColor(dark ? "#2C313B" : "#D8DBE0"));
        return bg;
    }

    /** Строка настройки: заголовок и пояснение слева, переключатель справа. */
    private View switchRow(String title, String subtitle, boolean checked,
                           android.widget.CompoundButton.OnCheckedChangeListener onChange) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(0, dp(10), 0, dp(10));

        LinearLayout texts = new LinearLayout(this);
        texts.setOrientation(LinearLayout.VERTICAL);

        TextView t = new TextView(this);
        t.setText(title);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        t.setTextColor(darkTheme ? Color.WHITE : Color.parseColor("#2F333B"));
        texts.addView(t);

        TextView sub = new TextView(this);
        sub.setText(subtitle);
        sub.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11);
        sub.setTextColor(darkTheme ? Color.parseColor("#9BA3AE") : Color.parseColor("#6B7280"));
        sub.setPadding(0, dp(2), dp(8), 0);
        texts.addView(sub);

        row.addView(texts, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        android.widget.Switch sw = new android.widget.Switch(this);
        sw.setChecked(checked);
        sw.setShowText(false);
        sw.setOnCheckedChangeListener(onChange);
        row.addView(sw, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        return row;
    }

    private TextView link(String text, View.OnClickListener click) {
        TextView v = new TextView(this);
        v.setText(text);
        v.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14);
        v.setTextColor(Color.parseColor(isNight() ? "#8AB4FF" : "#2F64C8"));
        v.setPadding(0, dp(12), 0, dp(12));
        v.setOnClickListener(click);
        return v;
    }

    private void startControl() {
        Intent intent = new Intent(this, ControlService.class);
        try {
            if (Build.VERSION.SDK_INT >= 26) startForegroundService(intent);
            else startService(intent);
        } catch (Throwable t) {
            toast("Не удалось запустить службу: " + t.getMessage());
        }
    }

    private void ensureNotificationPermission() {
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, REQ_NOTIFY);
        }
    }

    /**
     * Токен MediaProjection умирает при выгрузке службы/перезагрузке, и скриншоты
     * начинают просить разрешение. Если служба включена, а захват не разрешён —
     * предлагаем системный диалог при возврате в приложение, но не чаще раза в 30 минут.
     */
    private void maybeAskProjection() {
        try {
            // служба доступности снимает экран сама (API 30+) — тогда проекция не нужна,
            // и Honor не показывает «идёт показ экрана» и не блокирует скриншоты
            if (AccessibilityAgent.get() != null) return;
            if (!ControlService.isRunning() || ScreenCapture.ready()) return;
            if (prefs.getString("ctrl_token", "").isEmpty()) return;
            long last = prefs.getLong("proj_asked_at", 0L);
            if (System.currentTimeMillis() - last < 30L * 60L * 1000L) return;
            prefs.edit().putLong("proj_asked_at", System.currentTimeMillis()).apply();
            AppLog.i("shot", "запрос захвата экрана (разрешалось давно или не было)");
            // ждём пару секунд: служба доступности подключается чуть позже старта,
            // и если она есть — проекция не нужна вовсе
            if (webView != null) {
                webView.postDelayed(() -> {
                    if (AccessibilityAgent.get() != null) {
                        AppLog.i("shot", "проекция не запрашивается: есть служба доступности");
                        return;
                    }
                    requestProjection();
                }, 3000);
            }
        } catch (Throwable ignored) {
        }
    }

    /** Honor/MagicOS: исключение из оптимизации батареи, иначе службу выгружают. */
    private void askIgnoreBattery() {
        try {
            if (ignoresBattery()) {
                toast("Уже без ограничений");
                return;
            }
            Intent i = new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                    Uri.parse("package:" + getPackageName()));
            startActivity(i);
        } catch (Throwable t) {
            try {
                startActivity(new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS));
            } catch (Throwable t2) {
                toast("Раздел не открылся");
            }
        }
    }

    /** SAF: пользователь выбирает папку (например, ka_baza) — доступ без «Все файлы». */
    private void pickSafTree() {
        try {
            Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
            i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION
                    | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION
                    | Intent.FLAG_GRANT_PREFIX_URI_PERMISSION);
            startActivityForResult(i, REQ_SAF);
        } catch (Throwable t) {
            toast("Системный выбор папки недоступен");
        }
    }

    /** Открыть системный экран «Доступ ко всем файлам». */
    private void openAllFilesSettings() {
        try {
            if (Build.VERSION.SDK_INT >= 30) {
                startActivity(new Intent(
                        Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                        Uri.parse("package:" + getPackageName())));
            } else {
                startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                        Uri.parse("package:" + getPackageName())));
            }
        } catch (Throwable t) {
            toast("Раздел не открылся");
        }
    }

    private void requestProjection() {
        try {
            MediaProjectionManager mgr = (MediaProjectionManager) getSystemService(MEDIA_PROJECTION_SERVICE);
            if (mgr == null) {
                toast("Захват экрана недоступен");
                return;
            }
            startControl();
            startActivityForResult(mgr.createScreenCaptureIntent(), REQ_PROJECTION);
        } catch (Throwable t) {
            toast("Захват экрана не открылся");
        }
    }

    private void openExternal(Uri uri) {
        try {
            Intent i = new Intent(Intent.ACTION_VIEW, uri);
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
        } catch (ActivityNotFoundException e) {
            toast("Нет приложения для этой ссылки");
        }
    }

    private void askCredentials(HttpAuthHandler handler, String host, String realm) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(20), dp(8), dp(20), 0);
        final EditText user = new EditText(this);
        user.setHint("Логин");
        final EditText pass = new EditText(this);
        pass.setHint("Пароль");
        box.addView(user);
        box.addView(pass);
        new AlertDialog.Builder(this)
                .setTitle(host + (realm == null ? "" : " · " + realm))
                .setView(box)
                .setPositiveButton("Войти", (d, w) -> handler.proceed(user.getText().toString(), pass.getText().toString()))
                .setNegativeButton("Отмена", (d, w) -> handler.cancel())
                .setOnCancelListener(d -> handler.cancel())
                .show();
    }

    // ------------------------------------------------------------------ error panel

    private void showError() {
        showingError = true;
        if (errorPanel != null) errorPanel.setVisibility(View.VISIBLE);
        if (webView != null) webView.setVisibility(View.GONE);
    }

    private void hideError() {
        showingError = false;
        if (errorPanel != null) errorPanel.setVisibility(View.GONE);
        if (webView != null) webView.setVisibility(View.VISIBLE);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        if (requestCode == REQ_SAF) {
            if (resultCode == RESULT_OK && data != null && data.getData() != null) {
                Uri tree = data.getData();
                try {
                    getContentResolver().takePersistableUriPermission(tree,
                            Intent.FLAG_GRANT_READ_URI_PERMISSION);
                    prefs.edit().putString("saf_tree", tree.toString()).apply();
                    toast("Папка подключена: " + tree.getLastPathSegment());
                } catch (Throwable t) {
                    toast("Не удалось сохранить доступ к папке");
                }
            }
            return;
        }
        if (requestCode == REQ_PROJECTION) {
            if (resultCode == RESULT_OK && data != null) {
                if (AccessibilityAgent.get() != null) {
                    // разрешение дали, но служба доступности снимает экран без проекции
                    AppLog.i("shot", "проекция не включается: снимает служба доступности");
                    return;
                }
                ScreenCapture.init(this, resultCode, data);
                AppLog.i("shot", "granted=" + ScreenCapture.ready());
                toast(ScreenCapture.ready() ? "Захват экрана разрешён" : "Не удалось получить доступ");
            } else {
                AppLog.w("shot", "granted=false (диалог отклонён)");
                toast("Захват экрана отклонён");
            }
            return;
        }
        if (requestCode == REQ_FILE) {
            Uri[] result = null;
            if (resultCode == RESULT_OK && data != null) {
                if (data.getClipData() != null) {
                    int count = data.getClipData().getItemCount();
                    result = new Uri[count];
                    for (int i = 0; i < count; i++) result[i] = data.getClipData().getItemAt(i).getUri();
                } else if (data.getData() != null) {
                    result = new Uri[]{data.getData()};
                }
            }
            if (fileCallback != null) {
                fileCallback.onReceiveValue(result);
                fileCallback = null;
            }
            return;
        }
        super.onActivityResult(requestCode, resultCode, data);
    }

    // ------------------------------------------------------------------ helpers

    private void toast(String text) {
        Toast.makeText(this, text, Toast.LENGTH_SHORT).show();
    }

    private int dp(int value) {
        return Math.round(getResources().getDisplayMetrics().density * value);
    }

    private String readAsset(String name) {
        try (InputStream in = getAssets().open(name)) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            return out.toString("UTF-8");
        } catch (IOException e) {
            return "";
        }
    }

    private void setClipboardText(String text) {
        try {
            ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
            if (cm == null) return;
            cm.setPrimaryClip(ClipData.newPlainText("DSH", text == null ? "" : text));
            toast("Скопировано");
        } catch (Throwable ignored) {
        }
    }

    private String getClipboardText() {
        try {
            ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
            if (cm == null || !cm.hasPrimaryClip()) return "";
            ClipData clip = cm.getPrimaryClip();
            if (clip == null || clip.getItemCount() == 0) return "";
            CharSequence text = clip.getItemAt(0).coerceToText(this);
            return text == null ? "" : text.toString();
        } catch (Throwable t) {
            return "";
        }
    }

    /** Мост доступен только странице x1o.ru: чужие сайты в этом WebView не должны им управлять. */
    private boolean trustedPage() {
        return trustedNow;
    }

    private boolean isTrustedHost(String url) {
        if (url == null) return false;
        try {
            String host = Uri.parse(url).getHost();
            return host != null && HOST.equalsIgnoreCase(host);
        } catch (Throwable t) {
            return false;
        }
    }

    private boolean online() {
        try {
            ConnectivityManager cm = (ConnectivityManager) getSystemService(Context.CONNECTIVITY_SERVICE);
            if (cm == null) return true;
            NetworkInfo ni = cm.getActiveNetworkInfo();
            return ni != null && ni.isConnected();
        } catch (Exception e) {
            return true;
        }
    }

    /** Мост «страница → приложение»: тема оформления и переходы по внешним ссылкам. */
    private class Bridge {
        @JavascriptInterface
        public void setTheme(final String color, final boolean dark) {
            runOnUiThread(() -> {
                if (!trustedPage()) return;
                try {
                    applyChromeColor(Color.parseColor(color), dark);
                } catch (Exception ignored) {
                }
            });
        }

        @JavascriptInterface
        public void openExternal(final String url) {
            runOnUiThread(() -> {
                if (!trustedPage()) return;
                MainActivity.this.openExternal(Uri.parse(url));
            });
        }

        @JavascriptInterface
        public String platform() {
            return trustedNow ? "android-" + Build.VERSION.SDK_INT : "";
        }

        /** Копирование в системный буфер: navigator.clipboard в WebView часто запрещён. */
        @JavascriptInterface
        public void copyText(final String text) {
            if (!trustedNow) return;
            runOnUiThread(() -> setClipboardText(text));
        }

        /** Вставка из системного буфера для navigator.clipboard.readText(). */
        @JavascriptInterface
        public String readClipboard() {
            if (!trustedNow) return "";
            return getClipboardText();
        }

        /** Открыть ссылку во внешнем Chrome (кнопка «Рабочий стол», /_auth/auto). */
        @JavascriptInterface
        public void openInBrowser(final String url) {
            runOnUiThread(() -> {
                if (!trustedPage()) return;
                try {
                    Uri u = Uri.parse(url);
                    String scheme = u.getScheme() == null ? "" : u.getScheme().toLowerCase(Locale.ROOT);
                    if (!"http".equals(scheme) && !"https".equals(scheme)) return;
                    openInChrome(u);
                } catch (Throwable ignored) {
                }
            });
        }

        /** Результат вкладывания из JS (async-промис не возвращается в evaluateJavascript). */
        @JavascriptInterface
        public void shareResult(final String result) {
            if (!trustedNow) return;
            runOnUiThread(() -> {
                String v = result == null ? "" : result;
                AppLog.i("share", "chat attach " + v);
                if (v.contains("ok:")) {
                    toast("Файлы вложены — нажмите «Отправить»");
                    shareItems.clear();
                } else if (v.contains("no-input")) {
                    toast("Не нашёл поле вложения — отправьте в папку обмена");
                }
            });
        }

        @JavascriptInterface
        public String getSharedFiles() {
            if (!trustedNow) return "[]";
            return shareListJson();
        }

        /** Чтение файла кусками: большой файл не превращается в одну base64-строку. */
        @JavascriptInterface
        public String readSharedChunk(int index, int offset, int length) {
            if (!trustedNow) return "";
            try {
                String[] it = shareItems.get(index);
                java.io.RandomAccessFile raf = new java.io.RandomAccessFile(it[2], "r");
                try {
                    long size = raf.length();
                    if (offset >= size) return "";
                    int len = (int) Math.min(Math.min(length, 4 * 1024 * 1024), size - offset);
                    byte[] buf = new byte[len];
                    raf.seek(offset);
                    int read = raf.read(buf, 0, len);
                    if (read <= 0) return "";
                    return android.util.Base64.encodeToString(java.util.Arrays.copyOf(buf, read),
                            android.util.Base64.NO_WRAP);
                } finally {
                    raf.close();
                }
            } catch (Throwable t) {
                return "";
            }
        }

        @JavascriptInterface
        public boolean isNight() {
            return trustedNow && MainActivity.this.isNight();
        }
    }
}
