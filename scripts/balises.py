"""Balisage, phares et dangers (OpenStreetMap / OpenSeaMap, ODbL) -> data/balises.json
Une entrée par marque : position, type, nom, caractéristiques du feu, liens Wikidata / Wikipédia / photo s'il y en a.
L'appli affiche ces infos (et la photo et le résumé Wikipédia, chargés à la demande) quand on touche une marque."""
import json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from geo import overpass

BB = "46.0,-5.3,48.95,-1.0"   # de La Rochelle à Saint-Malo
TYPES = "buoy_lateral|buoy_cardinal|buoy_isolated_danger|buoy_safe_water|buoy_special_purpose|beacon_lateral|beacon_cardinal|beacon_isolated_danger|beacon_safe_water|beacon_special_purpose|light_major|light_minor|light_vessel|light_float|daymark|landmark|wreck|rock|mooring"
COUL = {"red": "R", "green": "G", "white": "W", "yellow": "Y", "blue": "Bu", "orange": "Or", "violet": "Vi"}


def feu(t, p):
    car = t.get(p + "character")
    if not car: return None
    s = car
    if t.get(p + "group"): s += f"({t[p + 'group']})"
    c = "".join(COUL.get(x, "") for x in t.get(p + "colour", "").split(";"))
    if c: s += " " + c
    if t.get(p + "period"): s += f" {t[p + 'period']}s"
    if t.get(p + "height"): s += f" {t[p + 'height']}m"
    if t.get(p + "range"): s += f" {t[p + 'range']}M"
    return s


def main():
    q = f'[out:json][timeout:180];nwr["seamark:type"~"^({TYPES})$"]({BB});out center tags;'
    out = []
    for e in overpass(q):
        t = e.get("tags", {}); ty = t["seamark:type"]
        la, lo = (e["lat"], e["lon"]) if "lat" in e else (e["center"]["lat"], e["center"]["lon"])
        if ty == "landmark" and not any(k.startswith("seamark:light") for k in t): continue   # amers sans feu : déjà dans les noms
        r = {"a": round(la, 5), "o": round(lo, 5), "t": ty}
        def g(k, cle):
            v = t.get(f"seamark:{ty}:{k}")
            if v: r[cle] = v
        g("category", "c"); g("shape", "f"); g("colour", "co"); g("colour_pattern", "m")
        topm = t.get("seamark:topmark:shape")
        if topm: r["v"] = topm
        n = t.get("seamark:name") or t.get("name")
        if n: r["n"] = n
        lum = [x for x in [feu(t, "seamark:light:")] + [feu(t, f"seamark:light:{i}:") for i in range(1, 9)] if x]
        if lum: r["l"] = " · ".join(dict.fromkeys(lum))
        for k, cle in (("wikidata", "w"), ("wikipedia", "p"), ("wikimedia_commons", "i"), ("image", "im"), ("seamark:fog_signal:category", "b"), ("ref", "r")):
            if t.get(k): r[cle] = t[k]
        out.append(r)
    os.makedirs("data", exist_ok=True)
    json.dump({"source": "© OpenStreetMap / OpenSeaMap (ODbL)", "b": out}, open("data/balises.json", "w"), ensure_ascii=False, separators=(",", ":"))
    print(len(out), "marques,", os.path.getsize("data/balises.json") // 1024, "Ko")


if __name__ == "__main__":
    main()
