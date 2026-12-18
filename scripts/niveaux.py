import unicodedata
"""Hauteurs d'eau prévues par le Shom (modèle TOLOSA, océanogramme gratuit de data.shom.fr),
ramenées au zéro des cartes, pour la page Météo nav. Écrit data/niveaux.json."""
import json, os, urllib.request, math
from datetime import timedelta
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")
ENTETES = {"User-Agent": "meteo-nav-perso/1.0 (github.com/ar-mor-nav/ar-mor-nav.github.io)"}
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
                h = int((t.timestamp() + 1800) // 3600)   # moyenne centrée sur l'heure pile (sinon décalage de 30 min)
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
    d["_predire"] = predire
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


# ---------- Ports secondaires : liste officielle des ports de marée du Shom (Saint-Malo -> La Rochelle) ----------
def dans_zone(la, lo):
    return 45.5 <= la <= 48.95 and -5.2 <= lo <= -0.9 and not (la > 48.5 and lo > -1.8)   # sans la Normandie


def ports_shom():
    u = ("https://services.data.shom.fr/INSPIRE/wfs?service=WFS&version=2.0.0&request=GetFeature"
         "&typeNames=SPM_PORTS_WFS:liste_ports_spm_h2m&outputFormat=application/json")
    out = []
    for f in json.loads(get(u))["features"]:
        p = f["properties"]
        if p.get("pays") == "France" and p.get("lat") and dans_zone(p["lat"], p["lon"]):
            out.append((p["cst"], p["toponyme"], float(p["lat"]), float(p["lon"])))
    return out


NOMS = {"herbaudiere": "L'Herbaudière (Noirmoutier)", "les-sables-d-olonne": "Les Sables-d'Olonne",
        "la-rochelle-pallice": "La Rochelle-La Pallice", "saint-nazaire": "Saint-Nazaire", "ile-d-aix": "Île d'Aix"}


def simple(t):
    t = unicodedata.normalize("NFD", t.lower())
    return "".join(c for c in t if c.isalnum())


def maregraphes_sud():
    """Marégraphes Shom (réseau RONIM, en service) au sud de la Vilaine, jusqu'à La Rochelle."""
    out = []
    try:
        j = json.loads(get("https://services.data.shom.fr/maregraphie/service/tidegauges"))
        L = j if isinstance(j, list) else (j.get("features") or j.get("data") or list(j.values())[0])
        for x in L:
            x = x.get("properties", x)
            la, lo = float(x["latitude"]), float(x["longitude"])
            if x.get("reseau") == "RONIM" and x.get("state") == "OK" and 45.5 <= la <= 47.45 and -3.0 <= lo <= -0.9:
                id_ = x["name"].lower().replace("_", "-")
                out.append((id_, NOMS.get(id_, x["name"].replace("_", " ").title()), la, lo, int(x["shom_id"])))
    except Exception as e:
        print("liste des marégraphes indisponible :", e)
    return out


def heure_utc(cle):
    return int(datetime.strptime(cle, "%Y-%m-%dT%H:%M").replace(tzinfo=PARIS).timestamp() // 3600)


def transferer(d, ref):
    """Marée astronomique d'un port secondaire : décalage horaire et rapport d'amplitude par rapport au port de
    référence (méthode des concordances), ajustés sur les 4 jours de prévision Shom du port."""
    import numpy as np
    cles = sorted(d["hauteur"]); H = np.array([heure_utc(k) for k in cles], float); y = np.array([d["hauteur"][k] for k in cles])
    best = None
    for lag in range(-180, 181, 5):
        x = ref(H - lag / 60); A = np.column_stack([np.ones_like(x), x]); c, *_ = np.linalg.lstsq(A, y, rcond=None)
        r = float(np.sqrt(np.mean((A @ c - y) ** 2)))
        if best is None or r < best[0]: best = (r, lag, c)
    r, lag, (a, b) = best
    debut = int(H[0]); fin = int(datetime.now(timezone.utc).timestamp() // 3600) + 24 * 32
    dernier = int(H[-1])
    hh = np.arange(dernier + 1, fin); v = a + b * ref(hh - lag / 60)
    d["astro"] = []
    for h, val in zip(hh, v):
        k = datetime.fromtimestamp(int(h) * 3600, timezone.utc).astimezone(PARIS).strftime("%Y-%m-%dT%H:00")
        d["hauteur"][k] = round(float(val), 2); d["astro"].append(k)
    d["concordance"] = {"decalage_min": lag, "rapport": round(float(b), 3), "ecart_m": round(r, 2)}
    return r


def compacter(nom, la, lo, d):
    """Format compact : tableaux horaires en centimètres à partir d'une heure UTC."""
    hs = {heure_utc(k): v for k, v in d["hauteur"].items()}; ss = {heure_utc(k): v for k, v in d.get("surcote", {}).items()}
    h0, h1 = min(hs), max(hs)
    astro0 = min((heure_utc(k) for k in d.get("astro", [])), default=None)
    return {"nom": nom, "lat": la, "lon": lo, "maregraphe": d.get("maregraphe"), "calage": d.get("calage"), "incertitude": d.get("incertitude"),
            "concordance": d.get("concordance"), "h0": h0, "h": [round(hs[h] * 100) if h in hs else None for h in range(h0, h1 + 1)],
            "s": [round(ss[h] * 100) if h in ss else None for h in range(h0, h1 + 1) if h <= max(ss, default=h0)],
            "astro": None if astro0 is None else astro0 - h0}


def calculer(la, lo, essais):
    for la2, lo2 in [(round(la + a, 3), round(lo + b, 3)) for a, b in DECALAGES] + essais:
        try:
            d = spot(la2, lo2)
            if d["hauteur"]: return la2, lo2, d
        except Exception as e:
            print("  échec", la2, lo2, e)
    return None


def main():
    os.makedirs("data/marees", exist_ok=True)
    index, refs = [], {}
    # 1) ports équipés d'un marégraphe : prévision Shom + marée astronomique du marégraphe
    for id_, nom, la, lo, mg in SPOTS + maregraphes_sud():
        if any(abs(la - r[1]) < 0.01 and abs(lo - r[2]) < 0.015 for r in refs.values()): continue
        res = calculer(la, lo, REPLIS.get(id_, []))
        if not res: print("aucune donnée pour", id_); continue
        la2, lo2, d = res; d["maregraphe"] = mg
        try: prolonger(id_, d)
        except Exception as e: print("  prolongation impossible :", id_, e)
        if d.get("_predire"): refs[id_] = (d.pop("_predire"), la2, lo2)
        json.dump(compacter(nom, la2, lo2, d), open(f"data/marees/{id_}.json", "w"), separators=(",", ":"))
        index.append({"id": id_, "nom": nom, "lat": la2, "lon": lo2, "maregraphe": mg})
        print(id_, len(d["hauteur"]), "heures")
    # 2) ports secondaires officiels du Shom : prévision Shom à leur position + concordance avec le marégraphe le plus proche
    for cst, nom, la, lo in ports_shom():
        id_ = cst.lower().replace("_", "-")
        if any(abs(la - p["lat"]) < 0.012 and abs(lo - p["lon"]) < 0.018 or simple(nom) == simple(p["nom"]) for p in index): continue
        res = calculer(la, lo, [])
        # port qui assèche (bassin, fond de ria) : le modèle y donne une hauteur quasi constante → point d'eau le plus proche
        amp = lambda r: (max(r[2]["hauteur"].values()) - min(r[2]["hauteur"].values())) if r and r[2].get("hauteur") else 0
        if amp(res) < 1.0:
            for k in (1, 2, 3):
                essais = [calculer(la + dy * .01 * k, lo + dx * .015 * k, []) for dy, dx in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1))]
                essais = [e for e in essais if amp(e) >= 1.0]
                if essais: res = max(essais, key=amp); print("  point d'eau voisin utilisé pour", nom); break
        if not res or amp(res) < 1.0: print("aucune donnée exploitable pour", nom); continue
        la2, lo2, d = res
        ref_id = min(refs, key=lambda k: (refs[k][1] - la) ** 2 + ((refs[k][2] - lo) * .68) ** 2) if refs else None
        try:
            if ref_id:
                transferer(d, refs[ref_id][0]); d["ref"] = ref_id
                if not 0.4 <= d["concordance"]["rapport"] <= 2.5:      # concordance absurde : on garde seulement les 4 jours Shom
                    print("  concordance rejetée :", nom, d["concordance"])
                    for k in d.pop("astro", []): d["hauteur"].pop(k, None)
                    d.pop("concordance"); d["ref"] = None
        except Exception as e: print("  concordance impossible :", nom, e)
        json.dump(compacter(nom, la, lo, d), open(f"data/marees/{id_}.json", "w"), separators=(",", ":"))
        index.append({"id": id_, "nom": nom, "lat": la, "lon": lo, "ref": ref_id})
        print(nom, "->", ref_id, d.get("concordance"))
    if not index: raise SystemExit("Aucune hauteur d'eau récupérée.")
    json.dump({"source": "Shom – océanogramme data.shom.fr (modèle TOLOSA) ; marée astronomique calculée à partir des marégraphes Shom",
               "genere": datetime.now(timezone.utc).isoformat(timespec="minutes"), "ports": index},
              open("data/marees/index.json", "w"), ensure_ascii=False, separators=(",", ":"))
    print(len(index), "ports")


if __name__ == "__main__":
    main()
