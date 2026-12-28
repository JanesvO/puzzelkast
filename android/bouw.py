"""Bouwt puzzelkast.apk zonder Gradle.  python bouw.py <map met build-tools> <map met platform> <map met jdk>"""
import pathlib, re, secrets, shutil, subprocess, sys, zipfile
HIER = pathlib.Path(__file__).resolve().parent
APP = HIER.parent / "puzzel-app"
BT, PF, JDK = map(pathlib.Path, sys.argv[1:4])
UIT = HIER / "uit"
shutil.rmtree(UIT, ignore_errors=True)
for m in ("assets", "klassen", "dex"):
    (UIT / m).mkdir(parents=True)


def doe(*a):
    r = subprocess.run([str(x) for x in a], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"{pathlib.Path(str(a[0])).name} mislukt:\n{r.stdout}\n{r.stderr}")
    return r.stdout


html = (APP / "web/index.html").read_text(encoding="utf-8")
assert html.count("<!--APP-->") == 1
(UIT / "assets/index.html").write_text(html.replace("<!--APP-->", '<script src="/lokaal.js"></script>'), encoding="utf-8", newline="\n")
for naam in ("scanner.js", "kop.woff2", "kop-licentie.txt"):
    shutil.copy(APP / "web" / naam, UIT / "assets")
shutil.copy(HIER / "web/lokaal.js", UIT / "assets")
shutil.copy(APP / "catalogus.json", UIT / "assets")
jar = PF / "android.jar"
doe(BT / "aapt2.exe", "compile", "--dir", HIER / "res", "-o", UIT / "res.zip")
doe(BT / "aapt2.exe", "link", "-I", jar, "--manifest", HIER / "AndroidManifest.xml", "-A", UIT / "assets", "-o", UIT / "kaal.apk", UIT / "res.zip")
doe(JDK / "bin/javac.exe", "-encoding", "UTF-8", "--release", "11", "-Xlint:-options", "-cp", jar, "-d", UIT / "klassen", *HIER.glob("src/nl/puzzelkast/*.java"))
doe(JDK / "bin/java.exe", "-cp", BT / "lib/d8.jar", "com.android.tools.r8.D8", "--release", "--min-api", "29", "--lib", jar, "--output", UIT / "dex", *UIT.glob("klassen/nl/puzzelkast/*.class"))
with zipfile.ZipFile(UIT / "kaal.apk", "a", zipfile.ZIP_DEFLATED) as z:
    z.write(UIT / "dex/classes.dex", "classes.dex")
doe(BT / "zipalign.exe", "-f", "4", UIT / "kaal.apk", UIT / "recht.apk")
# Dezelfde sleutel is nodig om later een nieuwe versie over de oude heen te installeren.
sleutel, ww = HIER / "sleutel/puzzelkast.p12", HIER / "sleutel/wachtwoord.txt"
if not sleutel.exists():
    sleutel.parent.mkdir(exist_ok=True)
    ww.write_text(secrets.token_urlsafe(24))
    doe(JDK / "bin/keytool.exe", "-genkeypair", "-keystore", sleutel, "-storetype", "PKCS12", "-storepass:file", ww, "-alias", "puzzelkast", "-keyalg", "RSA", "-keysize", "3072", "-validity", "12000", "-dname", "CN=Puzzelkast")
doe(JDK / "bin/java.exe", "-jar", BT / "lib/apksigner.jar", "sign", "--ks", sleutel, "--ks-pass", f"file:{ww}", "--out", APP / "puzzelkast.apk", UIT / "recht.apk")
print(doe(JDK / "bin/java.exe", "-jar", BT / "lib/apksigner.jar", "verify", "--verbose", APP / "puzzelkast.apk"))
print(doe(BT / "aapt2.exe", "dump", "badging", APP / "puzzelkast.apk"))
print("grootte", (APP / "puzzelkast.apk").stat().st_size)
shutil.rmtree(UIT)
