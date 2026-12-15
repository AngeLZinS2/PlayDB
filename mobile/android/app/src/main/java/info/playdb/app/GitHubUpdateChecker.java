package info.playdb.app;

import android.app.Activity;
import android.app.Dialog;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.ClipDrawable;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.LayerDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.text.TextUtils;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import androidx.core.content.FileProvider;
import java.io.BufferedInputStream;
import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONArray;
import org.json.JSONObject;

public final class GitHubUpdateChecker {
    private static final String TAG = "PlayDBUpdater";
    private static final String LATEST_RELEASE_API =
        "https://api.github.com/repos/AngeLZinS2/PlayDB/releases/latest";
    private static final String RELEASES_PAGE =
        "https://github.com/AngeLZinS2/PlayDB/releases";
    private static final ExecutorService EXECUTOR = Executors.newSingleThreadExecutor();
    private static final Handler MAIN = new Handler(Looper.getMainLooper());

    private static final int COL_CARD_BG = Color.parseColor("#111622");
    private static final int COL_CARD_BORDER = Color.parseColor("#28334A");
    private static final int COL_INNER_BG = Color.parseColor("#0B0F19");
    private static final int COL_BADGE_BG = Color.parseColor("#0A0E17");
    private static final int COL_PILL_BG = Color.parseColor("#0F2F26");
    private static final int COL_PILL_FG = Color.parseColor("#40D19E");
    private static final int COL_BLUE = Color.parseColor("#5A8CFF");
    private static final int COL_BLUE_DARK = Color.parseColor("#081022");
    private static final int COL_TEXT = Color.parseColor("#F1F4F9");
    private static final int COL_TEXT_DIM = Color.parseColor("#9BA5B7");
    private static final int COL_BTN_SEC_BG = Color.parseColor("#192133");

    private static volatile boolean checkedThisSession = false;
    private static volatile ReleaseInfo pendingInstallAfterPermission = null;

    private GitHubUpdateChecker() {}

    private static final class ReleaseInfo {
        final String version;
        final String changelog;
        final String htmlUrl;
        final String assetName;
        final String downloadUrl;
        final long sizeBytes;

        ReleaseInfo(
            String version,
            String changelog,
            String htmlUrl,
            String assetName,
            String downloadUrl,
            long sizeBytes
        ) {
            this.version = version;
            this.changelog = changelog;
            this.htmlUrl = htmlUrl;
            this.assetName = assetName;
            this.downloadUrl = downloadUrl;
            this.sizeBytes = sizeBytes;
        }
    }

    public static void checkForUpdates(Activity activity) {
        if (activity == null || checkedThisSession) {
            return;
        }
        checkedThisSession = true;

        final String installedVersion = readInstalledVersion(activity);
        EXECUTOR.execute(() -> {
            try {
                ReleaseInfo latest = fetchLatestRelease();
                if (latest == null) {
                    return;
                }
                if (compareVersions(latest.version, installedVersion) > 0) {
                    MAIN.post(() -> showUpdatePrompt(activity, installedVersion, latest));
                }
            } catch (Exception exc) {
                Log.w(TAG, "Update check skipped: " + exc.getMessage());
            }
        });
    }

