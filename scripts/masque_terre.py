"""Efface la terre d'un MNT : tout ce qui est à l'intérieur de la limite terre-mer officielle (Shom/IGN, laisse des
plus hautes mers astronomiques) devient « vide ». Les MNT côtiers interpolent parfois la terre en valeurs basses, qui
apparaissaient comme de l'estran (routes, pointes, phare de Port-Navalo).
Appliqué au MNT d'origine (sondes, lissage) puis à la grille fine finale (trait de côte net, sans escaliers).
Traitement par bandes : peu de mémoire même sur les grilles fines.
Usage : masque_terre.py mnt.tif terre.gpkg"""
import sys
import numpy as np
from osgeo import gdal

gdal.UseExceptions()
src, terre = sys.argv[1], sys.argv[2]
ds = gdal.Open(src, gdal.GA_Update); b = ds.GetRasterBand(1); gt = ds.GetGeoTransform()
W, H = ds.RasterXSize, ds.RasterYSize
nd = b.GetNoDataValue()
if nd is None: nd = -99999.0; b.SetNoDataValue(nd)
vec = gdal.OpenEx(terre, gdal.OF_VECTOR)
n = 0
for y0 in range(0, H, 2048):
    h = min(2048, H - y0)
    m = gdal.GetDriverByName("MEM").Create("", W, h, 1, gdal.GDT_Byte)
    m.SetGeoTransform((gt[0], gt[1], gt[2], gt[3] + y0 * gt[5], gt[4], gt[5])); m.SetProjection(ds.GetProjection())
    gdal.Rasterize(m, vec, burnValues=[1], allTouched=False)
    t = m.GetRasterBand(1).ReadAsArray().astype(bool); m = None
    if t.any():
        z = b.ReadAsArray(0, y0, W, h); z[t] = nd; b.WriteArray(z, 0, y0); n += int(t.sum())
b.FlushCache()
# contrôle : terre attendue / mer attendue
for nom, la, lo, att in [("pointe de Kerpenhir", 47.5560, -2.9300, "terre"), ("phare de Port-Navalo", 47.5480, -2.9180, "terre"),
                         ("chenal du Crouesty", 47.5418, -2.9035, "mer"), ("goulet du golfe", 47.5520, -2.9120, "mer")]:
    c, l = int((lo - gt[0]) / gt[1]), int((la - gt[3]) / gt[5])
    if 0 <= l < H and 0 <= c < W:
        v = b.ReadAsArray(c, l, 1, 1)[0, 0]; print(f"  {nom} : {'terre' if np.isclose(v, nd) else 'mer'} (attendu {att})")
ds = None
print("terre masquée :", n, "mailles sur", W * H)
