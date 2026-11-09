"""Meteorología de reanálisis (ERA5 / ERA5-Land vía Open-Meteo, sin clave) en el punto y
la hora de detección de cada incendio EGIF (>= 1 ha, coordenadas del parte).

Complementa la meteo anotada en el parte (incompleta) con una fuente homogénea:
temperatura, humedad, punto de rocío, viento (velocidad, dirección, rachas), déficit de
presión de vapor, humedad del suelo y precipitación de los 14 días previos.

Cache incremental: data/raw/meteo/era5_incendios.csv (se puede relanzar y continúa).
Límite gratuito Open-Meteo: ~10.000 llamadas/día -> el script respeta pausas.
"""
import time
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "data" / "processed" / "egif_incendios.parquet"
OUT = ROOT / "data" / "raw" / "meteo" / "era5_incendios.csv"
URL = "https://archive-api.open-meteo.com/v1/archive"
HOURLY = ["temperature_2m", "relative_humidity_2m", "dew_point_2m", "wind_speed_10m",
          "wind_direction_10m", "wind_gusts_10m", "vapour_pressure_deficit",
          "soil_moisture_0_to_7cm", "precipitation"]


def una(row):
    fecha = row.fecha_deteccion
    ini = (fecha - pd.Timedelta(days=14)).strftime("%Y-%m-%d")
    params = dict(latitude=round(row.latitud, 4), longitude=round(row.longitud, 4),
                  start_date=ini, end_date=fecha.strftime("%Y-%m-%d"),
                  hourly=",".join(HOURLY), timezone="Europe/Madrid", wind_speed_unit="kmh")
    for intento in range(5):
        r = requests.get(URL, params=params, timeout=120)
        if r.status_code == 429:
            time.sleep(60 * (intento + 1))
            continue
        r.raise_for_status()
        break
    h = pd.DataFrame(r.json()["hourly"])
    h["time"] = pd.to_datetime(h.time)
    t0 = fecha.floor("h")
    act = h[h.time == t0]
    if act.empty:
        return None
    a = act.iloc[0]
    previo = h[h.time < t0]
    dia = h[h.time.dt.date == t0.date()]
    return dict(numeroparte=row.numeroparte,
                era5_temp_c=a.temperature_2m, era5_hum_rel_pct=a.relative_humidity_2m,
                era5_punto_rocio_c=a.dew_point_2m, era5_viento_kmh=a.wind_speed_10m,
                era5_viento_dir_grados=a.wind_direction_10m, era5_racha_kmh=a.wind_gusts_10m,
                era5_vpd_kpa=a.vapour_pressure_deficit, era5_humedad_suelo=a.soil_moisture_0_to_7cm,
                era5_temp_max_dia_c=dia.temperature_2m.max(), era5_hum_min_dia_pct=dia.relative_humidity_2m.min(),
                era5_racha_max_dia_kmh=dia.wind_gusts_10m.max(),
                era5_precip_7d_mm=previo[previo.time >= t0 - pd.Timedelta(days=7)].precipitation.sum(),
                era5_precip_14d_mm=previo.precipitation.sum())


if __name__ == "__main__":
    d = pd.read_parquet(SRC)
    d = d[d.es_incendio & d.coordenadas_validas & d.fecha_deteccion.notna()]
    hechos = set(pd.read_csv(OUT).numeroparte) if OUT.exists() else set()
    pend = d[~d.numeroparte.isin(hechos)]
    print(f"{len(d)} incendios, {len(pend)} pendientes")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    buf = []
    for i, row in enumerate(pend.itertuples(), 1):
        try:
            res = una(row)
            if res:
                buf.append(res)
        except Exception as e:
            print("  error", row.numeroparte, e)
        time.sleep(0.4)
        if len(buf) >= 100 or i == len(pend):
            pd.DataFrame(buf).to_csv(OUT, mode="a", header=not OUT.exists(), index=False)
            buf = []
            print(f"  {i}/{len(pend)}")
