#!/usr/bin/env bash
# Tuiles « fonds marins » façon carte marine, de Royan à Saint-Malo (référence : plus basses mers astronomiques).
#  - MNT Shom de façade Atlantique (≈100 m) partout, zooms 8 à 14
#  - MNT côtiers Shom par-dessus : 20 m (golfe normand-breton, Morbihan, pertuis charentais, estuaire de la Gironde), 5 m (île de Ré)
# Résultat : tiles/fonds/{z}/{x}/{y}.png ; grilles de sondes : data/sondes-*.bin + data/sondes.json
set -euo pipefail
UA="ar-mor-perso/1.0 (github.com/ar-mor-nav/ar-mor-nav.github.io)"
BASE="https://services.data.shom.fr/INSPIRE/telechargement/prepackageGroup"
T=$(mktemp -d); mkdir -p "$T/tuiles"
BBOX="-5.30 49.05 -0.90 45.50"        # ouest nord est sud
trouver() { for f in $(find "$1" -type f \( -iname '*.tif' -o -iname '*.asc' -o -iname '*.grd' -o -iname '*.bag' -o -iname '*.nc' -o -iname 'hdr.adf' -o -iname '*.glz' \) | sort); do
  if gdalinfo "$f" > /dev/null 2>&1; then echo "$f"; return; fi; done; }
fabriquer() {  # nom url resolution_lissee sigma zmax recadrer(oui/non)
  local nom=$1 url=$2 res=$3 sigma=$4 zmax=$5 recadrer=${6:-non} d="$T/$1"
  mkdir -p "$d"; echo "== $nom"; curl -fsSL -A "$UA" -o "$d/mnt.7z" "$url"; 7z x -y -o"$d/x" "$d/mnt.7z" > /dev/null; rm "$d/mnt.7z"
  local r; r=$(trouver "$d/x"); echo "raster : $r"; gdalinfo "$r" | grep -E "Size is|Pixel Size|Origin" || true
  if [ "$recadrer" = oui ]; then
    gdal_translate -q -projwin $BBOX -a_srs EPSG:4326 -co TILED=YES -co COMPRESS=DEFLATE -co BIGTIFF=YES "$r" "$d/coupe.tif"
  else
    if gdalsrsinfo -o wkt "$r" 2>/dev/null | grep -q "PROJCRS\|PROJCS"; then   # MNT en Lambert-93 : reprojeté
      gdalwarp -q -t_srs EPSG:4326 -r bilinear -co TILED=YES -co COMPRESS=DEFLATE "$r" "$d/coupe.tif"
    else gdal_translate -q -a_srs EPSG:4326 -co TILED=YES -co COMPRESS=DEFLATE "$r" "$d/coupe.tif"; fi
  fi
  rm -rf "$d/x"
  # sondes : sur une copie sans la terre (le lissage garde le MNT complet, sinon le trait de côte suivrait les mailles de 20 m en escalier)
  if [ -f "$TERRE" ]; then cp "$d/coupe.tif" "$d/sondes.tif"; python3 scripts/masque_terre.py "$d/sondes.tif" "$TERRE"; else ln -s coupe.tif "$d/sondes.tif"; fi
  python3 scripts/sondes.py "$d/sondes.tif" "$nom"; rm -f "$d/sondes.tif"
  python3 scripts/lisser.py "$d/coupe.tif" "$d/flou.tif" "$sigma"
  gdalwarp -q -overwrite -t_srs EPSG:4326 -tr $res $res -r cubicspline -srcnodata -99999 -dstnodata -99999 \
    -co TILED=YES -co COMPRESS=DEFLATE -co PREDICTOR=3 -co BIGTIFF=YES -wm 1500 "$d/flou.tif" "$d/lisse.tif"
  rm -f "$d/flou.tif" "$d/coupe.tif"
  [ -f "$TERRE" ] && python3 scripts/masque_terre.py "$d/lisse.tif" "$TERRE"     # trait de côte net à la résolution finale
  python3 scripts/couleur_fonds.py "$d/lisse.tif" "$d/couleur.tif"; rm -f "$d/lisse.tif"
  gdal2tiles.py --xyz -z 8-$zmax -w none -r average --exclude --processes=4 "$d/couleur.tif" "$T/tuiles/$nom" > /dev/null
  rm -f "$d/couleur.tif"; du -sh "$T/tuiles/$nom"
}
# Limite terre-mer officielle (Shom/IGN) : polygones de terre, pour effacer la terre des MNT
TERRE="$T/terre.gpkg"
python3 scripts/terre.py "$T/terre.geojson" && ogr2ogr -f GPKG "$TERRE" "$T/terre.geojson" -nln terre -s_srs EPSG:2154 -t_srs EPSG:4326 -nlt MULTIPOLYGON -makevalid \
  && ogrinfo -so "$TERRE" terre | grep -E "Feature Count|Extent" || { echo "limite terre-mer indisponible"; rm -f "$TERRE"; }
