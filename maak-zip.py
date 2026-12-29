"""Maakt Puzzelkast.zip met de installatie. Alleen de bestanden hieronder gaan mee: nooit je verzameling, koppelcode of sleutel."""
import hashlib, json, pathlib, re, zipfile
HIER = pathlib.Path(__file__).resolve().parent
APP = HIER / "puzzel-app"
MEE = ["server.py", "installeer.py", "catalogus.json", "puzzelkast.apk", "puzzelkast.ico", "web/index.html", "web/scanner.js", "web/kop.woff2", "web/kop-licentie.txt"]
MEE += sorted(p.relative_to(APP).as_posix() for p in (APP / "python").iterdir() if p.is_file())
# Overal hetzelfde versienummer, anders blijft de melding voor een nieuwe versie terugkomen.
lees = lambda pad, patroon: re.search(patroon, (HIER / pad).read_text(encoding="utf-8"))[1]
versies = {lees("puzzel-app/server.py", r'VERSIE = "(.+?)"'), lees("puzzel-app/installeer.py", r'VERSIE = "(.+?)"'),
           lees("puzzel-app/web/index.html", r"VERSIE = '(.+?)'"), lees("android/AndroidManifest.xml", r'versionName="(.+?)"')}
assert len(versies) == 1, versies
with zipfile.ZipFile(HIER / "Puzzelkast.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    z.write(APP / "Installeren.bat", "Installeren.bat")
    z.write(APP / "LEESMIJ.txt", "LEESMIJ.txt")
    for naam in MEE:
        z.write(APP / naam, "programma/" + naam)
print(len(MEE) + 2, "bestanden,", round((HIER / "Puzzelkast.zip").stat().st_size / 1e6, 1), "MB")
# Hiermee zien geïnstalleerde apps dat er een nieuwe versie is: pas op GitHub zetten als de release er staat.
som = lambda pad: hashlib.sha256((HIER / pad).read_bytes()).hexdigest()
(HIER / "versie.json").write_text(json.dumps(dict(versie=versies.pop(), zip=som("Puzzelkast.zip"), apk=som("puzzel-app/puzzelkast.apk")), indent=1) + "\n", encoding="utf-8", newline="\n")
