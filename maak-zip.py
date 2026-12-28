"""Maakt Puzzelkast.zip om door te sturen. Alleen de bestanden hieronder gaan mee: nooit je verzameling, koppelcode of sleutel."""
import pathlib, zipfile
HIER = pathlib.Path(__file__).resolve().parent
APP = HIER / "puzzel-app"
MEE = ["Start Puzzelkast.bat", "Start met telefoon.bat", "LEESMIJ.txt", "server.py", "catalogus.json", "puzzelkast.apk", "web/index.html", "web/scanner.js"]
MEE += sorted(p.relative_to(APP).as_posix() for p in (APP / "python").iterdir() if p.is_file())
with zipfile.ZipFile(HIER / "Puzzelkast.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for naam in MEE:
        z.write(APP / naam, "Puzzelkast/" + naam)
print(len(MEE), "bestanden,", round((HIER / "Puzzelkast.zip").stat().st_size / 1e6, 1), "MB")
