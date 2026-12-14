"""Efface la terre d'un MNT : tout ce qui est à l'intérieur de la limite terre-mer officielle (Shom/IGN, laisse des
plus hautes mers astronomiques) devient « vide ». Les MNT côtiers interpolent parfois la terre en valeurs basses, qui
apparaissaient comme de l'estran (routes, pointes, phare de Port-Navalo).
Usage : masque_terre.py mnt.tif terre.gpkg"""
import sys
import numpy as np
from osgeo import gdal

gdal.UseExceptions()
src, terre = sys.argv[1], sys.argv[2]
ds = gdal.Open(src, gdal.GA_Update); b = ds.GetRasterBand(1); gt = ds.GetGeoTransform()
W, H = ds.RasterXSize, ds.RasterYSize
m = gdal.GetDriverByName("MEM").Create("", W, H, 1, gdal.GDT_Byte); m.SetGeoTransform(gt); m.SetProjection(ds.GetProjection())
gdal.Rasterize(m, terre, burnValues=[1], allTouched=False)
terre_m = m.GetRasterBand(1).ReadAsArray().astype(bool)
nd = b.GetNoDataValue()
if nd is None: nd = -99999.0; b.SetNoDataValue(nd)
for y0 in range(0, H, 2048):
    h = min(2048, H - y0); z = b.ReadAsArray(0, y0, W, h); t = terre_m[y0:y0 + h]
    z[t] = nd; b.WriteArray(z, 0, y0)
ds = None
# contrôle : ces points doivent être en terre (1) ou en mer (0)
for nom, la, lo, att in [("pointe de Kerpenhir", 47.5560, -2.9300, 1), ("phare de Port-Navalo", 47.5480, -2.9180, 1),
                         ("chenal du Crouesty", 47.5418, -2.9035, 0), ("goulet du golfe", 47.5520, -2.9120, 0)]:
    c, l = int((lo - gt[0]) / gt[1]), int((la - gt[3]) / gt[5])
    if 0 <= l < H and 0 <= c < W: print(f"  {nom} : {'terre' if terre_m[l, c] else 'mer'} (attendu {'terre' if att else 'mer'})")
print("terre masquée :", int(terre_m.sum()), "mailles sur", W * H)
