"""Zet Puzzelkast neer voor de huidige gebruiker, met snelkoppelingen. Beheerdersrechten zijn niet nodig.

Wordt gestart door Installeren.bat, met de meegeleverde Python. Met --verwijder haalt hij alles weer weg.
De knop Bijwerken in de app start hem met --bijwerken.
"""
import ctypes
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import uuid
import winreg
from ctypes import wintypes
from pathlib import Path

HIER = Path(__file__).resolve().parent
VERSIE = "1.5"


def optie(naam, standaard):
    return sys.argv[sys.argv.index(naam) + 1] if naam in sys.argv else standaard


def bekende_map(guid):
    pad = ctypes.c_wchar_p()
    if ctypes.windll.shell32.SHGetKnownFolderPath(uuid.UUID(guid).bytes_le, 0, None, ctypes.byref(pad)):
        raise OSError("De map voor snelkoppelingen is niet gevonden.")
    return Path(pad.value)


LOKAAL = Path(os.environ["LOCALAPPDATA"])
STIL = "--stil" in sys.argv
NAAM = optie("--naam", "Puzzelkast")
POORT = int(optie("--poort", 8791))
DOEL = Path(optie("--doel", LOKAAL / "Programs" / "Puzzelkast"))
DATA = Path(optie("--data", LOKAAL / "Puzzelkast"))
MENU = Path(optie("--menu", None) or bekende_map("A77F5D77-2E2B-44C3-A6A2-ABA601054A51"))
BUREAUBLAD = Path(optie("--bureaublad", None) or bekende_map("B4BFCC3A-DB2C-424C-B029-7FE99A87C641"))
SLEUTEL = "Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\" + NAAM
KOPPELINGEN = [MENU / f"{NAAM}.lnk", BUREAUBLAD / f"{NAAM}.lnk"]


def vraag(tekst, soort=0x40):
    """0x40 melding, 0x10 fout, 0x124 vraag ja/nee met 'nee' als standaard. Geeft True bij ja."""
    return False if STIL else ctypes.windll.user32.MessageBoxW(None, tekst, "Puzzelkast", soort | 0x10000) == 6


