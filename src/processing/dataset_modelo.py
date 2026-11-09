"""Construye la tabla analítica para el modelo predictivo de superficie final.

Une: EGIF limpio + meteo ERA5 + recursos INFOCA del año.
Filtro: incendios >= 1 ha con coordenada real del punto de inicio (≈ 2000-2023).

Salida: data/processed/dataset_modelo.{parquet,csv}
Relanzar cuando termine src/download/meteo_era5_openmeteo.py para completar la meteo.
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
P = ROOT / "data" / "processed"
ERA5 = ROOT / "data" / "raw" / "meteo" / "era5_incendios.csv"

if __name__ == "__main__":
    d = pd.read_parquet(P / "egif_incendios.parquet")
    d = d[d.es_incendio & d.coordenadas_validas].copy()
    if ERA5.exists():
        e = pd.read_csv(ERA5).drop_duplicates("numeroparte")
        e.to_csv(P / "era5_incendios.csv", index=False)
        d = d.merge(e, on="numeroparte", how="left")
    rec = pd.read_csv(P / "infoca_recursos_anuales.csv")[
        ["anio", "personal_total_aprox", "aeronaves_total", "aeronaves_junta", "autobombas",
         "presupuesto_total_meur"]].add_prefix("infoca_").rename(columns={"infoca_anio": "anio"})
    d = d.merge(rec, on="anio", how="left")
    # variables derivadas útiles
    d["log_sup_forestal"] = np.log1p(d.sup_forestal_ha)
    d["clase_tamano"] = pd.cut(d.sup_forestal_ha, [1, 10, 100, 500, np.inf], right=False,
                               labels=["1-10 ha", "10-100 ha", "100-500 ha", ">=500 ha"])
    d["temporada_alto_riesgo"] = d.mes.between(6, 10)      # 1 jun - 15 oct (época de peligro alto)
    d.to_parquet(P / "dataset_modelo.parquet", index=False)
    d.to_csv(P / "dataset_modelo.csv", index=False, encoding="utf-8-sig")
    cob = d.filter(like="era5_temp_c").notna().mean().iloc[0] if "era5_temp_c" in d else 0
    print(d.shape, f"cobertura ERA5: {cob:.0%}")
    print(d.clase_tamano.value_counts().sort_index())
