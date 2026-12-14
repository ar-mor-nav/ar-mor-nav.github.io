"""Hauteurs d'eau prévues par le Shom (modèle TOLOSA, océanogramme gratuit de data.shom.fr),
ramenées au zéro des cartes, pour la page Météo nav. Écrit data/niveaux.json."""
import json, os, urllib.request, math
from datetime import timedelta
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")
ENTETES = {"User-Agent": "meteo-nav-perso/1.0 (github.com/poreloff/Ar-Mor)"}
# identifiant, nom, latitude, longitude du point de calcul (en mer, près du port), marégraphe Shom le plus proche
SPOTS = [
    ("saint-malo", "Saint-Malo", 48.650, -2.040, 410),
    ("saint-quay", "Saint-Quay-Portrieux", 48.650, -2.810, 506),
    ("roscoff", "Roscoff", 48.725, -3.965, 54),
    ("le-conquet", "Le Conquet", 48.360, -4.790, 152),
    ("brest", "Brest", 48.375, -4.505, 3),
    ("audierne", "Audierne", 48.010, -4.540, 6305),
    ("concarneau", "Concarneau", 47.865, -3.910, 160),
    ("port-tudy", "Port-Tudy (Groix)", 47.648, -3.440, 71),
    ("lorient", "Lorient", 47.705, -3.360, 6349),
    ("crouesty", "Port du Crouesty", 47.540, -2.905, 185),
    ("larmor-baden", "Larmor-Baden (golfe)", 47.583, -2.893, 449),
]
# Points de repli si le premier ne renvoie rien (le modèle ne couvre pas toutes les mailles) : on s'écarte vers le large
DECALAGES = [(0, 0), (0.01, 0), (-0.01, 0), (0, -0.015), (0, 0.015), (0.02, -0.02), (-0.02, -0.02), (-0.03, 0)]
REPLIS = {"brest": [(48.36, -4.58), (48.33, -4.62), (48.30, -4.70)]}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=ENTETES), timeout=90) as r:
        return r.read().decode("utf-8")


def spot(la, lo):
    txt = get(f"https://services.data.shom.fr/oceano/render/text?duration=4&delta-date=0&lon={lo}&lat={la}&utc=0&lang=fr")
    zh = json.loads(get(f"https://services.data.shom.fr/oceano/data/verticalRef?lon={lo}&lat={la}&dstRef=ZH2"))
    h, s = {}, {}
    sources = {}
    for ligne in txt.splitlines():
        if ligne.startswith("#") or ligne.count(";") < 3:
            continue
        date, _, val, src = ligne.split(";")[:4]
        sources[src] = sources.get(src, 0) + 1
        if src not in ("8", "9") or val == "":
            continue
        t = datetime.strptime(date, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).astimezone(PARIS).strftime("%Y-%m-%dT%H:00")
        (h if src == "9" else s)[t] = float(val)
    if not h:
        print("  sources reçues :", sources, "| début :", txt[:200].replace("\n", " "))
    # hauteur au-dessus du zéro des cartes = hauteur / niveau moyen + écart niveau moyen -> zéro des cartes
    return {"zh": zh["value"], "incertitude": zh.get("uncertainness"),
            "hauteur": {t: round(v + zh["value"], 2) for t, v in h.items()},
            "surcote": {t: round(v, 2) for t, v in s.items()}}


# ---------- Jours 5 à 7 : prévision astronomique calculée à partir des marégraphes Shom (gratuit) ----------
# Le Shom ne donne gratuitement que 4 jours de prévision. Au-delà, on calcule la marée astronomique (sans effet météo)
# par analyse harmonique de 6 mois de mesures du marégraphe le plus proche.
ONDES = {  # vitesses angulaires en degrés/heure
    "M2": 28.9841042, "S2": 30.0, "N2": 28.4397295, "K2": 30.0821373, "2N2": 27.8953548, "MU2": 27.9682084, "NU2": 28.5125831, "L2": 29.5284789,
    "K1": 15.0410686, "O1": 13.9430356, "P1": 14.9589314, "Q1": 13.3986609, "M4": 57.9682084, "MS4": 58.9841042, "MN4": 57.4238337,
    "M6": 86.9523127, "2MS6": 87.9682084, "MK3": 44.0251729, "M3": 43.4761563, "M8": 115.9364166, "MSf": 1.0158958}


