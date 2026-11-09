"""Resumen histórico de la respuesta operativa (tiempos y medios) por año y provincia,
a partir de los partes EGIF. Sólo incendios >= 1 ha (los conatos sesgan los tiempos).

Salida: data/processed/respuesta_resumen_anual_provincia.csv
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "processed"

if __name__ == "__main__":
    d = pd.read_parquet(OUT / "egif_incendios.parquet")
    d = d[d.es_incendio]
    g = d.groupby(["anio", "provincia"])
    r = g.agg(n_incendios=("numeroparte", "size"),
              sup_forestal_total_ha=("sup_forestal_ha", "sum"),
              sup_forestal_mediana_ha=("sup_forestal_ha", "median"),
              n_grandes_incendios=("es_gran_incendio", "sum"),
              min_primera_llegada_mediana=("min_primera_llegada", "median"),
              min_llegada_terrestre_mediana=("min_llegada_terrestre", "median"),
              min_llegada_aereo_mediana=("min_llegada_aereo", "median"),
              min_control_mediana=("min_control", "median"),
              min_extincion_mediana=("min_extincion", "median"),
              personal_medio_por_incendio=("n_personal", "mean"),
              personal_total_movilizado=("n_personal", "sum"),
              medios_aereos_medio_por_incendio=("n_medios_aereos", "mean"),
              descargas_aereas_total=("n_descargas_aereas", "sum"),
              pct_incendios_con_medios_aereos=("n_medios_aereos", lambda s: (s > 0).mean() * 100),
              autobombas_medio_por_incendio=("n_autobombas", "mean")).round(2).reset_index()
    tot = d.groupby("anio").agg(n_incendios=("numeroparte", "size"),
                                sup_forestal_total_ha=("sup_forestal_ha", "sum"),
                                min_primera_llegada_mediana=("min_primera_llegada", "median"),
                                min_control_mediana=("min_control", "median"),
                                personal_medio_por_incendio=("n_personal", "mean"),
                                medios_aereos_medio_por_incendio=("n_medios_aereos", "mean")).round(2).reset_index()
    tot["provincia"] = "ANDALUCIA"
    r = pd.concat([r, tot], ignore_index=True).sort_values(["anio", "provincia"])
    r.to_csv(OUT / "respuesta_resumen_anual_provincia.csv", index=False, encoding="utf-8-sig")
    print(tot.tail(12).to_string(index=False))
