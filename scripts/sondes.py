"""Grille de « sondes » tirée d'un MNT Shom (référence PBMA ≈ basse mer de coefficient 120).
Chaque case garde le point le MOINS profond (prudent) : blocs de 4×4 mailles pour les MNT à 20 m, maille d'origine sinon.
Usage : sondes.py mnt.tif nom  -> data/sondes-<nom>.bin (Int16, décimètres, altitude / PBMA, négatif = sous l'eau ; -32768 = vide)
et ajoute l'emprise à data/sondes.json (liste, du plus fin au plus grossier)."""
import json, sys
import numpy as np
from osgeo import gdal

gdal.UseExceptions()
src, nom = sys.argv[1], sys.argv[2]
ds = gdal.Open(src); b = ds.GetRasterBand(1)
z = b.ReadAsArray().astype("float64"); nd = b.GetNoDataValue()
z[~np.isfinite(z) | (np.abs(z) > 1e5)] = np.nan
if nd is not None: z[np.isclose(z, nd)] = np.nan
if np.nanmedian(z) > 0: z = -z              # profondeurs positives -> altitude
gt = ds.GetGeoTransform()
K = 3 if abs(gt[1]) >= 0.0005 else max(2, round(0.0005 / abs(gt[1]) * 0.75) // 1)   # cases de ~40 m pour les MNT fins (5 à 20 m), ~300 m pour la façade (100 m)
K = int(K)
H, W = (z.shape[0] // K) * K, (z.shape[1] // K) * K
with np.errstate(all="ignore"):
    haut = np.nanmax(z[:H, :W].reshape(H // K, K, W // K, K), axis=(1, 3))
# la sonde s'affiche au centre de sa case : si ce centre est à terre (masqué), pas de sonde (sinon « 9₀ » au milieu d'un village)
if K % 2: haut[np.isnan(z[K // 2:H:K, K // 2:W:K])] = np.nan
dm = np.where(np.isnan(haut), -32768, np.clip(np.round(haut * 10), -32767, 32767)).astype("<i2")
dm.tofile(f"data/sondes-{nom}.bin")
# contrôle : valeurs brutes dans le chenal d'entrée du Crouesty et du port de Saint-Malo
for nomp, la, lo in [("Crouesty chenal ext.", 47.5400, -2.9080), ("Crouesty chenal", 47.5418, -2.9035), ("Crouesty entrée", 47.5428, -2.9000), ("Saint-Malo chenal", 48.6480, -2.0300)]:
    c, l = int((lo - gt[0]) / gt[1]), int((la - gt[3]) / gt[5])
    if 0 <= l < z.shape[0] and 0 <= c < z.shape[1]:
        print(f"  {nomp} : {z[l, c]:.1f} m (voisins {np.nanmin(z[max(l-2,0):l+3, max(c-2,0):c+3]):.1f} à {np.nanmax(z[max(l-2,0):l+3, max(c-2,0):c+3]):.1f})")
liste = json.load(open("data/sondes.json"))
liste.append({"nom": nom, "fichier": f"sondes-{nom}.bin", "ouest": gt[0], "nord": gt[3], "pas_lon": gt[1] * K, "pas_lat": -gt[5] * K,
              "colonnes": int(dm.shape[1]), "lignes": int(dm.shape[0]), "unite": "decimetre", "reference": "PBMA"})
liste.sort(key=lambda g: g["pas_lon"])
json.dump(liste, open("data/sondes.json", "w"))
print(nom, dm.shape, "cases ;", int((dm != -32768).sum()), "remplies ;", dm.nbytes // 1024, "Ko")
