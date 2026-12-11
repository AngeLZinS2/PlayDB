package info.playdb.app;

import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.util.Log;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import androidx.appcompat.app.AlertDialog;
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

    private static void showUpdatePrompt(Activity activity, String installed, ReleaseInfo latest) {
        if (activity.isFinishing() || activity.isDestroyed()) {
            return;
        }

        StringBuilder msg = new StringBuilder();
        msg.append("Nova versão v").append(latest.version)
            .append(" disponível no GitHub (instalada: v").append(installed).append(").");
        if (latest.sizeBytes > 0) {
            msg.append(String.format(Locale.US, "\nTamanho: %.1f MB", latest.sizeBytes / (1024.0 * 1024.0)));
        }
        if (!latest.changelog.isEmpty()) {
            String resumo = latest.changelog.length() > 360
                ? latest.changelog.substring(0, 360) + "…"
                : latest.changelog;
            msg.append("\n\nNovidades:\n").append(resumo);
        }

        new AlertDialog.Builder(activity, androidx.appcompat.R.style.Theme_AppCompat_Dialog_Alert)
            .setTitle("Atualização do PlayDB")
            .setMessage(msg.toString())
            .setPositiveButton("Atualizar agora", (dialog, which) -> beginUpdateFlow(activity, latest))
            .setNegativeButton("Depois", null)
            .show();
    }

    private static void beginUpdateFlow(Activity activity, ReleaseInfo latest) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
            && !activity.getPackageManager().canRequestPackageInstalls()) {
            pendingInstallAfterPermission = latest;
            new AlertDialog.Builder(activity, androidx.appcompat.R.style.Theme_AppCompat_Dialog_Alert)
                .setTitle("Permissão para instalar")
                .setMessage(
                    "Para atualizar direto pelo app, ative \"Permitir desta fonte\" nas configurações do Android para o PlayDB."
                )
                .setPositiveButton("Abrir configurações", (dialog, which) -> {
                    Intent permIntent = new Intent(
                        Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.parse("package:" + activity.getPackageName())
                    );
                    activity.startActivity(permIntent);
                })
                .setNegativeButton("Cancelar", (dialog, which) -> pendingInstallAfterPermission = null)
                .show();
            return;
        }
        startDownloadAndInstall(activity, latest);
    }

    private static void startDownloadAndInstall(Activity activity, ReleaseInfo latest) {
        if (activity.isFinishing() || activity.isDestroyed()) {
            return;
        }

        int pad = Math.round(20 * activity.getResources().getDisplayMetrics().density);
        LinearLayout container = new LinearLayout(activity);
        container.setOrientation(LinearLayout.VERTICAL);
        container.setPadding(pad, pad, pad, pad / 2);

        TextView statusText = new TextView(activity);
        statusText.setTextColor(Color.parseColor("#ECEEF2"));
        statusText.setText("Baixando v" + latest.version + " do GitHub…");
        container.addView(statusText);

        ProgressBar progressBar = new ProgressBar(activity, null, android.R.attr.progressBarStyleHorizontal);
        progressBar.setIndeterminate(latest.sizeBytes <= 0);
        progressBar.setMax(100);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT,
            LinearLayout.LayoutParams.WRAP_CONTENT
        );
        lp.topMargin = Math.round(12 * activity.getResources().getDisplayMetrics().density);
        container.addView(progressBar, lp);

        AlertDialog progressDialog = new AlertDialog.Builder(
            activity, androidx.appcompat.R.style.Theme_AppCompat_Dialog_Alert
        )
            .setTitle("Atualizando PlayDB")
            .setView(container)
            .setCancelable(false)
            .create();
        progressDialog.show();

        EXECUTOR.execute(() -> {
            try {
                File apkFile = downloadApk(activity, latest, (downloaded, total) -> MAIN.post(() -> {
                    if (total > 0) {
                        progressBar.setIndeterminate(false);
                        int pct = (int) Math.min(100L, (downloaded * 100L) / total);
                        progressBar.setProgress(pct);
                        statusText.setText(String.format(
                            Locale.US,
                            "Baixando v%s… %d%% (%.1f / %.1f MB)",
                            latest.version,
                            pct,
                            downloaded / (1024.0 * 1024.0),
                            total / (1024.0 * 1024.0)
                        ));
                    } else {
                        statusText.setText(String.format(
                            Locale.US,
                            "Baixando v%s… %.1f MB",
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
                    // Remove APKs de atualizacoes anteriores do cache.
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
        new AlertDialog.Builder(activity, androidx.appcompat.R.style.Theme_AppCompat_Dialog_Alert)
            .setTitle("Falha ao baixar atualização")
            .setMessage("Não foi possível baixar o APK automaticamente (" + err + ").")
            .setPositiveButton("Abrir no navegador", (dialog, which) -> {
                Intent browser = new Intent(Intent.ACTION_VIEW, Uri.parse(latest.htmlUrl));
                activity.startActivity(browser);
            })
            .setNegativeButton("Fechar", null)
            .show();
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