rm -f "$T/terre.geojson"
rm -f data/sondes-*.bin data/sondes.bin; echo '[]' > data/sondes.json
fabriquer facade "$BASE/MNT_ATL100m_HOMONIM_PBMA_4326_PACK_DL/prepackage/MNT_FACADE_ATLANTIQUE_HOMONIM_PBMA/file/MNT_FACADE_ATLANTIQUE_HOMONIM_PBMA.7z" 0.00013 2.5 14 oui
fabriquer gnb "$BASE/MNT_COTIER_GNB_PAPI_SM_20m_PACK_DL/prepackage/MNT_COTIER_GOLFE_NORMAND_BRETON_PAPI_PBMA/file/MNT_COTIER_GOLFE_NORMAND_BRETON_PAPI_PBMA.7z" 0.000025 0.9 16
paquet() {  # URL du prépaquet « PBMA » (zéro = plus basses mers) d'un groupe Shom
  local n; n=$(curl -fsSL -A "$UA" "$BASE/$1" | python3 -c "import json,sys;print([p['prepackageName'] for p in json.load(sys.stdin)['prepackageResources'] if 'PBMA' in p['prepackageName']][0])")
  echo "$BASE/$1/prepackage/$n/file/$n.7z"; }
fabriquer morbihan "$BASE/MNT_COTIER_MORBIHAN_TANDEM_20m_PBMA_4326_PACK_DL/prepackage/MNT_COTIER_MORBIHAN_TANDEM_PBMA/file/MNT_COTIER_MORBIHAN_TANDEM_PBMA.7z" 0.000025 0.9 16
fabriquer pertuis "$(paquet MNT_COTIER_PERTUIS_HOMONIM_20m_PBMA_4326_PACK_DL)" 0.000025 0.9 16 || echo "pertuis indisponible"
fabriquer gironde "$(paquet MNT_COTIER_GIRONDE_AVAL_20m_PACK_DL)" 0.000025 0.9 16 || echo "gironde indisponible"
fabriquer re "$(paquet MNT_COTIER_ILE_DE_RE_5m_PBMA_PACK_DL)" 0.000025 1.5 16 || echo "ile de re indisponible"
# tiles/fonds : zooms 8-14 partout ; tiles/fonds20 : zooms 15-16 des zones précises (20 m) seulement
mkdir -p "$T/tout"; python3 scripts/fusion_tuiles.py "$T/tout" $(for z in facade gnb morbihan pertuis gironde re; do [ -d "$T/tuiles/$z" ] && echo "$T/tuiles/$z"; done)
rm -rf tiles/fonds tiles/fonds20; mkdir -p tiles/fonds tiles/fonds20
for z in $(ls "$T/tout"); do if [ "$z" -le 14 ]; then mv "$T/tout/$z" tiles/fonds/; else mv "$T/tout/$z" tiles/fonds20/; fi; done
du -sh tiles/fonds tiles/fonds20; find tiles -name '*.png' | wc -l; ls -la data/sondes*