def snelkoppeling(lnk, doel, argumenten, icoon):
    """Maakt een .lnk via IShellLinkW, het onderdeel van Windows dat daarvoor bedoeld is."""
    ole = ctypes.windll.ole32
    guid = lambda g: uuid.UUID(g).bytes_le

    def doe(obj, plek, soorten, *a):
        tabel = ctypes.cast(ctypes.cast(obj, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        r = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *soorten)(tabel[plek])(obj, *a)
        if r < 0:
            raise OSError(f"Snelkoppeling maken is mislukt ({r & 0xFFFFFFFF:08X}).")

    ole.CoInitialize(None)
    link, bestand = ctypes.c_void_p(), ctypes.c_void_p()
    if ole.CoCreateInstance(guid("00021401-0000-0000-C000-000000000046"), None, 1, guid("000214F9-0000-0000-C000-000000000046"), ctypes.byref(link)) < 0:
        raise OSError("Snelkoppeling maken is mislukt.")
    tekst = ctypes.c_wchar_p
    doe(link, 20, [tekst], str(doel))
    doe(link, 11, [tekst], argumenten)
    doe(link, 9, [tekst], str(DOEL))
    doe(link, 7, [tekst], "Je Jan van Haasteren-puzzels")
    doe(link, 17, [tekst, ctypes.c_int], str(icoon), 0)
    doe(link, 0, [ctypes.c_void_p, ctypes.c_void_p], guid("0000010B-0000-0000-C000-000000000046"), ctypes.addressof(bestand))
    doe(bestand, 6, [tekst, ctypes.c_int], str(lnk), 1)
    doe(bestand, 2, [])
    doe(link, 2, [])


def poort_bezet():
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", POORT)) == 0


def sluit_app():
    if not poort_bezet():
        return
    try:
        v = urllib.request.Request(f"http://127.0.0.1:{POORT}/api/afsluiten", data=b"{}", headers={"X-Puzzelkast": "1"})
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open(v, timeout=5).close()
    except OSError:
        pass  # een oude versie met zwart venster kent dit nog niet
    for _ in range(40):
        if not poort_bezet():
            time.sleep(0.5)
            return
        time.sleep(0.25)
    raise OSError("Puzzelkast staat nog aan. Sluit het zwarte venster en probeer het opnieuw.")


def kies_oude():
    class OFN(ctypes.Structure):
        _fields_ = [("lStructSize", wintypes.DWORD), ("hwndOwner", wintypes.HWND), ("hInstance", wintypes.HINSTANCE), ("lpstrFilter", wintypes.LPCWSTR),
                    ("lpstrCustomFilter", wintypes.LPWSTR), ("nMaxCustFilter", wintypes.DWORD), ("nFilterIndex", wintypes.DWORD), ("lpstrFile", ctypes.c_void_p),
                    ("nMaxFile", wintypes.DWORD), ("lpstrFileTitle", wintypes.LPWSTR), ("nMaxFileTitle", wintypes.DWORD), ("lpstrInitialDir", wintypes.LPCWSTR),
                    ("lpstrTitle", wintypes.LPCWSTR), ("Flags", wintypes.DWORD), ("nFileOffset", wintypes.WORD), ("nFileExtension", wintypes.WORD),
                    ("lpstrDefExt", wintypes.LPCWSTR), ("lCustData", wintypes.LPARAM), ("lpfnHook", ctypes.c_void_p), ("lpTemplateName", wintypes.LPCWSTR),
                    ("pvReserved", ctypes.c_void_p), ("dwReserved", wintypes.DWORD), ("FlagsEx", wintypes.DWORD)]
    pad = ctypes.create_unicode_buffer(2048)
    o = OFN(lStructSize=ctypes.sizeof(OFN), lpstrFilter="Verzameling (mijn-puzzels.db)\0mijn-puzzels.db\0\0", lpstrFile=ctypes.addressof(pad), nMaxFile=2048,
            lpstrTitle="Kies mijn-puzzels.db in de oude map", Flags=0x1000 | 0x800 | 0x8)
    return Path(pad.value) if ctypes.windll.comdlg32.GetOpenFileNameW(ctypes.byref(o)) else None


def installeer():
    bijwerken = (DOEL / "server.py").exists()
    print("Puzzelkast wordt " + ("bijgewerkt" if bijwerken else "geïnstalleerd") + ". Even geduld...", flush=True)
    sluit_app()
    DATA.mkdir(parents=True, exist_ok=True)
    if not (DATA / "mijn-puzzels.db").exists():  # een bestaande verzameling wordt nooit overschreven
        oud = Path(optie("--oud", "")) if "--oud" in sys.argv else None
        if vraag("Gebruikte je Puzzelkast al uit een losse map, en wil je die verzameling overnemen?\n\nNieuw met Puzzelkast? Kies dan Nee.", 0x124):
            oud = kies_oude()
        if oud:
            for naam in ("telefoon-code.txt", "telefoon-sleutel.txt", "mijn-puzzels.db"):
                if oud.with_name(naam).exists():
                    shutil.copy2(oud.with_name(naam), DATA / naam)
    shutil.copytree(HIER, DOEL, dirs_exist_ok=True, ignore=shutil.ignore_patterns("*.db", "telefoon-*.txt", "backup", "__pycache__"))
    pythonw = DOEL / "python" / "pythonw.exe"
    arg = f'"{DOEL / "server.py"}" --programma'
    if "--data" in sys.argv or "--poort" in sys.argv:
        arg += f' --poort {POORT} --db "{DATA / "mijn-puzzels.db"}"'
    for lnk in KOPPELINGEN:
        snelkoppeling(lnk, pythonw, arg, DOEL / "puzzelkast.ico")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, SLEUTEL) as k:
        for naam, waarde in dict(DisplayName="Puzzelkast", DisplayVersion=VERSIE, DisplayIcon=str(DOEL / "puzzelkast.ico"), InstallLocation=str(DOEL),
                                 UninstallString=f'"{pythonw}" "{DOEL / "installeer.py"}" --verwijder').items():
            winreg.SetValueEx(k, naam, 0, winreg.REG_SZ, waarde)
        for naam, waarde in dict(EstimatedSize=24000, NoModify=1, NoRepair=1).items():
            winreg.SetValueEx(k, naam, 0, winreg.REG_DWORD, waarde)
    if not STIL:
        os.startfile(KOPPELINGEN[0])
        vraag("Klaar! Puzzelkast opent nu in je browser.\n\nVoortaan start je het met de snelkoppeling op je bureaublad of in het startmenu. "
              "De map met de installatie mag je weggooien.")


