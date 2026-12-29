package nl.puzzelkast;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;

/** Haalt een nieuwe versie van de app op. Zonder Android-onderdelen, zodat het ook op de pc te testen is. */
final class Pakket {
    private static final int GRENS = 30_000_000;

    private Pakket() {}

    static String adres(String versie) throws IOException {
        if (!versie.matches("\\d{1,4}(\\.\\d{1,4}){1,2}")) throw new IOException("versie");
        return "https://github.com/JanesvO/puzzelkast/releases/download/v" + versie + "/puzzelkast.apk";
    }

    static byte[] haal(String adres, String controle) throws IOException {
        HttpURLConnection c = (HttpURLConnection) new URL(adres).openConnection();
        try {
            c.setConnectTimeout(10000);
            c.setReadTimeout(20000);
            if (c.getResponseCode() != 200) throw new IOException("status " + c.getResponseCode());
            ByteArrayOutputStream uit = new ByteArrayOutputStream();
            byte[] stuk = new byte[16384];
            try (InputStream in = c.getInputStream()) {
                for (int n; (n = in.read(stuk)) > 0; ) {
                    uit.write(stuk, 0, n);
                    if (uit.size() > GRENS) throw new IOException("te groot");
                }
            }
            StringBuilder som = new StringBuilder();
            for (byte b : MessageDigest.getInstance("SHA-256").digest(uit.toByteArray())) som.append(String.format("%02x", b));
            if (!som.toString().equals(controle)) throw new IOException("controle");
            return uit.toByteArray();
        } catch (NoSuchAlgorithmException e) { throw new IOException(e); }
        finally { c.disconnect(); }
    }
}
