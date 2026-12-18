"""Récupère les prévisions de courant Ifremer MARC (MARS2D Bretagne Sud, maille 250 m)
sur une grille fixe et les écrit dans data/courants.json pour la page Météo nav.
Lancé par GitHub Actions (.github/workflows/courants.yml). Bibliothèque standard uniquement."""
import json, math, os, sys, time, urllib.error, urllib.request, xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

BASE = "https://tds1.ifremer.fr/thredds/wms/MARC-SUDBZH250-L1_MARS2D-FOR_FULL_TIME_SERIE"
PARIS = ZoneInfo("Europe/Paris")


def grille(lo0, lo1, la0, la1, pas):
    pts, la = [], la0
    while la <= la1 + 1e-9:
        lo = lo0
        while lo <= lo1 + 1e-9:
            pts.append((round(la, 4), round(lo, 4)))
            lo += pas * 1.48  # même espacement en km dans les deux sens à 47°N
        la += pas
    return pts


# Large : Belle-Île, Quiberon, Houat/Hoëdic, Vilaine, Le Croisic. Fin : golfe du Morbihan et ses passes.
# Le golfe d'abord (prioritaire), puis le large ; sans doublons.
# Ifremer répond lentement (~20 s par point depuis GitHub) : grille volontairement légère.
# Passages clés d'abord (là où le courant compte vraiment), puis le golfe, puis le large.
PASSES = [(47.552, -2.925),  # goulet du Morbihan (Port-Navalo / Kerpenhir)
          (47.565, -2.905), (47.585, -2.880),  # chenal d'entrée, vers l'île Longue
          (47.600, -2.850),  # passage de l'île aux Moines
          (47.535, -2.905),  # devant le Crouesty
          (47.455, -3.045),  # passage de la Teignouse
          (47.385, -3.000),  # passage des Soeurs (Houat / Hoëdic)
          (47.360, -3.100),  # passage du Béniguet
          (47.300, -3.200)]  # entre Quiberon et Belle-Île
_golfe = [p for p in grille(-2.98, -2.68, 47.53, 47.65, 0.03) if p not in PASSES]
POINTS = PASSES + _golfe + [p for p in grille(-3.30, -2.40, 47.22, 47.62, 0.10) if p not in set(_golfe)]
BUDGET_S = 45 * 60  # au-delà, on enregistre ce qu'on a
HORIZON_H = 48


ENTETES = {"User-Agent": "meteo-nav-perso/1.0 (github.com/ar-mor-nav/ar-mor-nav.github.io)"}


def get(url, essais=5):
    for i in range(essais):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=ENTETES), timeout=90) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 400 or i == essais - 1:  # requête invalide : inutile d'insister
                raise
            time.sleep(30 * (i + 1) if e.code == 429 else 10 * (i + 1))
        except Exception:
            if i == essais - 1:
                raise
            time.sleep(10 * (i + 1))


def fin_dispo():
    j = json.loads(get(f"{BASE}?request=GetMetadata&item=layerDetails&layerName=U"))
    an = max(map(int, j["datesWithData"]))
    mois = max(map(int, j["datesWithData"][str(an)]))
    jour = max(j["datesWithData"][str(an)][str(mois)])
    d = f"{an}-{mois + 1:02d}-{jour:02d}"
    pas = json.loads(get(f"{BASE}?request=GetMetadata&item=timesteps&layerName=U&day={d}"))["timesteps"]
    return datetime.strptime(d + "T" + max(pas)[:8], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)


def serie(couche, la, lo, debut, fin):
    url = (f"{BASE}?service=WMS&version=1.1.1&request=GetFeatureInfo&layers={couche}&query_layers={couche}"
           f"&styles=&srs=EPSG:4326&bbox={lo-0.001},{la-0.001},{lo+0.001},{la+0.001}&width=3&height=3&x=1&y=1"
           f"&info_format=text/xml&time={debut:%Y-%m-%dT%H:%M:%S.000Z}/{fin:%Y-%m-%dT%H:%M:%S.000Z}")
    out = {}
    for fi in ET.fromstring(get(url)).iter("FeatureInfo"):
        t = datetime.strptime(fi.findtext("time")[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
        try:
            v = float(fi.findtext("value"))
        except (TypeError, ValueError):
            continue
        if t.minute == 0 and math.isfinite(v):
            out[t.astimezone(PARIS).strftime("%Y-%m-%dT%H:00")] = v
    return out


T0 = time.time()
FAITS = [0]


def point(p, debut, fin):
    if time.time() - T0 > BUDGET_S:
        return p, {}
    time.sleep(0.3)  # rester discret avec le serveur d'Ifremer
    FAITS[0] += 1
    if FAITS[0] % 20 == 0:
        print(f"{FAITS[0]}/{len(POINTS)} points, {time.time() - T0:.0f} s", flush=True)
    try:
        u, v = serie("U", *p, debut, fin), serie("V", *p, debut, fin)
    except Exception as e:
        print("échec", p, e, file=sys.stderr)
        return p, {}
    return p, {t: (math.hypot(u[t], v[t]) * 1.94384, (math.degrees(math.atan2(u[t], v[t])) + 360) % 360)
               for t in u if t in v}


def main():
    fin = min(fin_dispo(), datetime.now(timezone.utc) + timedelta(hours=HORIZON_H))
    fin = fin.replace(minute=0, second=0, microsecond=0)
    debut = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
    with ThreadPoolExecutor(3) as ex:
        res = list(ex.map(lambda p: point(p, debut, fin), POINTS))
    temps = sorted({t for _, s in res for t in s})
    pts, vit, dirs = [], [], []
    for p, s in res:
        if len(s) < len(temps) * 0.5:  # point à terre ou en échec
            continue
        pts.append(list(p))
        vit.append([round(s[t][0], 1) if t in s else None for t in temps])
        dirs.append([round(s[t][1]) if t in s else None for t in temps])
    if len(pts) < 10:
        sys.exit(f"Trop peu de points valides ({len(pts)}), fichier non modifié.")
    os.makedirs("data", exist_ok=True)
    with open("data/courants.json", "w") as f:
        json.dump({"source": "Ifremer MARC MARS2D SUDBZH250 (licence ouverte Etalab)",
                   "genere": datetime.now(timezone.utc).isoformat(timespec="minutes"),
                   "temps": temps, "pts": pts, "v": vit, "d": dirs}, f, separators=(",", ":"))
    print(f"{len(pts)} points, {len(temps)} heures")


if __name__ == "__main__":
    main()