def zet_neer(bron):
    """Een bestand kan na het afsluiten nog heel even in gebruik zijn, bijvoorbeeld door een virusscanner."""
    for poging in range(8):
        try:
            return shutil.copytree(bron, DOEL, dirs_exist_ok=True, ignore=shutil.ignore_patterns("*.db", "telefoon-*.txt", "backup", "__pycache__"))
        except (OSError, shutil.Error):
            if poging == 7:
                raise
            time.sleep(1)


def werk_bij():
    """Zet deze versie over de bestaande heen. Lukt dat niet, dan komt de oude terug. De verzameling staat in een andere map."""
    if not (DOEL / "server.py").exists():
        raise OSError("Puzzelkast is hier niet geïnstalleerd.")
    oud = HIER.parent.parent / "oud"
    shutil.copytree(DOEL, oud, ignore=shutil.ignore_patterns("__pycache__"))
    sluit_app()
    try:
        zet_neer(HIER)
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, SLEUTEL, 0, winreg.KEY_SET_VALUE) as k:
                winreg.SetValueEx(k, "DisplayVersion", 0, winreg.REG_SZ, VERSIE)
        except FileNotFoundError:
            pass
    except (OSError, shutil.Error):
        zet_neer(oud)
        raise
    finally:
        subprocess.Popen([str(DOEL / "python" / "pythonw.exe"), str(DOEL / "server.py"), *json.loads(optie("--start", '["--programma"]')), "--herstart"], cwd=DOEL)


def verwijder():
    if not STIL and not vraag(f"Puzzelkast van deze pc verwijderen?\n\nJe verzameling blijft bewaard in:\n{DATA}", 0x124):
        return
    if not (HIER / "server.py").exists() or HIER != DOEL.resolve():
        raise OSError("Dit is niet de map waarin Puzzelkast is geïnstalleerd.")
    sluit_app()
    for lnk in KOPPELINGEN:
        lnk.unlink(missing_ok=True)
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, SLEUTEL)
    except FileNotFoundError:
        pass
    # Alleen de eigen bestanden; staat er iets anders in de map, dan blijft dat staan.
    for naam in ("server.py", "catalogus.json", "puzzelkast.apk", "puzzelkast.ico", "installeer.py", "web/index.html", "web/scanner.js", "web/kop.woff2", "web/kop-licentie.txt"):
        (HIER / naam).unlink(missing_ok=True)
    try:
        (HIER / "web").rmdir()
    except OSError:
        pass
    vraag("Puzzelkast is verwijderd.")
    # Python is nu zelf nog in gebruik en wordt opgeruimd zodra dit klaar is.
    subprocess.Popen(f'cmd.exe /c ping -n 3 127.0.0.1 >nul & rmdir /s /q "{HIER / "python"}" & rmdir "{HIER}"',
                     cwd=os.environ.get("TEMP", "C:\\"), creationflags=subprocess.CREATE_NO_WINDOW)


if __name__ == "__main__":
    try:
        verwijder() if "--verwijder" in sys.argv else werk_bij() if "--bijwerken" in sys.argv else installeer()
    except (OSError, shutil.Error) as e:
        if sys.stdout:
            print("Niet gelukt:", e)
        vraag(f"Dat is niet gelukt.\n\n{e}", 0x10)
        sys.exit(1)