    public static void resumePendingInstallIfPermitted(Activity activity) {
        ReleaseInfo pending = pendingInstallAfterPermission;
        if (activity == null || pending == null) {
            return;
        }
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O
            || activity.getPackageManager().canRequestPackageInstalls()) {
            pendingInstallAfterPermission = null;
            startDownloadAndInstall(activity, pending);
        }
    }

    private static String readInstalledVersion(Activity activity) {
        try {
            PackageInfo info = activity.getPackageManager().getPackageInfo(activity.getPackageName(), 0);
            return info.versionName != null ? info.versionName : "0.0.0";
        } catch (Exception exc) {
            return "0.0.0";
        }
    }

    private static ReleaseInfo fetchLatestRelease() throws Exception {
        HttpURLConnection conn = openConnection(LATEST_RELEASE_API, "application/vnd.github+json");
        try {
            if (conn.getResponseCode() != HttpURLConnection.HTTP_OK) {
                return null;
            }
            String jsonText = readStreamText(conn.getInputStream());
            JSONObject root = new JSONObject(jsonText);
            if (root.optBoolean("draft", false)) {
                return null;
            }
            String tag = root.optString("tag_name", "").trim();
            if (tag.isEmpty()) {
                return null;
            }
            JSONArray assets = root.optJSONArray("assets");
            if (assets == null) {
                return null;
            }
            for (int i = 0; i < assets.length(); i++) {
                JSONObject asset = assets.optJSONObject(i);
                if (asset == null) {
                    continue;
                }
                String name = asset.optString("name", "");
                String url = asset.optString("browser_download_url", "");
                if (name.toLowerCase(Locale.ROOT).endsWith(".apk") && !url.isEmpty()) {
                    return new ReleaseInfo(
                        normalizeVersion(tag),
                        root.optString("body", "").trim(),
                        root.optString("html_url", RELEASES_PAGE),
                        sanitizeFileName(name),
                        url,
                        asset.optLong("size", 0L)
                    );
                }
            }
            return null;
        } finally {
            conn.disconnect();
        }
    }

    private static int dp(Activity activity, int value) {
        return Math.round(value * activity.getResources().getDisplayMetrics().density);
    }

    private static GradientDrawable roundedBox(int bgColor, int strokeColor, int strokePx, int radiusPx) {
        GradientDrawable gd = new GradientDrawable();
        gd.setColor(bgColor);
        gd.setCornerRadius(radiusPx);
        if (strokePx > 0) {
            gd.setStroke(strokePx, strokeColor);
        }
        return gd;
    }

    private static Dialog createHudDialog(Activity activity, LinearLayout card, boolean cancelable) {
        Dialog dialog = new Dialog(activity);
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
        dialog.setCancelable(cancelable);
        dialog.setCanceledOnTouchOutside(cancelable);

        LinearLayout wrapper = new LinearLayout(activity);
        wrapper.setOrientation(LinearLayout.VERTICAL);
        wrapper.setPadding(dp(activity, 18), dp(activity, 18), dp(activity, 18), dp(activity, 18));
        wrapper.addView(card, new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT,
            LinearLayout.LayoutParams.WRAP_CONTENT
        ));
        dialog.setContentView(wrapper);

        Window win = dialog.getWindow();
        if (win != null) {
            win.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
            int screenW = activity.getResources().getDisplayMetrics().widthPixels;
            int maxW = Math.min(screenW, dp(activity, 420));
            win.setLayout(maxW, WindowManager.LayoutParams.WRAP_CONTENT);
            win.setDimAmount(0.72f);
        }
        return dialog;
    }

    private static LinearLayout createHudCard(Activity activity) {
        LinearLayout card = new LinearLayout(activity);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(roundedBox(COL_CARD_BG, COL_CARD_BORDER, dp(activity, 1), dp(activity, 22)));
        int p = dp(activity, 20);
        card.setPadding(p, p, p, p);
        return card;
    }

    private static LinearLayout buildHeader(Activity activity, String title, String pillText, int pillBg, int pillFg) {
        LinearLayout row = new LinearLayout(activity);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);

        LinearLayout iconWrap = new LinearLayout(activity);
        iconWrap.setGravity(Gravity.CENTER);
        iconWrap.setBackground(roundedBox(COL_BADGE_BG, COL_CARD_BORDER, dp(activity, 1), dp(activity, 12)));
        int boxSize = dp(activity, 42);
        LinearLayout.LayoutParams boxLp = new LinearLayout.LayoutParams(boxSize, boxSize);
        boxLp.rightMargin = dp(activity, 12);

        ImageView icon = new ImageView(activity);
        icon.setImageResource(R.mipmap.ic_launcher);
        int iconSize = dp(activity, 30);
        iconWrap.addView(icon, new LinearLayout.LayoutParams(iconSize, iconSize));
        row.addView(iconWrap, boxLp);

        LinearLayout titleCol = new LinearLayout(activity);
        titleCol.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams colLp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);

        TextView pill = new TextView(activity);
        pill.setText(pillText);
        pill.setTextColor(pillFg);
        pill.setTextSize(10f);
        pill.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        pill.setLetterSpacing(0.08f);
        pill.setBackground(roundedBox(pillBg, 0, 0, dp(activity, 99)));
        pill.setPadding(dp(activity, 8), dp(activity, 3), dp(activity, 8), dp(activity, 3));
        LinearLayout.LayoutParams pillLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.WRAP_CONTENT,
            LinearLayout.LayoutParams.WRAP_CONTENT
        );
        pillLp.bottomMargin = dp(activity, 4);
        titleCol.addView(pill, pillLp);

        TextView heading = new TextView(activity);
        heading.setText(title);
        heading.setTextColor(COL_TEXT);
        heading.setTextSize(17f);
        heading.setTypeface(Typeface.DEFAULT_BOLD);
        titleCol.addView(heading);

        row.addView(titleCol, colLp);
        return row;
    }

    private static TextView createPrimaryButton(Activity activity, String label) {
        TextView btn = new TextView(activity);
        btn.setText(label);
        btn.setTextColor(COL_BLUE_DARK);
        btn.setTextSize(14f);
        btn.setTypeface(Typeface.DEFAULT_BOLD);
        btn.setGravity(Gravity.CENTER);
        btn.setBackground(roundedBox(COL_BLUE, 0, 0, dp(activity, 12)));
        btn.setPadding(dp(activity, 16), dp(activity, 13), dp(activity, 16), dp(activity, 13));
        return btn;
    }

    private static TextView createSecondaryButton(Activity activity, String label) {
        TextView btn = new TextView(activity);
        btn.setText(label);
        btn.setTextColor(COL_TEXT_DIM);
        btn.setTextSize(13.5f);
        btn.setTypeface(Typeface.DEFAULT_BOLD);
        btn.setGravity(Gravity.CENTER);
        btn.setBackground(roundedBox(COL_BTN_SEC_BG, COL_CARD_BORDER, dp(activity, 1), dp(activity, 12)));
        btn.setPadding(dp(activity, 14), dp(activity, 12), dp(activity, 14), dp(activity, 12));
        return btn;
    }

    private static List<String> parseReleaseBullets(String markdown) {
        List<String> items = new ArrayList<>();
        if (markdown == null || markdown.trim().isEmpty()) {
            return items;
        }
        String[] lines = markdown.split("\\r?\\n");
        for (String raw : lines) {
            String s = raw.trim();
            if (s.isEmpty()) {
                continue;
            }
            if (s.startsWith("#")) {
                continue;
            }
            if (s.toUpperCase(Locale.ROOT).contains("SHA-256")) {
                continue;
            }
            if (s.startsWith("- ") || s.startsWith("* ") || s.startsWith("• ")) {
                s = s.substring(2).trim();
            }
            s = s.replace("**", "").replace("__", "").replace("`", "").trim();
            if (!s.isEmpty()) {
                items.add(s);
            }
            if (items.size() >= 5) {
                break;
            }
        }
        return items;
    }

    private static void showUpdatePrompt(Activity activity, String installed, ReleaseInfo latest) {
        if (activity.isFinishing() || activity.isDestroyed()) {
            return;
        }

        LinearLayout card = createHudCard(activity);
        card.addView(buildHeader(activity, "Atualização do PlayDB", "NOVA VERSÃO", COL_PILL_BG, COL_PILL_FG));

        // Version pill bar
        LinearLayout verStrip = new LinearLayout(activity);
        verStrip.setOrientation(LinearLayout.HORIZONTAL);
        verStrip.setGravity(Gravity.CENTER_VERTICAL);
        verStrip.setBackground(roundedBox(COL_INNER_BG, COL_CARD_BORDER, dp(activity, 1), dp(activity, 12)));
        verStrip.setPadding(dp(activity, 12), dp(activity, 10), dp(activity, 12), dp(activity, 10));
        LinearLayout.LayoutParams stripLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT,
            LinearLayout.LayoutParams.WRAP_CONTENT
        );
        stripLp.topMargin = dp(activity, 14);

        TextView verText = new TextView(activity);
        verText.setText("v" + installed + "  →  v" + latest.version);
        verText.setTextColor(COL_TEXT);
        verText.setTextSize(13f);
        verText.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        verStrip.addView(verText, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));

        if (latest.sizeBytes > 0) {
            TextView sizeText = new TextView(activity);
            sizeText.setText(String.format(Locale.US, "%.1f MB", latest.sizeBytes / (1024.0 * 1024.0)));
            sizeText.setTextColor(COL_BLUE);
            sizeText.setTextSize(12f);
            sizeText.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
            verStrip.addView(sizeText);
        }
        card.addView(verStrip, stripLp);

        List<String> bullets = parseReleaseBullets(latest.changelog);
        if (!bullets.isEmpty()) {
            TextView secLabel = new TextView(activity);
            secLabel.setText("O QUE MUDOU");
            secLabel.setTextColor(COL_TEXT_DIM);
            secLabel.setTextSize(10.5f);
            secLabel.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
            secLabel.setLetterSpacing(0.08f);
            LinearLayout.LayoutParams lblLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            );
            lblLp.topMargin = dp(activity, 14);
            lblLp.bottomMargin = dp(activity, 6);
            card.addView(secLabel, lblLp);

            ScrollView scroll = new ScrollView(activity);
            LinearLayout listBox = new LinearLayout(activity);
            listBox.setOrientation(LinearLayout.VERTICAL);

            for (String item : bullets) {
                LinearLayout line = new LinearLayout(activity);
                line.setOrientation(LinearLayout.HORIZONTAL);
                LinearLayout.LayoutParams lineLp = new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                );
                lineLp.bottomMargin = dp(activity, 7);

                View dot = new View(activity);
                dot.setBackground(roundedBox(COL_BLUE, 0, 0, dp(activity, 99)));
                int dotSize = dp(activity, 6);
                LinearLayout.LayoutParams dotLp = new LinearLayout.LayoutParams(dotSize, dotSize);
                dotLp.topMargin = dp(activity, 6);
                dotLp.rightMargin = dp(activity, 9);
                line.addView(dot, dotLp);

                TextView tv = new TextView(activity);
                tv.setText(item);
                tv.setTextColor(COL_TEXT_DIM);
                tv.setTextSize(13f);
                tv.setLineSpacing(dp(activity, 2), 1.0f);
                line.addView(tv, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));

                listBox.addView(line, lineLp);
            }
            scroll.addView(listBox);

            LinearLayout.LayoutParams scrollLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            );
            // Cap height safely so dialog never overflows small phones
            if (bullets.size() > 3) {
                scrollLp.height = dp(activity, 150);
            }
            card.addView(scroll, scrollLp);
        }

        // Actions
        LinearLayout actions = new LinearLayout(activity);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams actLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT,
            LinearLayout.LayoutParams.WRAP_CONTENT
        );
        actLp.topMargin = dp(activity, 16);

        TextView btnLater = createSecondaryButton(activity, "Agora não");
        LinearLayout.LayoutParams laterLp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 0.9f);
        laterLp.rightMargin = dp(activity, 8);

        TextView btnUpdate = createPrimaryButton(activity, "Atualizar agora");
        LinearLayout.LayoutParams updLp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.3f);

        actions.addView(btnLater, laterLp);
        actions.addView(btnUpdate, updLp);
        card.addView(actions, actLp);

        Dialog dialog = createHudDialog(activity, card, true);
        btnLater.setOnClickListener(v -> dialog.dismiss());
        btnUpdate.setOnClickListener(v -> {
            dialog.dismiss();
            beginUpdateFlow(activity, latest);
        });
        dialog.show();
    }

    private static void beginUpdateFlow(Activity activity, ReleaseInfo latest) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
            && !activity.getPackageManager().canRequestPackageInstalls()) {
            pendingInstallAfterPermission = latest;

            LinearLayout card = createHudCard(activity);
            card.addView(buildHeader(activity, "Permitir instalação", "PERMISSÃO", COL_INNER_BG, COL_BLUE));

            TextView msg = new TextView(activity);
            msg.setText(
                "Para instalar a atualização direto pelo app, ative \"Permitir desta fonte\" nas configurações do Android para o PlayDB."
            );
            msg.setTextColor(COL_TEXT_DIM);
            msg.setTextSize(13.5f);
            msg.setLineSpacing(dp(activity, 3), 1.0f);
            LinearLayout.LayoutParams msgLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            );
            msgLp.topMargin = dp(activity, 14);
            card.addView(msg, msgLp);

            LinearLayout actions = new LinearLayout(activity);
            actions.setOrientation(LinearLayout.HORIZONTAL);
            LinearLayout.LayoutParams actLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT
            );
            actLp.topMargin = dp(activity, 16);

            TextView btnCancel = createSecondaryButton(activity, "Cancelar");
            LinearLayout.LayoutParams cLp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 0.9f);
            cLp.rightMargin = dp(activity, 8);

            TextView btnSettings = createPrimaryButton(activity, "Abrir ajustes");
            LinearLayout.LayoutParams sLp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.3f);

            actions.addView(btnCancel, cLp);
            actions.addView(btnSettings, sLp);
            card.addView(actions, actLp);

            Dialog dialog = createHudDialog(activity, card, true);
            btnCancel.setOnClickListener(v -> {
                pendingInstallAfterPermission = null;
                dialog.dismiss();
            });
            btnSettings.setOnClickListener(v -> {
                dialog.dismiss();
                Intent permIntent = new Intent(
                    Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                    Uri.parse("package:" + activity.getPackageName())
                );
                activity.startActivity(permIntent);
            });
            dialog.show();
            return;
        }
        startDownloadAndInstall(activity, latest);
    }

    private static ProgressBar createStyledProgressBar(Activity activity, boolean indeterminate) {
        ProgressBar pb = new ProgressBar(activity, null, android.R.attr.progressBarStyleHorizontal);
        pb.setIndeterminate(indeterminate);
        pb.setMax(100);

        GradientDrawable track = roundedBox(COL_INNER_BG, COL_CARD_BORDER, dp(activity, 1), dp(activity, 99));
        GradientDrawable fill = roundedBox(COL_BLUE, 0, 0, dp(activity, 99));
        ClipDrawable clip = new ClipDrawable(fill, Gravity.START, ClipDrawable.HORIZONTAL);
        LayerDrawable ld = new LayerDrawable(new android.graphics.drawable.Drawable[] { track, clip });
        ld.setId(0, android.R.id.background);
        ld.setId(1, android.R.id.progress);
        pb.setProgressDrawable(ld);
        return pb;
    }

    private static void startDownloadAndInstall(Activity activity, ReleaseInfo latest) {
        if (activity.isFinishing() || activity.isDestroyed()) {
            return;
        }

        LinearLayout card = createHudCard(activity);
        card.addView(buildHeader(activity, "Baixando atualização", "GITHUB RELEASES", COL_INNER_BG, COL_BLUE));

        LinearLayout statusRow = new LinearLayout(activity);
        statusRow.setOrientation(LinearLayout.HORIZONTAL);
        statusRow.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout.LayoutParams srLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT,
            LinearLayout.LayoutParams.WRAP_CONTENT
        );
        srLp.topMargin = dp(activity, 16);

        TextView statusText = new TextView(activity);
        statusText.setText("Conectando ao GitHub para baixar v" + latest.version + "…");
        statusText.setTextColor(COL_TEXT_DIM);
        statusText.setTextSize(13f);
        statusText.setEllipsize(TextUtils.TruncateAt.END);
        statusText.setSingleLine(true);
        statusRow.addView(statusText, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));

        TextView pctText = new TextView(activity);
        pctText.setText("0%");
        pctText.setTextColor(COL_BLUE);
        pctText.setTextSize(13f);
        pctText.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        statusRow.addView(pctText);
        card.addView(statusRow, srLp);

        ProgressBar progressBar = createStyledProgressBar(activity, latest.sizeBytes <= 0);
        LinearLayout.LayoutParams pbLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT,
            dp(activity, 10)
        );
        pbLp.topMargin = dp(activity, 10);
        card.addView(progressBar, pbLp);

        Dialog progressDialog = createHudDialog(activity, card, false);
        progressDialog.show();

        EXECUTOR.execute(() -> {
            try {
                File apkFile = downloadApk(activity, latest, (downloaded, total) -> MAIN.post(() -> {
                    if (total > 0) {
                        progressBar.setIndeterminate(false);
                        int pct = (int) Math.min(100L, (downloaded * 100L) / total);
                        progressBar.setProgress(pct);
                        pctText.setText(pct + "%");
                        statusText.setText(String.format(
                            Locale.US,
                            "v%s · %.1f / %.1f MB",
                            latest.version,
                            downloaded / (1024.0 * 1024.0),
                            total / (1024.0 * 1024.0)
                        ));
                    } else {
                        pctText.setText("");
                        statusText.setText(String.format(
                            Locale.US,
                            "Baixando v%s · %.1f MB",
                            latest.version,
                            downloaded / (1024.0 * 1024.0)
                        ));
                    }
                }));

                MAIN.post(() -> {
                    if (!activity.isFinishing() && progressDialog.isShowing()) {
                        progressDialog.dismiss();
                    }
                    launchApkInstaller(activity, apkFile);
                });
            } catch (Exception exc) {
                Log.e(TAG, "Update download failed", exc);
                MAIN.post(() -> {
                    if (!activity.isFinishing() && progressDialog.isShowing()) {
                        progressDialog.dismiss();
                    }
                    showDownloadError(activity, latest, exc.getMessage());
                });
            }
        });
    }

    private interface ProgressListener {
        void onProgress(long downloadedBytes, long totalBytes);
    }

    private static File downloadApk(Activity activity, ReleaseInfo latest, ProgressListener listener)
        throws IOException {
        File dir = new File(activity.getCacheDir(), "updates");
        if (!dir.exists() && !dir.mkdirs()) {
            throw new IOException("Não foi possível criar pasta de atualização");
        }
        File[] antigos = dir.listFiles();
        if (antigos != null) {
            for (File f : antigos) {
                if (f.isFile()) {
                    f.delete();
                }
            }
        }

        File dest = new File(dir, latest.assetName);
        HttpURLConnection conn = openConnection(latest.downloadUrl, "application/octet-stream");
        try {
            int code = conn.getResponseCode();
            if (code != HttpURLConnection.HTTP_OK) {
                throw new IOException("HTTP " + code);
            }
            long total = conn.getContentLengthLong();
            if (total <= 0) {
                total = latest.sizeBytes;
            }
            long downloaded = 0L;
            byte[] buf = new byte[16384];
            try (InputStream in = new BufferedInputStream(conn.getInputStream());
                 FileOutputStream out = new FileOutputStream(dest)) {
                int read;
                long lastUiUpdate = 0L;
                while ((read = in.read(buf)) != -1) {
                    out.write(buf, 0, read);
                    downloaded += read;
                    long now = System.currentTimeMillis();
                    if (now - lastUiUpdate > 120L || (total > 0 && downloaded >= total)) {
                        lastUiUpdate = now;
                        listener.onProgress(downloaded, total);
                    }
                }
                out.flush();
            }
            return dest;
        } finally {
            conn.disconnect();
        }
    }

    private static void launchApkInstaller(Activity activity, File apkFile) {
        if (activity.isFinishing() || activity.isDestroyed()) {
            return;
        }
        Uri contentUri = FileProvider.getUriForFile(
            activity, activity.getPackageName() + ".fileprovider", apkFile
        );
        Intent install = new Intent(Intent.ACTION_VIEW);
        install.setDataAndType(contentUri, "application/vnd.android.package-archive");
        install.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
        activity.startActivity(install);
    }

    private static void showDownloadError(Activity activity, ReleaseInfo latest, String err) {
        if (activity.isFinishing() || activity.isDestroyed()) {
            return;
        }

        LinearLayout card = createHudCard(activity);
        card.addView(buildHeader(
            activity,
            "Falha ao baixar",
            "ERRO",
            Color.parseColor("#331820"),
            Color.parseColor("#FF7A8A")
        ));

        TextView msg = new TextView(activity);
        msg.setText("Não foi possível baixar o APK automaticamente (" + err + ").");
        msg.setTextColor(COL_TEXT_DIM);
        msg.setTextSize(13.5f);
        msg.setLineSpacing(dp(activity, 3), 1.0f);
        LinearLayout.LayoutParams msgLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT,
            LinearLayout.LayoutParams.WRAP_CONTENT
        );
        msgLp.topMargin = dp(activity, 14);
        card.addView(msg, msgLp);

        LinearLayout actions = new LinearLayout(activity);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams actLp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT,
            LinearLayout.LayoutParams.WRAP_CONTENT
        );
        actLp.topMargin = dp(activity, 16);

        TextView btnClose = createSecondaryButton(activity, "Fechar");
        LinearLayout.LayoutParams clLp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 0.9f);
        clLp.rightMargin = dp(activity, 8);

        TextView btnBrowser = createPrimaryButton(activity, "Abrir no navegador");
        LinearLayout.LayoutParams brLp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1.3f);

        actions.addView(btnClose, clLp);
        actions.addView(btnBrowser, brLp);
        card.addView(actions, actLp);

        Dialog dialog = createHudDialog(activity, card, true);
        btnClose.setOnClickListener(v -> dialog.dismiss());
        btnBrowser.setOnClickListener(v -> {
            dialog.dismiss();
            Intent browser = new Intent(Intent.ACTION_VIEW, Uri.parse(latest.htmlUrl));
            activity.startActivity(browser);
        });
        dialog.show();
    }

    private static HttpURLConnection openConnection(String urlStr, String acceptHeader) throws IOException {
        String current = urlStr;
        for (int hop = 0; hop < 6; hop++) {
            HttpURLConnection conn = (HttpURLConnection) new URL(current).openConnection();
            conn.setInstanceFollowRedirects(false);
            conn.setConnectTimeout(12000);
            conn.setReadTimeout(30000);
            conn.setRequestProperty("User-Agent", "PlayDB-Android");
            if (acceptHeader != null) {
                conn.setRequestProperty("Accept", acceptHeader);
            }
            int code = conn.getResponseCode();
            if (code == HttpURLConnection.HTTP_MOVED_TEMP
                || code == HttpURLConnection.HTTP_MOVED_PERM
                || code == HttpURLConnection.HTTP_SEE_OTHER
                || code == 307
                || code == 308) {
                String location = conn.getHeaderField("Location");
                conn.disconnect();
                if (location == null || location.isEmpty()) {
                    throw new IOException("Redirecionamento sem destino");
                }
                current = new URL(new URL(current), location).toString();
                continue;
            }
            return conn;
        }
        throw new IOException("Muitos redirecionamentos");
    }

    private static String readStreamText(InputStream in) throws IOException {
        StringBuilder sb = new StringBuilder();
        try (BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {
            String line;
            while ((line = reader.readLine()) != null) {
                sb.append(line).append('\n');
            }
        }
        return sb.toString();
    }

    private static String normalizeVersion(String raw) {
        String clean = raw == null ? "" : raw.trim();
        if (clean.startsWith("v") || clean.startsWith("V")) {
            clean = clean.substring(1);
        }
        int dash = clean.indexOf('-');
        if (dash >= 0) {
            clean = clean.substring(0, dash);
        }
        return clean;
    }

    private static String sanitizeFileName(String name) {
        String clean = name.replaceAll("[^a-zA-Z0-9._-]", "_");
        return clean.isEmpty() ? "PlayDB-update.apk" : clean;
    }

    static int compareVersions(String remote, String local) {
        String[] a = normalizeVersion(remote).split("\\.");
        String[] b = normalizeVersion(local).split("\\.");
        int len = Math.max(a.length, b.length);
        for (int i = 0; i < len; i++) {
            int va = i < a.length ? parseIntSafe(a[i]) : 0;
            int vb = i < b.length ? parseIntSafe(b[i]) : 0;
            if (va != vb) {
                return Integer.compare(va, vb);
            }
        }
        return 0;
    }

    private static int parseIntSafe(String part) {
        String digits = part.replaceAll("[^0-9]", "");
        if (digits.isEmpty()) {
            return 0;
        }
        try {
            return Integer.parseInt(digits);
        } catch (NumberFormatException exc) {
            return 0;
        }
    }
}
