package nl.puzzelkast;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Praat met Puzzelkast op de pc. Zonder Android-onderdelen, zodat het ook op de pc te testen is. */
final class Sync {
    static final class Antwoord {
        final int status; final String tekst;
        Antwoord(int status, String tekst) { this.status = status; this.tekst = tekst; }
    }

    private Sync() {}

    /** Alleen thuisnetwerk, de eigen machine of een privénetwerk als Tailscale (100.64.0.0/10). */
    static boolean eigenNetwerk(InetAddress a) {
        byte[] b = a.getAddress();
        return a.isSiteLocalAddress() || a.isLoopbackAddress() || a.isLinkLocalAddress()
            || (b.length == 4 && (b[0] & 255) == 100 && (b[1] & 192) == 64)
            || (b.length == 16 && (b[0] & 254) == 252);
    }

    static Antwoord verstuur(String soort, String adres, String bewijs, String inhoud) {
        HttpURLConnection c = null;
        try {
            URL basis = new URL(adres);
            if (!"http".equals(basis.getProtocol())) return new Antwoord(0, "Dit adres klopt niet.");
            InetAddress ip = InetAddress.getByName(basis.getHost());
            if (!eigenNetwerk(ip)) return new Antwoord(0, "Dit adres hoort niet bij je eigen netwerk.");
            boolean koppelen = "koppelen".equals(soort);
            String host = ip.getHostAddress();
            if (host.indexOf(':') >= 0) host = "[" + host + "]";
            c = (HttpURLConnection) new URL("http", host, basis.getPort(), koppelen ? "/koppelen" : "/api/bijwerken").openConnection();
            c.setInstanceFollowRedirects(false);
            c.setConnectTimeout(4000);
            c.setReadTimeout(20000);
            c.setDoOutput(true);
            c.setRequestMethod("POST");
            if (koppelen) {
                inhoud = "code=" + inhoud.replaceAll("\\D", "");
                c.setRequestProperty("Content-Type", "application/x-www-form-urlencoded");
            } else {
                c.setRequestProperty("Content-Type", "application/json");
                c.setRequestProperty("X-Puzzelkast", "1");
                c.setRequestProperty("Cookie", "puzzelcode=" + bewijs.replaceAll("[^0-9a-f]", ""));
            }
            byte[] uit = inhoud.getBytes(StandardCharsets.UTF_8);
            c.setFixedLengthStreamingMode(uit.length);
            try (OutputStream o = c.getOutputStream()) { o.write(uit); }
            int status = c.getResponseCode();
            if (koppelen) {
                String cookie = c.getHeaderField("Set-Cookie");
                Matcher m = Pattern.compile("puzzelcode=([0-9a-f]+)").matcher(cookie == null ? "" : cookie);
                return new Antwoord(status, m.find() ? m.group(1) : "");
            }
            if (status != 200) return new Antwoord(status, "");
            try (InputStream in = c.getInputStream()) { return new Antwoord(200, lees(in)); }
        } catch (IOException | RuntimeException e) {
            return new Antwoord(0, "");
        } finally {
            if (c != null) c.disconnect();
        }
    }

    static String lees(InputStream in) throws IOException {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        byte[] buf = new byte[16384];
        for (int n; (n = in.read(buf)) > 0; ) b.write(buf, 0, n);
        return new String(b.toByteArray(), StandardCharsets.UTF_8);
    }
}
