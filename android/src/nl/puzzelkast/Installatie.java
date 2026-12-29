package nl.puzzelkast;

import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInstaller;
import android.os.Build;
import java.io.IOException;
import java.io.OutputStream;

/** Geeft een nieuwe versie aan Android en ontvangt wat daarmee gebeurt. Alleen Android zelf en deze app kunnen dit aanroepen. */
public final class Installatie extends BroadcastReceiver {
    static void start(Context c, byte[] apk) throws IOException {
        PackageInstaller pi = c.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams p = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        p.setAppPackageName(c.getPackageName()); // een andere app wordt geweigerd
        p.setSize(apk.length);
        int nr = pi.createSession(p);
        try (PackageInstaller.Session s = pi.openSession(nr)) {
            try (OutputStream o = s.openWrite("puzzelkast.apk", 0, apk.length)) { o.write(apk); s.fsync(o); }
            // Android vult de uitslag zelf in, daarom moet deze aanpasbaar zijn.
            int soort = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0);
            s.commit(PendingIntent.getBroadcast(c, nr, new Intent(c, Installatie.class), soort).getIntentSender());
        } catch (IOException | RuntimeException e) { pi.abandonSession(nr); throw e; }
    }

    @Override public void onReceive(Context c, Intent i) {
        Hoofd h = Hoofd.actief;
        int uitslag = i.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
        if (uitslag == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            Intent vraag = i.getParcelableExtra(Intent.EXTRA_INTENT);
            if (vraag != null && h != null) { h.startActivity(vraag); return; }
        }
        if (h == null || uitslag == PackageInstaller.STATUS_SUCCESS) return;
        h.versie("fout", uitslag == PackageInstaller.STATUS_FAILURE_ABORTED ? "Bijwerken is afgebroken." : "Android kon de nieuwe versie niet installeren.");
    }
}
