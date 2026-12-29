package nl.puzzelkast;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Bundle;
import android.util.AtomicFile;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;
import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONObject;

public final class Hoofd extends Activity {
    private static final String HOST = "appassets.androidplatform.net";
    private static final int CAMERA = 1, EXPORT = 2;
    private final ExecutorService netwerk = Executors.newSingleThreadExecutor();
    private WebView web;
    private PermissionRequest camera;
    private String csv;
    static Hoofd actief;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        actief = this;
        requestWindowFeature(android.view.Window.FEATURE_NO_TITLE);
        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setMediaPlaybackRequiresUserGesture(false);
        web.addJavascriptInterface(new Brug(), "PuzzelApp");
        web.setWebViewClient(new WebViewClient() {
            @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                return HOST.equals(u.getHost()) ? bestand(u.getPath()) : null;
            }
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                if (HOST.equals(u.getHost())) return false;
                if ("https".equals(u.getScheme())) {
                    try { startActivity(new Intent(Intent.ACTION_VIEW, u)); } catch (RuntimeException e) { meld("Geen browser gevonden."); }
                }
                return true;
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public void onPermissionRequest(PermissionRequest r) {
                boolean video = false;
                for (String x : r.getResources()) video |= PermissionRequest.RESOURCE_VIDEO_CAPTURE.equals(x);
                if (!video || !HOST.equals(r.getOrigin().getHost())) { r.deny(); return; }
                if (checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) geefCamera(r);
                else { camera = r; requestPermissions(new String[] {Manifest.permission.CAMERA}, CAMERA); }
            }
        });
        setContentView(web);
        web.loadUrl("https://" + HOST + "/");
    }

    private static void geefCamera(PermissionRequest r) { r.grant(new String[] {PermissionRequest.RESOURCE_VIDEO_CAPTURE}); }

    @Override public void onRequestPermissionsResult(int code, String[] p, int[] uitslag) {
        if (code != CAMERA || camera == null) return;
        if (uitslag.length > 0 && uitslag[0] == PackageManager.PERMISSION_GRANTED) geefCamera(camera);
        else { camera.deny(); meld("Zonder toestemming voor de camera kun je niet scannen."); }
        camera = null;
    }

    private WebResourceResponse bestand(String pad) {
        String naam = "/".equals(pad) ? "index.html" : pad.substring(1);
        String soort = naam.endsWith(".html") ? "text/html" : naam.endsWith(".js") ? "text/javascript" : naam.endsWith(".woff2") ? "font/woff2" : "application/json";
        try { return new WebResourceResponse(soort, "utf-8", getAssets().open(naam)); }
        catch (IOException e) { return new WebResourceResponse("text/plain", "utf-8", 404, "Niet gevonden", null, new ByteArrayInputStream(new byte[0])); }
    }

    @Override public void onBackPressed() {
        web.evaluateJavascript("window.PuzzelTerug && PuzzelTerug()", dicht -> { if (!"true".equals(dicht)) moveTaskToBack(true); });
    }

    @Override protected void onPause() {
        // Camera uit zodra je de app verlaat.
        web.evaluateJavascript("typeof stopCamera === 'function' && stopCamera()", null);
        super.onPause();
    }

    @Override protected void onDestroy() { if (actief == this) actief = null; netwerk.shutdown(); web.destroy(); super.onDestroy(); }

    @Override protected void onActivityResult(int code, int uitslag, Intent d) {
        if (code != EXPORT || uitslag != RESULT_OK || d == null || d.getData() == null || csv == null) return;
        try (OutputStream o = getContentResolver().openOutputStream(d.getData())) {
            o.write(csv.getBytes(StandardCharsets.UTF_8));
            meld("Bestand opgeslagen.");
        } catch (IOException | RuntimeException e) { meld("Opslaan is mislukt."); }
        csv = null;
    }

    void versie(String soort, String tekst) {
        runOnUiThread(() -> { if (!isDestroyed()) web.evaluateJavascript("PuzzelVersie(" + JSONObject.quote(soort) + "," + JSONObject.quote(tekst) + ")", null); });
    }

    private void meld(String t) { Toast.makeText(this, t, Toast.LENGTH_LONG).show(); }

    /** Alleen bereikbaar voor de eigen pagina: andere sites openen in de gewone browser. */
    private final class Brug {
        private final AtomicFile bestand = new AtomicFile(new File(getFilesDir(), "verzameling.json"));

        @JavascriptInterface public synchronized String laad() {
            if (!bestand.getBaseFile().exists()) return "";
            try (FileInputStream in = bestand.openRead()) { return Sync.lees(in); } catch (IOException e) { throw new IllegalStateException(e); }
        }

        @JavascriptInterface public synchronized boolean bewaar(String json) {
            FileOutputStream o = null;
            try {
                o = bestand.startWrite();
                o.write(json.getBytes(StandardCharsets.UTF_8));
                bestand.finishWrite(o);
                return true;
            } catch (IOException e) { if (o != null) bestand.failWrite(o); return false; }
        }

        @JavascriptInterface public void verstuur(String nr, String soort, String adres, String bewijs, String inhoud) {
            netwerk.execute(() -> {
                Sync.Antwoord a = Sync.verstuur(soort, adres, bewijs, inhoud);
                String js = "PuzzelAntwoord(" + JSONObject.quote(nr) + "," + a.status + "," + JSONObject.quote(a.tekst) + ")";
                runOnUiThread(() -> { if (!isDestroyed()) web.evaluateJavascript(js, null); });
            });
        }

        /** Haalt de nieuwe versie op en geeft die aan Android, dat zelf om bevestiging vraagt en de handtekening controleert. */
        @JavascriptInterface public void installeer(String versie, String controle) {
            if (!getPackageManager().canRequestPackageInstalls()) {
                versie("wacht", "Sta eerst toe dat Puzzelkast apps mag installeren. Ga daarna terug en tik nog een keer op Bijwerken.");
                try { startActivity(new Intent(android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + getPackageName()))); }
                catch (RuntimeException e) { versie("fout", "Installeren is op deze telefoon niet toegestaan."); }
                return;
            }
            netwerk.execute(() -> {
                try {
                    byte[] apk = Pakket.haal(Pakket.adres(versie), controle);
                    versie("bezig", "Bevestig het installeren in het venster van Android. Open Puzzelkast daarna opnieuw.");
                    Installatie.start(Hoofd.this, apk);
                } catch (IOException | RuntimeException e) { versie("fout", "Bijwerken lukt nu niet. Controleer je internet en probeer het later opnieuw."); }
            });
        }

        @JavascriptInterface public void exporteer(String inhoud) {
            runOnUiThread(() -> {
                csv = inhoud;
                Intent i = new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("text/csv").putExtra(Intent.EXTRA_TITLE, "mijn-puzzels.csv");
                try { startActivityForResult(i, EXPORT); } catch (RuntimeException e) { meld("Exporteren lukt niet op deze telefoon."); }
            });
        }
    }
}