def mesures(ident, jours=180):
    fin = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    somme, nb = {}, {}
    for k in range(jours // 15):
        a, b = fin - timedelta(days=15 * (k + 1)), fin - timedelta(days=15 * k)
        url = (f"https://services.data.shom.fr/maregraphie/observation/json/{ident}?sources=1"
               f"&dtStart={a:%Y-%m-%dT%H:%M:%SZ}&dtEnd={b:%Y-%m-%dT%H:%M:%SZ}")
        try:
            for d in json.loads(get(url)).get("data", []):
                if d.get("value") is None: continue
                t = datetime.strptime(d["timestamp"], "%Y/%m/%d %H:%M:%S").replace(tzinfo=timezone.utc)
                h = int(t.timestamp() // 3600)
                somme[h] = somme.get(h, 0) + d["value"]; nb[h] = nb.get(h, 0) + 1
        except Exception as e:
            print("  mesures", ident, a.date(), "indisponibles :", e)
    return {h: somme[h] / nb[h] for h in somme if nb[h] >= 20}


def analyse(serie):
    import numpy as np
    h = np.array(sorted(serie)); y = np.array([serie[k] for k in h])
    w = np.radians(list(ONDES.values()))
    X = np.column_stack([np.ones(len(h))] + [f(wi * h) for wi in w for f in (np.cos, np.sin)])
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    res = y - X @ coef
    print(f"  analyse harmonique : {len(h)} heures, écart-type résiduel {res.std():.2f} m")
    return [float(c) for c in coef]


def predicteur(coef):
    import numpy as np
    w = np.radians(list(ONDES.values()))
    def predire(hh):
        hh = np.array(hh, dtype=float)
        return coef[0] + sum(coef[1 + 2*i] * np.cos(wi * hh) + coef[2 + 2*i] * np.sin(wi * hh) for i, wi in enumerate(w))
    return predire


def prolonger(id_, d):
    """Ajoute les jours 5 à 7 au spot d, calés sur la prévision Shom des 4 premiers jours."""
    if not d.get("maregraphe") or not d["hauteur"]: return
    # constantes harmoniques recalculées une fois par semaine (évite de retélécharger 6 mois de mesures toutes les 3 h)
    try: cache = json.load(open("data/harmo.json"))
    except Exception: cache = {}
    c = cache.get(id_)
    if not c or datetime.now(timezone.utc).timestamp() - c["t"] > 7 * 86400:
        serie = mesures(d["maregraphe"])
        if len(serie) < 24 * 60:
            print("  pas assez de mesures pour", id_); return
        c = cache[id_] = {"t": datetime.now(timezone.utc).timestamp(), "coef": analyse(serie)}
        os.makedirs("data", exist_ok=True); json.dump(cache, open("data/harmo.json", "w"))
    predire = predicteur(c["coef"])
    cle = lambda hh: datetime.fromtimestamp(hh * 3600, timezone.utc).astimezone(PARIS).strftime("%Y-%m-%dT%H:00")
    debut = int(datetime.now(timezone.utc).timestamp() // 3600) - 24
    heures = list(range(debut, debut + 24 * 33))            # environ un mois
    pred = dict(zip(map(cle, heures), predire(heures)))
    commun = [k for k in d["hauteur"] if k in pred]
    if len(commun) < 24: return
    # écart moyen prévision Shom – marée astronomique du marégraphe (vient surtout de la conversion au zéro des cartes)
    d["calage"] = round(sum(d["hauteur"][k] - pred[k] for k in commun) / len(commun), 2)
    dernier = max(d["hauteur"])
    d["astro"] = []
    for k, v in pred.items():
        if k > dernier:   # au-delà de la prévision Shom : marée astronomique, au zéro des cartes du marégraphe (non recalée)
            d["hauteur"][k] = round(float(v), 2); d["astro"].append(k)
    print(f"  {id_} prolongé de {len(d['astro'])} heures (écart Shom - marégraphe {d['calage']:+.2f} m)")


def main():
    out = {"source": "Shom – océanogramme data.shom.fr (modèle TOLOSA, Shom et Météo-France)",
           "genere": datetime.now(timezone.utc).isoformat(timespec="minutes"), "spots": {}}
    for id_, nom, la, lo, mg in SPOTS:
        for la2, lo2 in [(round(la + a, 3), round(lo + b, 3)) for a, b in DECALAGES] + REPLIS.get(id_, []):
            try:
                d = spot(la2, lo2); d["maregraphe"] = mg
                print(id_, la2, lo2, len(d["hauteur"]), "heures")
                if d["hauteur"]:
                    try: prolonger(id_, d)
                    except Exception as e: print("  prolongation impossible :", e)
                    out["spots"][id_] = {"nom": nom, "lat": la2, "lon": lo2, **d}
                    break
            except Exception as e:
                print("échec", id_, la2, lo2, e)
    if not out["spots"]:
        raise SystemExit("Aucune hauteur d'eau récupérée.")
    os.makedirs("data", exist_ok=True)
    with open("data/niveaux.json", "w") as f:
        json.dump(out, f, separators=(",", ":"))


if __name__ == "__main__":
    main()
