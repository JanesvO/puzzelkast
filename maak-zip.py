"""Maakt Puzzelkast.zip met de installatie. Alleen de bestanden hieronder gaan mee: nooit je verzameling, koppelcode of sleutel."""
import pathlib, zipfile
HIER = pathlib.Path(__file__).resolve().parent
APP = HIER / "puzzel-app"
MEE = ["server.py", "installeer.py", "catalogus.json", "puzzelkast.apk", "puzzelkast.ico", "web/index.html", "web/scanner.js", "web/kop.woff2", "web/kop-licentie.txt"]
MEE += sorted(p.relative_to(APP).as_posix() for p in (APP / "python").iterdir() if p.is_file())
with zipfile.ZipFile(HIER / "Puzzelkast.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    z.write(APP / "Installeren.bat", "Installeren.bat")
    z.write(APP / "LEESMIJ.txt", "LEESMIJ.txt")
    for naam in MEE:
        z.write(APP / naam, "programma/" + naam)
print(len(MEE) + 2, "bestanden,", round((HIER / "Puzzelkast.zip").stat().st_size / 1e6, 1), "MB")
