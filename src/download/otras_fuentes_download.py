"""Descarga fuentes complementarias sin clave de API:

1. NASA FIRMS: focos de calor activos (MODIS 2001-, VIIRS S-NPP 2012-) para España,
   filtrados al recuadro de Andalucía.
2. IGN (servicio WCS INSPIRE): Modelo Digital del Terreno de Andalucía (200 m, EPSG:25830).
3. Junta de Andalucía: cuadernillo y revista del Plan INFOCA 2025 (medios y efectivos).

Uso: python src/download/otras_fuentes_download.py
"""
import io
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
BBOX = dict(lon_min=-7.6, lon_max=-1.6, lat_min=35.9, lat_max=38.8)   # Andalucía (holgado)
UA = {"User-Agent": "Mozilla/5.0 (TFM incendios Andalucia)"}


def firms():
    out = RAW / "incendios" / "firms"
    out.mkdir(parents=True, exist_ok=True)
    for sensor, y0 in (("modis", 2001), ("viirs-snpp", 2012)):
        frames = []
        for y in range(y0, 2026):
            url = f"https://firms.modaps.eosdis.nasa.gov/data/country/{sensor}/{y}/{sensor}_{y}_Spain.csv"
            r = requests.get(url, headers=UA, timeout=300)
            if r.status_code != 200:
                print("  sin datos", sensor, y, r.status_code)
                continue
            df = pd.read_csv(io.StringIO(r.text))
            df = df[df.longitude.between(BBOX["lon_min"], BBOX["lon_max"])
                    & df.latitude.between(BBOX["lat_min"], BBOX["lat_max"])]
            frames.append(df)
            print(" ", sensor, y, len(df))
        pd.concat(frames).to_csv(out / f"firms_{sensor}_andalucia.csv", index=False)


def mdt():
    out = RAW / "terreno"
    out.mkdir(parents=True, exist_ok=True)
    # Andalucía en ETRS89 / UTM 30N
    x0, x1, y0, y1 = 95000, 625000, 3980000, 4295000
    url = ("https://servicios.idee.es/wcs-inspire/mdt?SERVICE=WCS&VERSION=2.0.1&REQUEST=GetCoverage"
           f"&COVERAGEID=Elevacion25830_200&SUBSET=x({x0},{x1})&SUBSET=y({y0},{y1})&FORMAT=image/tiff")
    r = requests.get(url, headers=UA, timeout=900)
    r.raise_for_status()
    (out / "mdt200_andalucia_25830.tif").write_bytes(r.content)
    print("  MDT", len(r.content), "bytes", r.headers.get("content-type"))


def infoca_2025():
    out = RAW / "recursos" / "infoca_2025"
    out.mkdir(parents=True, exist_ok=True)
    for name, url in {
        "cuadernillo_plan_infoca_2025.pdf": "https://cdn.juntadeandalucia.es/sites/default/files/inline-files/2025/05/2_cuadernillo_plan_infoca.pdf",
        "revista_infoca_2025.pdf": "https://cdn.juntadeandalucia.es/sites/default/files/inline-files/2025/05/5_revista_trofeo_infoca.pdf",
    }.items():
        r = requests.get(url, headers=UA, timeout=300)
        print(" ", name, r.status_code, len(r.content))
        if r.ok:
            (out / name).write_bytes(r.content)


if __name__ == "__main__":
    for f in (infoca_2025, mdt, firms):
        print("==", f.__name__)
        try:
            f()
        except Exception as e:  # seguir con el resto de fuentes
            print("  ERROR", e)
