"""Puzzelkast: lokale inventaris van Jan van Haasteren-puzzels.

python server.py            alleen op deze pc
python server.py --telefoon ook bereikbaar op het eigen wifi-netwerk, met code
pythonw server.py --programma   zo start de snelkoppeling na installatie: zonder venster
"""
import csv
import datetime
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.request
import uuid
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

MAP = Path(__file__).resolve().parent
VERSIE = "1.5"


def optie(naam, standaard):
    return sys.argv[sys.argv.index(naam) + 1] if naam in sys.argv else standaard


PROGRAMMA = "--programma" in sys.argv
DATA = Path(os.environ.get("LOCALAPPDATA", MAP)) / "Puzzelkast" if PROGRAMMA else MAP
DB = Path(optie("--db", DATA / "mijn-puzzels.db"))
TELEFOON_AAN = DB.with_name("telefoon-aan.txt")  # keuze onthouden, alleen na installatie
POORT = int(optie("--poort", 8791))
TELEFOON = "--telefoon" in sys.argv or PROGRAMMA and TELEFOON_AAN.exists()
CODE = None
APK = MAP / "puzzelkast.apk"
MISLUKT = []  # tijdstippen van foute codes
CATALOGUS = json.loads((MAP / "catalogus.json").read_text(encoding="utf-8"))
CATALOGUS_IDS = {p["id"] for p in CATALOGUS["puzzels"]}
SLOT = threading.Lock()
BIJWERKEN = threading.Lock()
NIEUWE_VERSIE = DB.with_name("bijwerken")  # tijdelijke map voor een nieuwe versie van het programma
GITHUB = "https://github.com/JanesvO/puzzelkast/releases/download/v{}/Puzzelkast.zip"
VERSIELIJST = "https://raw.githubusercontent.com/JanesvO/puzzelkast/main/versie.json"


class Fout(Exception):
    pass


def nummer(versie):
    if not re.fullmatch(r"\d{1,4}(\.\d{1,4}){1,2}", str(versie)):
        raise Fout("De gegevens van de nieuwe versie kloppen niet.")
    return tuple(int(x) for x in versie.split("."))


def haal(adres, grens):
    with urllib.request.urlopen(urllib.request.Request(adres, headers={"User-Agent": "puzzelkast"}), timeout=20) as r:
        inhoud = r.read(grens + 1)
    if len(inhoud) > grens:
        raise Fout("De download is groter dan verwacht.")
    return inhoud


def werk_bij():
    """Haalt de nieuwste versie op, controleert die en laat de meegeleverde installer hem over deze versie heen zetten."""
    try:
        v = json.loads(haal(optie("--versielijst", VERSIELIJST), 10000))
        versie, controle = v["versie"], v["zip"]
        if nummer(versie) <= nummer(VERSIE):
            raise Fout("Je hebt de nieuwste versie al.")
        inhoud = haal(optie("--zipbron", GITHUB).format(versie), 80_000_000)
        if hashlib.sha256(inhoud).hexdigest() != controle:
            raise Fout("De download is niet goed aangekomen. Probeer het later opnieuw.")
        shutil.rmtree(NIEUWE_VERSIE, ignore_errors=True)
        with zipfile.ZipFile(io.BytesIO(inhoud)) as z:
            z.extractall(NIEUWE_VERSIE / "nieuw")
        programma = NIEUWE_VERSIE / "nieuw" / "programma"
        start = [a for a in sys.argv[1:] if a not in ("--herstart", "--geen-browser")]
        subprocess.Popen([str(programma / "python" / "pythonw.exe"), str(programma / "installeer.py"), "--bijwerken", "--stil", "--doel", str(MAP),
                          "--poort", str(POORT), "--naam", optie("--naam", "Puzzelkast"), "--start", json.dumps(start)], cwd=programma)
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as e:
        raise Fout("Bijwerken lukt nu niet. Controleer je internet en probeer het later opnieuw.") from e


def ruim_op():
    if BIJWERKEN.acquire(blocking=False):
        try:
            shutil.rmtree(NIEUWE_VERSIE, ignore_errors=True)
        finally:
            BIJWERKEN.release()


def telefooncode():
    """Blijft gelijk, zodat je telefoon na een herstart gekoppeld blijft."""
    bestand = DB.with_name("telefoon-code.txt")
    if bestand.exists() and re.fullmatch(r"\d{6}", bestand.read_text().strip()):
        return bestand.read_text().strip()
    code = f"{secrets.randbelow(10**6):06d}"
    bestand.write_text(code)
    return code


