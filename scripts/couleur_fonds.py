"""Colorie un MNT (altitude par rapport aux PBMA) en tranches façon carte marine, avec un haut d'estran local :
la pleine mer de vives-eaux varie de ~5 m (Bretagne Sud) à ~12 m (Saint-Malo). Traitement par bandes (peu de mémoire).
Terre et au-delà de 20 m : transparents, le bleu du fond de plan prend le relais (pas de rupture au bord de la zone colorée).
Usage : couleur_fonds.py entree.tif sortie_rgba.tif"""
import sys
import numpy as np
from osgeo import gdal

gdal.UseExceptions()
src, dst = sys.argv[1], sys.argv[2]
PMVE = [(48.64, -2.03, 12.2), (48.65, -2.82, 11.1), (48.79, -3.05, 10.5), (48.82, -3.45, 9.4), (48.72, -3.97, 8.8),
        (48.60, -4.56, 7.6), (48.38, -4.50, 7.4), (48.36, -4.78, 6.8), (48.10, -4.33, 7.0), (48.02, -4.54, 5.6),
        (47.87, -3.91, 5.1), (47.73, -3.36, 5.3), (47.54, -2.91, 5.2), (47.64, -2.76, 4.2), (47.30, -2.52, 5.4),
        (49.20, -2.10, 11.5), (49.00, -4.50, 7.5), (47.00, -3.00, 5.0),
        (47.29, -2.51, 5.6), (47.27, -2.20, 6.4), (47.11, -2.10, 6.2), (47.02, -2.30, 5.9), (46.72, -2.35, 5.7), (46.50, -1.79, 5.8), (46.30, -1.40, 6.4), (46.16, -1.22, 6.9), (46.01, -1.17, 7.0), (45.85, -1.25, 6.6), (45.62, -1.03, 5.8), (45.59, -1.17, 5.6), (46.20, -2.20, 5.4)]
P = np.array(PMVE)
ds = gdal.Open(src); b = ds.GetRasterBand(1); gt = ds.GetGeoTransform(); nd = b.GetNoDataValue()
W, H = ds.RasterXSize, ds.RasterYSize
# sens des valeurs : échantillon
ech = b.ReadAsArray(0, 0, W, H, buf_xsize=min(W, 800), buf_ysize=min(H, 800)).astype("float32")
ok = np.isfinite(ech) & (np.abs(ech) < 1e5) & (~np.isclose(ech, nd) if nd is not None else True)
signe = -1 if np.median(ech[ok]) > 0 else 1
print("médiane", float(np.median(ech[ok])), "signe", signe)
o = gdal.GetDriverByName("GTiff").Create(dst, W, H, 4, gdal.GDT_Byte, ["TILED=YES", "COMPRESS=DEFLATE", "BIGTIFF=YES"])
o.SetGeoTransform(gt); o.SetProjection(ds.GetProjection() or 'GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,298.257223563]],PRIMEM["Greenwich",0],UNIT["degree",0.0174532925199433]]')
o.GetRasterBand(4).SetColorInterpretation(gdal.GCI_AlphaBand)
lon_g = gt[0] + (np.arange(0, W, 64) + 32) * gt[1]
TR = [(-1e9, -20, (0, 0, 0, 0)), (-20, -10, (255, 255, 255, 255)), (-10, -5, (220, 234, 246, 255)), (-5, -2, (183, 211, 236, 255)),
      (-2, 0, (140, 182, 222, 255))]
for y0 in range(0, H, 1024):
    h = min(1024, H - y0)
    z = b.ReadAsArray(0, y0, W, h).astype("float32")
    vide = ~np.isfinite(z) | (np.abs(z) > 1e5)
    if ds.RasterCount >= 2:                       # masque lissé (voir lisser.py)
        mk = ds.GetRasterBand(2).ReadAsArray(0, y0, W, h); vide |= ~(mk >= 0.5)
    if nd is not None: vide |= np.isclose(z, nd)
    z *= signe
    lat = gt[3] + (y0 + h / 2) * gt[5]
    d = np.sqrt((lat - P[:, 0]) ** 2 + ((lon_g[:, None] - P[:, 1]) * .68) ** 2) + 1e-3
    w = 1 / d ** 3; haut = np.repeat((w * P[:, 2]).sum(1) / w.sum(1), 64)[:W][None, :]
    rgba = np.zeros((4, h, W), dtype=np.uint8)
    for bas, hautb, c in TR:
        m = (z >= bas) & (z < hautb)
        for i in range(4): rgba[i][m] = c[i]
    m = (z >= 0) & (z < haut)
    for i, c in enumerate((186, 214, 168, 255)): rgba[i][m] = c
    # terre : transparente (le plan OpenStreetMap la montre déjà ; évite les rectangles jaunes aux bords des MNT)
    rgba[3][vide] = 0
    for i in range(4): o.GetRasterBand(i + 1).WriteArray(rgba[i], 0, y0)
o = None
print("colorié", src)
