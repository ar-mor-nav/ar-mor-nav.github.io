"""Télécharge les polygones de terre de la limite terre-mer officielle (Shom/IGN) sur la Bretagne, en Lambert-93.
Usage : terre.py sortie.geojson"""
import json, sys, urllib.request, urllib.error
U = ("https://services.data.shom.fr/INSPIRE/wfs?service=WFS&version=1.1.0&request=GetFeature"
     "&typeName=LIMTM_2154_WFS:limite_terre_mer_france_metropolitaine_polygones&outputFormat=json"
     "&bbox=60000,6640000,400000,6930000&maxFeatures={}&sortBy=gid&startIndex={}")
def lot(n, i):
    try: return json.load(urllib.request.urlopen(urllib.request.Request(U.format(n, i), headers={"User-Agent": "ar-mor-perso/1.0"}), timeout=600))
    except urllib.error.HTTPError as e: print("  erreur WFS :", e.code, e.read()[:400]); raise
j = lot(5000, 0); feats = j.get("features", []); total = j.get("totalFeatures") or j.get("numberMatched")
print("  limite terre-mer :", len(feats), "polygones sur", total, flush=True)
while isinstance(total, int) and len(feats) < total:
    l = lot(5000, len(feats)).get("features", [])
    if not l: break
    feats += l; print("  limite terre-mer :", len(feats), "/", total, flush=True)
json.dump({"type": "FeatureCollection", "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::2154"}},
           "features": feats}, open(sys.argv[1], "w"))