CODEPAGINA = """<!DOCTYPE html><html lang="nl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Puzzelkast</title><style>body{font:18px system-ui,sans-serif;max-width:360px;margin:15vh auto;padding:0 20px;color:#16242e;background:#f3f6f8}
input,button{font:inherit;width:100%;box-sizing:border-box;padding:12px;border-radius:8px;border:1px solid #9db0bc;margin-top:10px}button{background:#0b5c86;color:#fff}</style>
<h1>Puzzelkast</h1><p>MELDING</p><form method="post" action="/koppelen"><label>Code van 6 cijfers<input name="code" inputmode="numeric" autocomplete="off" maxlength="6" autofocus></label><button>Koppelen</button></form></html>"""


def geldige_ean(code):
    if not re.fullmatch(r"\d{13}", code):
        return False
    return sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(code)) % 10 == 0


def verbinding():
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    return db


def start_db():
    if DB.exists():
        backup = DB.parent / "backup"
        backup.mkdir(exist_ok=True)
        doel = backup / f"mijn-puzzels-{datetime.date.today()}.db"
        bron = sqlite3.connect(DB)
        oud = bron.execute("SELECT 1 FROM sqlite_master WHERE name='bezit'").fetchone()
        if oud:  # eenmalige overstap: altijd een aparte kopie bewaren
            doel = backup / f"mijn-puzzels-voor-bijwerken-{datetime.datetime.now():%Y-%m-%d-%H%M%S}.db"
        if not doel.exists():
            kopie = sqlite3.connect(doel)
            bron.backup(kopie)
            kopie.close()
        bron.close()
    db = verbinding()
    # Het bezit is de optelsom van alle wijzigingen. Elke wijziging heeft een uniek nummer,
    # zodat pc en telefoon ze kunnen uitwisselen zonder iets dubbel te tellen of kwijt te raken.
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS wijzigingen (nr TEXT PRIMARY KEY, id TEXT NOT NULL, verschil INTEGER NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS codes (ean TEXT PRIMARY KEY, id TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS eigen (id TEXT PRIMARY KEY, titel TEXT NOT NULL, stuks TEXT, nr TEXT, jaar TEXT, delen TEXT NOT NULL)")
        # Nieuwe puzzels uit de maandelijkse lijst: status 1 = toegevoegd, 0 = overgeslagen.
        db.execute("CREATE TABLE IF NOT EXISTS extra (id TEXT PRIMARY KEY, puzzel TEXT NOT NULL, status INTEGER NOT NULL)")
        if "t" not in [r["name"] for r in db.execute("PRAGMA table_info(codes)")]:
            db.execute("ALTER TABLE codes ADD COLUMN t INTEGER NOT NULL DEFAULT 0")
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='bezit'").fetchone():
            for r in db.execute("SELECT id, aantal FROM bezit").fetchall():
                db.execute("INSERT INTO wijzigingen VALUES (?,?,?)", (uuid.uuid4().hex, r["id"], r["aantal"]))
            db.execute("DROP TABLE bezit")
    db.close()


def som(db, pid):
    return db.execute("SELECT COALESCE(SUM(verschil),0) s FROM wijzigingen WHERE id=?", (pid,)).fetchone()["s"]


def stand(db):
    bezit = {r["id"]: r["s"] for r in db.execute("SELECT id, SUM(verschil) s FROM wijzigingen GROUP BY id HAVING s > 0")}
    # Een zelf toegevoegde puzzel is zichtbaar zolang je hem hebt.
    eigen = [
        dict(id=r["id"], nl=r["titel"], en="", jaar=r["jaar"], tekenaar="", stuks=r["stuks"],
             nrs=[r["nr"]] if r["nr"] else [], eans=[], img=None, link=None,
             delen=[dict(titel=t, stuks=r["stuks"]) for t in json.loads(r["delen"])], eigen=True)
        for r in db.execute("SELECT * FROM eigen") if r["id"] in bezit
    ]
    extra = [dict(json.loads(r["puzzel"]), extra=True) for r in db.execute("SELECT * FROM extra WHERE status=1") if r["id"] not in CATALOGUS_IDS]
    bekend = CATALOGUS_IDS | {p["id"] for p in eigen + extra}
    return dict(
        bezit={i: n for i, n in bezit.items() if i in bekend},
        codes={r["ean"]: r["id"] for r in db.execute("SELECT * FROM codes") if r["id"] in bekend},
        eigen=eigen,
        extra=extra,
        overgeslagen=[r["id"] for r in db.execute("SELECT id FROM extra WHERE status=0")],
    )


def tel(db, pid, verschil):
    nu = som(db, pid)
    nieuw = max(0, max(0, nu) + verschil)
    if nieuw != nu:
        db.execute("INSERT INTO wijzigingen VALUES (?,?,?)", (uuid.uuid4().hex, pid, nieuw - nu))


def schoon(p):
    """Neemt van een nieuwe puzzel alleen de bekende velden over."""
    if not isinstance(p, dict):
        raise Fout("Ongeldige gegevens.")
    t = lambda d, k, n=200: str(d.get(k) or "").strip()[:n]
    pid, delen, eans = t(p, "id", 40), p.get("delen") or [], p.get("eans") or []
    if not re.fullmatch(r"j\d{5,12}", pid) or not t(p, "nl") or not isinstance(delen, list) or not isinstance(eans, list) \
            or any(not isinstance(x, dict) for x in delen) or any(not isinstance(e, list) or not e for e in eans):
        raise Fout("Ongeldige gegevens.")
    adres = lambda k, begin: t(p, k, 500) if t(p, k, 500).startswith(begin) else None
    return dict(id=pid, nl=t(p, "nl"), en="", jaar=t(p, "jaar", 4), tekenaar="", stuks=t(p, "stuks", 60), nrs=[pid[1:]],
                eans=[[str(e[0]), "jumbo"] for e in eans[:3] if geldige_ean(str(e[0]))],
                img=adres("img", "https://cdn.shopify.com/"), link=adres("link", "https://jumboplay.com/"),
                delen=[dict(titel=t(x, "titel"), stuks=t(x, "stuks", 60)) for x in delen[:12]])


def zet_extra(db, p, status):
    """Toevoegen gaat altijd boven overslaan, ook als pc en telefoon iets anders kozen."""
    p = schoon(p)
    db.execute("INSERT INTO extra VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET puzzel=excluded.puzzel, status=1 WHERE excluded.status > status",
               (p["id"], json.dumps(p, ensure_ascii=False), 1 if status else 0))
    return p["id"]


def voeg_eigen_samen(db, eigen, pid):
    """Zet het bezit van een zelf toegevoegde puzzel over. De vaste nummers voorkomen dubbel tellen als pc en telefoon dit allebei doen."""
    n = som(db, eigen)
    if n > 0 and re.fullmatch(r"e[0-9a-f]{12}", eigen):
        basis = (eigen[1:] + pid[1:]).ljust(31, "0")
        db.execute("INSERT OR IGNORE INTO wijzigingen VALUES (?,?,?)", (basis + "1", pid, n))
        db.execute("INSERT OR IGNORE INTO wijzigingen VALUES (?,?,?)", (basis + "2", eigen, -n))
        db.execute("UPDATE codes SET id=?, t=? WHERE id=?", (pid, int(time.time() * 1000), eigen))


def wijzig(db, pad, d):
    if pad == "/api/nieuw":
        pid = zet_extra(db, d.get("puzzel"), d.get("toevoegen") is True)
        if d.get("toevoegen") is True and d.get("eigen"):
            voeg_eigen_samen(db, str(d["eigen"]), pid)
        return pid
    if pad == "/api/eigen":
        titel = str(d.get("titel", "")).strip()[:200]
        if not titel:
            raise Fout("Vul een titel in.")
        pid = "e" + uuid.uuid4().hex[:12]
        velden = [str(d.get(k, "")).strip()[:60] for k in ("stuks", "nr", "jaar")]
        delen = [t.strip()[:200] for t in str(d.get("delen", "")).splitlines() if t.strip()][:12]
        db.execute("INSERT INTO eigen VALUES (?,?,?,?,?,?)", (pid, titel, *velden, json.dumps(delen, ensure_ascii=False)))
        tel(db, pid, 1)
    else:
        pid = str(d.get("id", ""))
        if pid not in CATALOGUS_IDS and not db.execute("SELECT 1 FROM eigen WHERE id=? UNION SELECT 1 FROM extra WHERE id=? AND status=1", (pid, pid)).fetchone():
            raise Fout("Deze puzzel bestaat niet.")
    if pad == "/api/aantal":
        if d.get("verschil") not in (1, -1):
            raise Fout("Ongeldig aantal.")
        tel(db, pid, d["verschil"])
    ean = str(d.get("ean") or "")
    if ean and pad in ("/api/eigen", "/api/koppel"):
        if not geldige_ean(ean):
            raise Fout("Deze barcode klopt niet.")
        db.execute("INSERT OR REPLACE INTO codes VALUES (?,?,?)", (ean, pid, int(time.time() * 1000)))
    return pid


def alles(db):
    return {t: [list(r) for r in db.execute(f"SELECT {velden} FROM {t}")] for t, velden in TABELLEN.items()}


TABELLEN = dict(wijzigingen="nr, id, verschil", codes="ean, id, t", eigen="id, titel, stuks, nr, jaar, delen", extra="id, puzzel, status")


def voeg_samen(db, d):
    """Neemt over wat deze pc nog niet kende. Bij barcodes wint de laatste koppeling."""
    def rijen(naam, soorten):
        lijst = d.get(naam, [] if naam == "extra" else None)  # de app van voor versie 1.3 kent 'extra' niet
        if not isinstance(lijst, list) or len(lijst) > 100000:
            raise Fout("Ongeldige gegevens.")
        for r in lijst:
            if not isinstance(r, list) or len(r) != len(soorten) or any(type(v) is not s for v, s in zip(r, soorten)) \
                    or any(isinstance(v, str) and len(v) > 4000 for v in r):
                raise Fout("Ongeldige gegevens.")
            yield r

    for nr, pid, verschil in rijen("wijzigingen", (str, str, int)):
        if not re.fullmatch(r"[0-9a-f]{32}", nr) or not re.fullmatch(r"\w{1,40}", pid) or abs(verschil) > 10000:
            raise Fout("Ongeldige gegevens.")
        db.execute("INSERT OR IGNORE INTO wijzigingen VALUES (?,?,?)", (nr, pid, verschil))
    for r in rijen("eigen", (str,) * 6):
        delen = json.loads(r[5])
        if not re.fullmatch(r"e[0-9a-f]{12}", r[0]) or not isinstance(delen, list) or any(not isinstance(x, str) for x in delen):
            raise Fout("Ongeldige gegevens.")
        db.execute("INSERT OR IGNORE INTO eigen VALUES (?,?,?,?,?,?)", r)
    for _, puzzel, status in rijen("extra", (str, str, int)):
        zet_extra(db, json.loads(puzzel), status)
    for ean, pid, t in rijen("codes", (str, str, int)):
        if not geldige_ean(ean) or not re.fullmatch(r"\w{1,40}", pid) or not 0 <= t < 10**14:
            raise Fout("Ongeldige gegevens.")
        db.execute("INSERT INTO codes VALUES (?,?,?) ON CONFLICT(ean) DO UPDATE SET id=excluded.id, t=excluded.t "
                   "WHERE excluded.t > t OR (excluded.t = t AND excluded.id > id)", (ean, pid, t))


def als_csv(db):
    s = stand(db)
    uit = io.StringIO()
    w = csv.writer(uit, delimiter=";")
    w.writerow(["Titel", "Stukjes", "Jaar", "Doosnummer", "Inhoud combidoos", "Aantal dozen"])
    veilig = lambda t: "'" + t if t[:1] in "=+-@" and t else t
    for p in sorted(CATALOGUS["puzzels"] + s["extra"] + s["eigen"], key=lambda p: p["nl"].lower()):
        n = s["bezit"].get(p["id"])
        if n:
            w.writerow([veilig(p["nl"]), p["stuks"], p["jaar"], ", ".join(p["nrs"]), veilig(" | ".join(x["titel"] for x in p["delen"])), n])
    return ("\ufeff" + uit.getvalue()).encode("utf-8")


class Verzoek(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def stuur(self, status, soort, inhoud, extra=()):
        if not isinstance(inhoud, bytes):
            inhoud = json.dumps(inhoud, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", soort)
        self.send_header("Content-Length", str(len(inhoud)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(inhoud)

    def json(self, status, d):
        self.stuur(status, "application/json; charset=utf-8", d)

    def toegang(self):
        """Deze pc mag altijd; een ander apparaat alleen met de code."""
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        if self.client_address[0] == "127.0.0.1":
            return host in ("localhost", "127.0.0.1")
        if not CODE:
            return False
        m = re.search(r"puzzelcode=([\w-]+)", self.headers.get("Cookie") or "")
        return bool(m) and hmac.compare_digest(m.group(1), hashlib.sha256(("puzzelkast" + CODE + SLEUTEL).encode()).hexdigest())

    def koppel_telefoon(self):
        nu = time.time()
        MISLUKT[:] = [t for t in MISLUKT if nu - t < 600]
        if len(MISLUKT) >= 10:
            return self.codepagina(429, "Te vaak een verkeerde code. Probeer het over 10 minuten opnieuw.")
        lengte = min(int(self.headers.get("Content-Length") or 0), 200)
        gegeven = parse_qs(self.rfile.read(lengte).decode("ascii", "replace")).get("code", [""])[0].strip()
        if not hmac.compare_digest(gegeven.encode(), CODE.encode()):
            MISLUKT.append(nu)
            return self.codepagina(403, "Deze code klopt niet. Kijk op de pc bij Telefoon koppelen.")
        bewijs = hashlib.sha256(("puzzelkast" + CODE + SLEUTEL).encode()).hexdigest()
        self.stuur(303, "text/plain", b"", [("Location", "/"), ("Set-Cookie", f"puzzelcode={bewijs}; Max-Age=31536000; HttpOnly; SameSite=Lax; Path=/")])

    def codepagina(self, status, melding):
        self.stuur(status, "text/html; charset=utf-8", CODEPAGINA.replace("MELDING", melding).encode("utf-8"))

    def do_GET(self):
        u = urlparse(self.path)
        if not self.toegang():
            if CODE and self.client_address[0] != "127.0.0.1" and u.path == "/":
                return self.codepagina(200, "Vul de code in die op de pc staat bij Telefoon koppelen.")
            return self.json(403, dict(fout="Geen toegang"))
        if u.path == "/api/telefoon":
            if self.client_address[0] != "127.0.0.1":
                return self.json(403, dict(fout="Alleen op de pc"))
            return self.json(200, dict(aan=bool(CODE), adres=f"http://{eigen_ip()}:{POORT}" if CODE else None, code=CODE, apk=APK.exists(), programma=PROGRAMMA, versie=VERSIE, proces=os.getpid()))
        if u.path == "/":
            return self.stuur(200, "text/html; charset=utf-8", (MAP / "web" / "index.html").read_bytes())
        if u.path == "/scanner.js":
            return self.stuur(200, "text/javascript; charset=utf-8", (MAP / "web" / "scanner.js").read_bytes())
        if u.path == "/kop.woff2":
            return self.stuur(200, "font/woff2", (MAP / "web" / "kop.woff2").read_bytes())
        if u.path == "/puzzelkast.apk" and APK.exists():
            return self.stuur(200, "application/vnd.android.package-archive", APK.read_bytes(),
                              [("Content-Disposition", 'attachment; filename="puzzelkast.apk"')])
        if u.path == "/api/catalogus":
            return self.json(200, CATALOGUS)
        if u.path in ("/api/stand", "/api/export.csv"):
            with SLOT:
                db = verbinding()
                try:
                    if u.path == "/api/stand":
                        return self.json(200, stand(db))
                    return self.stuur(200, "text/csv; charset=utf-8", als_csv(db),
                                      [("Content-Disposition", 'attachment; filename="mijn-puzzels.csv"')])
                finally:
                    db.close()
        self.json(404, dict(fout="Niet gevonden"))

    def do_HEAD(self):
        ok = self.path == "/puzzelkast.apk" and self.toegang() and APK.exists()
        self.send_response(200 if ok else 404)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self):
        if self.path == "/koppelen" and CODE and self.client_address[0] != "127.0.0.1":
            return self.koppel_telefoon()
        # De eigen kop voorkomt dat een andere website ongemerkt iets kan wijzigen.
        if not self.toegang() or self.headers.get("X-Puzzelkast") != "1":
            return self.json(403, dict(fout="Geen toegang"))
        if self.path in ("/api/telefoon", "/api/afsluiten") and PROGRAMMA and self.client_address[0] == "127.0.0.1":
            self.json(200, dict(ok=True))
            return threading.Timer(0.3, stop, (self.path == "/api/telefoon",)).start()
        if self.path == "/api/versie" and PROGRAMMA and self.client_address[0] == "127.0.0.1":
            if not BIJWERKEN.acquire(blocking=False):
                return self.json(409, dict(fout="Het bijwerken is al bezig."))
            try:
                werk_bij()
                threading.Timer(60, BIJWERKEN.release).start()  # tot die tijd sluit de installer deze versie af
                return self.json(200, dict(ok=True))
            except Fout as e:
                BIJWERKEN.release()
                return self.json(400, dict(fout=str(e)))
        if self.path not in ("/api/aantal", "/api/koppel", "/api/eigen", "/api/nieuw", "/api/bijwerken"):
            return self.json(404, dict(fout="Niet gevonden"))
        try:
            lengte = int(self.headers.get("Content-Length") or 0)
            if not 0 < lengte < (20_000_000 if self.path == "/api/bijwerken" else 10000):
                raise Fout("Ongeldig verzoek.")
            d = json.loads(self.rfile.read(lengte))
            if not isinstance(d, dict):
                raise Fout("Ongeldig verzoek.")
            with SLOT:
                db = verbinding()
                try:
                    with db:
                        if self.path == "/api/bijwerken":
                            voeg_samen(db, d)
                            return self.json(200, alles(db))
                        pid = wijzig(db, self.path, d)
                    self.json(200, dict(id=pid, **stand(db)))
                finally:
                    db.close()
        except (Fout, ValueError) as e:
            self.json(400, dict(fout=str(e) if isinstance(e, Fout) else "Ongeldig verzoek."))


def stop(telefoon_wisselen):
    with SLOT:  # wacht tot een lopende wijziging klaar is
        if telefoon_wisselen:
            TELEFOON_AAN.unlink() if TELEFOON_AAN.exists() else TELEFOON_AAN.write_text("aan")
            subprocess.Popen([sys.executable, *[a for a in sys.argv if a != "--herstart"], "--herstart"], cwd=MAP)
        os._exit(0)


def melding(tekst):
    if PROGRAMMA:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, tekst, "Puzzelkast", 0x30)
    else:
        print(tekst)


def draait_al():
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{POORT}/api/telefoon", timeout=3) as r:
            return json.load(r).get("programma")
    except (OSError, ValueError, AttributeError):
        return False


class Server(ThreadingHTTPServer):
    allow_reuse_address = False  # anders kunnen er op Windows ongemerkt twee tegelijk draaien


def maak_server():
    for poging in range(40 if "--herstart" in sys.argv else 1):
        try:
            return Server(("0.0.0.0" if TELEFOON else "127.0.0.1", POORT), Verzoek)
        except OSError:
            time.sleep(0.25)


def eigen_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))  # verstuurt niets, kiest alleen de netwerkkaart
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


if __name__ == "__main__":
    server = maak_server()
    if not server:
        if PROGRAMMA and draait_al():
            if "--geen-browser" not in sys.argv:
                webbrowser.open(f"http://localhost:{POORT}")
            sys.exit(0)
        melding(f"Puzzelkast draait al, of een ander programma gebruikt poort {POORT}. Sluit het oude zwarte venster en probeer het opnieuw.")
        sys.exit(1)
    try:
        DB.parent.mkdir(parents=True, exist_ok=True)
        start_db()
    except (OSError, sqlite3.Error) as e:
        melding(f"Je verzameling kan niet worden geopend: {e}")
        sys.exit(1)
    if TELEFOON:
        CODE = telefooncode()
        sleutelbestand = DB.with_name("telefoon-sleutel.txt")
        if not sleutelbestand.exists():
            sleutelbestand.write_text(secrets.token_hex(16))
        SLEUTEL = sleutelbestand.read_text().strip()
    print(f"Puzzelkast draait op http://localhost:{POORT}")
    if TELEFOON:
        print(f"\nOp je telefoon (zelfde wifi):\n\n    http://{eigen_ip()}:{POORT}\n    code: {CODE}\n")
    print("Laat dit venster open. Sluiten = app stoppen.", flush=True)
    if "--geen-browser" not in sys.argv and "--herstart" not in sys.argv:
        webbrowser.open(f"http://localhost:{POORT}")
    if PROGRAMMA:
        threading.Timer(15, ruim_op).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
