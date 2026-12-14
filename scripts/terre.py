"""Télécharge les polygones de terre de la limite terre-mer officielle (Shom/IGN) sur la Bretagne, en Lambert-93.
Usage : terre.py sortie.geojson"""
import json, sys, urllib.request
U = ("https://services.data.shom.fr/INSPIRE/wfs?service=WFS&version=2.0.0&request=GetFeature"
     "&typeNames=LIMTM_2154_WFS:limite_terre_mer_france_metropolitaine_polygones&outputFormat=application/json"
     "&bbox=60000,6640000,400000,6930000,urn:ogc:def:crs:EPSG::2154&count=1000&startIndex={}")
feats, i = [], 0
while True:
    req = urllib.request.Request(U.format(i), headers={"User-Agent": "ar-mor-perso/1.0"})
    lot = json.load(urllib.request.urlopen(req, timeout=300)).get("features", [])
    feats += lot; i += len(lot); print("  limite terre-mer :", i, "polygones", flush=True)
    if len(lot) < 1000: break
json.dump({"type": "FeatureCollection", "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::2154"}},
           "features": feats}, open(sys.argv[1], "w"))
