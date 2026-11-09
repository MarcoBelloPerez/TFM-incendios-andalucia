"""Procesado de las capas geográficas.

1. Perímetros REDIAM 1975-2025 -> una sola capa (EPSG:25830) con año y superficie (ha).
2. Focos FIRMS (MODIS + VIIRS) -> tabla única filtrada a Andalucía, confianza normalizada.
3. MDT 200 m -> rásteres de pendiente (%) y orientación (grados).
4. Variables de terreno (altitud, pendiente, orientación) en el punto de inicio de cada incendio EGIF.
5. Unión espacial EGIF <-> perímetro REDIAM (mismo año, a < 2 km) para enlazar el parte con su forma.

Salidas en data/processed/
"""
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import rasterio
from shapely.geometry import box

ROOT = Path(__file__).resolve().parents[2]
RAW, OUT = ROOT / "data" / "raw", ROOT / "data" / "processed"
CRS = 25830
PROV_AND = ["ALMERIA", "CADIZ", "CORDOBA", "GRANADA", "HUELVA", "JAEN", "MALAGA", "SEVILLA"]


def perimetros():
    f = RAW / "incendios" / "rediam_perimetros" / "incendios_historicos.gpkg"
    if not f.exists():  # en el repositorio se guarda comprimido (límite de 100 MB de GitHub)
        f = f"/vsizip/{f.with_suffix('.gpkg.zip').as_posix()}/incendios_historicos.gpkg"
    capas = [c for c, _ in pyogrio.list_layers(f) if c.startswith("incendios_") and c[10:].isdigit()]
    partes = []
    for c in capas:
        g = gpd.read_file(f, layer=c).to_crs(CRS)
        g.columns = [x.lower() for x in g.columns]
        g["anio"] = int(c[10:])
        partes.append(g)
    g = pd.concat(partes, ignore_index=True)
    g = gpd.GeoDataFrame(g, geometry="geometry", crs=CRS)
    g["geometry"] = g.geometry.make_valid()
    g = g[~g.geometry.is_empty & g.geometry.notna()]
    g["sup_ha"] = g.geometry.area / 1e4
    g = g[g.sup_ha > 0.01]
    cols = [c for c in ("anio", "fecha", "fecha_inic", "provincia", "municipio", "sensor_ref",
                        "resolucion", "comentario", "sup_ha", "geometry") if c in g.columns]
    g = g[cols].reset_index(drop=True)
    g.insert(0, "id_perimetro", np.arange(len(g)))
    g.to_file(OUT / "rediam_perimetros_1975_2025.gpkg", driver="GPKG")
    print("perimetros", len(g), g.anio.min(), g.anio.max())
    return g


def firms():
    fr = []
    for sensor in ("modis", "viirs-snpp"):
        f = RAW / "incendios" / "firms" / f"firms_{sensor}_andalucia.csv"
        d = pd.read_csv(f)
        d["sensor"] = sensor
        if sensor == "modis":
            d["confianza"] = pd.cut(d.confidence, [-1, 30, 80, 101], labels=["baja", "nominal", "alta"])
        else:
            d["confianza"] = d.confidence.map({"l": "baja", "n": "nominal", "h": "alta"})
        fr.append(d)
    d = pd.concat(fr, ignore_index=True)
    d["fecha_hora_utc"] = pd.to_datetime(d.acq_date + " " + d.acq_time.astype(str).str.zfill(4),
                                         format="%Y-%m-%d %H%M")
    g = gpd.GeoDataFrame(d, geometry=gpd.points_from_xy(d.longitude, d.latitude), crs=4326)
    # recorte exacto a Andalucía usando la envolvente de los perímetros + provincias del EGIF
    and_poly = gpd.read_file(OUT / "rediam_perimetros_1975_2025.gpkg").to_crs(4326).total_bounds
    g = g.cx[and_poly[0] - .2: and_poly[2] + .2, and_poly[1] - .2: and_poly[3] + .2]
    # type: 0 vegetación presunta, 1 volcán, 2 fuente estática (industria), 3 offshore
    if "type" in g.columns:
        g = g[g["type"].isin([0])]
    keep = ["fecha_hora_utc", "latitude", "longitude", "sensor", "satellite", "confianza",
            "frp", "brightness", "bright_t31", "bright_ti4", "bright_ti5", "daynight", "scan", "track"]
    g = g[[c for c in keep if c in g.columns]].rename(columns={"latitude": "latitud", "longitude": "longitud"})
    g.to_parquet(OUT / "firms_focos_andalucia.parquet", index=False)
    print("firms", len(g), g.fecha_hora_utc.min(), g.fecha_hora_utc.max())


def terreno():
    src = RAW / "terreno" / "mdt200_andalucia_25830.tif"
    with rasterio.open(src) as r:
        z = r.read(1).astype("float32")
        nod = r.nodata
        prof = r.profile
        res = r.res[0]
    if nod is not None:
        z[z == nod] = np.nan
    z[z < -100] = np.nan
    dzdy, dzdx = np.gradient(z, res)
    pend = np.sqrt(dzdx ** 2 + dzdy ** 2) * 100
    orient = (np.degrees(np.arctan2(-dzdx, dzdy)) + 360) % 360   # 0 = norte, sentido horario
    prof.update(dtype="float32", nodata=np.nan, compress="deflate")
    for nombre, arr in (("mdt200_altitud_m", z), ("mdt200_pendiente_pct", pend),
                        ("mdt200_orientacion_grados", orient)):
        with rasterio.open(OUT / f"{nombre}.tif", "w", **prof) as w:
            w.write(arr.astype("float32"), 1)
    print("terreno", z.shape)


def egif_enriquecer():
    d = pd.read_parquet(OUT / "egif_incendios.parquet")
    g = gpd.GeoDataFrame(d, geometry=gpd.points_from_xy(d.longitud, d.latitud), crs=4326).to_crs(CRS)
    xy = [(p.x, p.y) for p in g.geometry]
    for nombre, col in (("mdt200_altitud_m", "altitud_m"), ("mdt200_pendiente_pct", "pendiente_pct"),
                        ("mdt200_orientacion_grados", "orientacion_grados")):
        with rasterio.open(OUT / f"{nombre}.tif") as r:
            d[col] = [v[0] for v in r.sample(xy)]
    d.loc[~d.coordenadas_validas, ["pendiente_pct", "orientacion_grados"]] = np.nan

    # enlace con perímetro REDIAM: mismo año, perímetro más cercano a <= 2 km
    per = gpd.read_file(OUT / "rediam_perimetros_1975_2025.gpkg")[["id_perimetro", "anio", "sup_ha", "geometry"]]
    g = g[g.coordenadas_validas & g.es_incendio][["numeroparte", "anio", "geometry"]]
    m = gpd.sjoin_nearest(g, per, how="left", max_distance=2000, distance_col="dist_perimetro_m")
    m = m[m.anio_left == m.anio_right].sort_values("dist_perimetro_m").drop_duplicates("numeroparte")
    d = d.merge(m[["numeroparte", "id_perimetro", "sup_ha", "dist_perimetro_m"]]
                .rename(columns={"sup_ha": "sup_perimetro_ha"}), on="numeroparte", how="left")
    d.to_parquet(OUT / "egif_incendios.parquet", index=False)
    d.to_csv(OUT / "egif_incendios.csv", index=False, encoding="utf-8-sig")
    print("egif enriquecido", d.shape, "con perímetro:", d.id_perimetro.notna().sum())


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    perimetros()
    firms()
    terreno()
    egif_enriquecer()
