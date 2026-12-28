"""Zoekt één keer per maand nieuwe Jan van Haasteren-puzzels in de openbare productlijst van Jumbo.

Schrijft nieuw.json. De app haalt dat bestand op en vraagt per puzzel of je hem wilt toevoegen.
python zoek-nieuw.py            ophalen bij Jumbo
python zoek-nieuw.py --map <m>  proefdraaien met eerder opgehaalde bestanden p1.json, p2.json, ...
"""
import datetime, json, pathlib, re, subprocess, sys, time

HIER = pathlib.Path(__file__).resolve().parent
JUMBO = "https://jumboplay.com/nl-nl"
MAP = pathlib.Path(sys.argv[sys.argv.index("--map") + 1]) if "--map" in sys.argv else None


def haal(pad):
    r = subprocess.run(["curl", "-sfL", "--max-time", "40", "-A", "puzzelkast-lijst/1.0", JUMBO + pad], capture_output=True)
    if r.returncode:
        raise SystemExit(f"Jumbo gaf geen antwoord op {pad} (curl {r.returncode}). De oude lijst blijft staan.")
    time.sleep(1)
    return json.loads(r.stdout)


def producten():
    for n in range(1, 15):
        if MAP:
            f = MAP / f"p{n}.json"
            deel = json.loads(f.read_text(encoding="utf-8"))["products"] if f.exists() else []
        else:
            deel = haal(f"/products.json?limit=250&page={n}")["products"]
        yield from deel
        if len(deel) < 250:
            return


def is_puzzel(q):
    return q["product_type"] == "Puzzles" and "Puzzle Mates" not in q["title"] and re.search(r"haasteren|jvh", " ".join([q["title"], q["handle"], *q["tags"]]), re.I)


def ean_geldig(e):
    return bool(re.fullmatch(r"\d{13}", e or "")) and sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(e)) % 10 == 0


STUKS = re.compile(r"\(?\s*(?:(\d+)\s*[x×]\s*)?([\d.]+)\s*(?:stukjes|stuks|pieces|pcs)\s*\)?", re.I)


def puzzel(q):
    sku = q["variants"][0]["sku"]
    ruw = re.sub(r"[\u200b\u00a0]", " ", q["title"])
    m = STUKS.search(ruw)
    titel = re.sub(r"\s+", " ", re.sub(r"^Jan van Haasteren\s*(-\s*)?", "", STUKS.sub("", ruw).strip(), flags=re.I)).strip(" -–")
    aantal, stuks = (int(m[1] or 1), m[2].replace(".", "")) if m else (1, "")
    delen = []
    if aantal > 1:
        for grens in (r"\s+&\s+|\s*\|\s*", r"\s+&\s+|\s*\|\s*|,\s+"):
            namen = [t.strip() for t in re.split(grens, titel)]
            if len(namen) == aantal:  # anders is niet zeker welke puzzels erin zitten
                delen = [dict(titel=t, stuks=stuks) for t in namen]
                break
    return dict(id="j" + sku, nl=titel, en="", jaar=q["published_at"][:4], tekenaar="",
                stuks=f"{aantal}-in-1 combidoos" if aantal > 1 else stuks and stuks + " stukjes",
                nrs=[sku], eans=[], img=q["images"][0]["src"] + "&width=400" if q["images"] else None,
                link=f"{JUMBO}/products/{q['handle']}", delen=delen)


def main():
    bekend = {n for p in json.loads((HIER / "puzzel-app/catalogus.json").read_text(encoding="utf-8"))["puzzels"] for n in p["nrs"]}
    bestand = HIER / "nieuw.json"
    lijst = {p["id"]: p for p in json.loads(bestand.read_text(encoding="utf-8"))["puzzels"]} if bestand.exists() else {}
    gevonden = [q for q in producten() if is_puzzel(q)]
    if len(gevonden) < 50:
        raise SystemExit(f"Maar {len(gevonden)} puzzels gevonden: de lijst van Jumbo is waarschijnlijk veranderd. De oude lijst blijft staan.")
    vers = 0
    for q in gevonden:
        sku = q["variants"][0]["sku"] or ""
        if sku in bekend or not re.fullmatch(r"\d{5,12}", sku):
            continue
        p, oud = puzzel(q), lijst.get("j" + sku)
        vers += not oud
        if oud and oud["eans"]:
            p["eans"] = oud["eans"]
        elif not MAP:
            e = haal(f"/products/{q['handle']}.js")["variants"][0].get("barcode")
            if ean_geldig(e):
                p["eans"] = [[e, "jumbo"]]
        lijst[p["id"]] = p
    over = sorted((p for p in lijst.values() if p["nrs"][0] not in bekend), key=lambda p: p["nrs"][0], reverse=True)
    bestand.write_text(json.dumps(dict(gecontroleerd=str(datetime.date.today()), puzzels=over), ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(gevonden)} puzzels bij Jumbo, {vers} nieuw, {len(over)} in nieuw.json")


if __name__ == "__main__":
    main()
