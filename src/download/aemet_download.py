"""Descarga AEMET OpenData: inventario de estaciones y valores climatológicos diarios
de todas las estaciones de Andalucía.

REQUIERE clave API gratuita: https://opendata.aemet.es/centrodedescargas/altaUsuario
Guardad la clave en un fichero .env en la raíz del proyecto (NO se sube a GitHub):
    AEMET_API_KEY=eyJhbGciOi...

Uso: python src/download/aemet_download.py --desde 2000 --hasta 2023
Salida: data/raw/meteo/aemet/estaciones.csv, data/raw/meteo/aemet/diarios_<año>.csv
"""
import argparse
import os
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "raw" / "meteo" / "aemet"
BASE = "https://opendata.aemet.es/opendata/api"
PROV_AND = {"ALMERIA", "CADIZ", "CORDOBA", "GRANADA", "HUELVA", "JAEN", "MALAGA", "SEVILLA"}


def clave():
    env = ROOT / ".env"
    if env.exists():
        for l in env.read_text().splitlines():
            if l.startswith("AEMET_API_KEY="):
                return l.split("=", 1)[1].strip()
    k = os.environ.get("AEMET_API_KEY")
    if not k:
        raise SystemExit("Falta AEMET_API_KEY (ver cabecera del script).")
    return k


def get(path, key):
    for intento in range(6):
        r = requests.get(f"{BASE}{path}", params={"api_key": key}, timeout=120)
        if r.status_code == 429:
            time.sleep(30 * (intento + 1)); continue
        meta = r.json()
        if meta.get("estado") == 404:
            return []
        if "datos" not in meta:
            time.sleep(10); continue
        d = requests.get(meta["datos"], timeout=300)
        d.encoding = "latin-1"
        return d.json()
    raise RuntimeError(path)


def main(desde, hasta):
    key = clave()
    OUT.mkdir(parents=True, exist_ok=True)
    est = pd.DataFrame(get("/valores/climatologicos/inventarioestaciones/todasestaciones", key))
    est = est[est.provincia.str.upper().str.normalize("NFKD").str.encode("ascii", "ignore")
              .str.decode("ascii").isin(PROV_AND)]
    est.to_csv(OUT / "estaciones.csv", index=False)
    ids = set(est.indicativo)
    print(len(ids), "estaciones en Andalucía")
    for y in range(desde, hasta + 1):
        f = OUT / f"diarios_{y}.csv"
        if f.exists():
            continue
        filas, ini = [], date(y, 1, 1)
        while ini.year == y:
            fin = min(ini + timedelta(days=14), date(y, 12, 31))
            p = (f"/valores/climatologicos/diarios/datos/fechaini/{ini}T00:00:00UTC/"
                 f"fechafin/{fin}T23:59:59UTC/todasestaciones")
            filas += [x for x in get(p, key) if x.get("indicativo") in ids]
            ini = fin + timedelta(days=1)
            time.sleep(1.5)
        pd.DataFrame(filas).to_csv(f, index=False)
        print(y, len(filas))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--desde", type=int, default=2000)
    ap.add_argument("--hasta", type=int, default=2023)
    a = ap.parse_args()
    main(a.desde, a.hasta)
