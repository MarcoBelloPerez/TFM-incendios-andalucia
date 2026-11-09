"""Figuras de resumen para la primera tutoría -> outputs/figuras/"""
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
P, F = ROOT / "data" / "processed", ROOT / "outputs" / "figuras"
F.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"figure.dpi": 130, "axes.spines.top": False, "axes.spines.right": False})

d = pd.read_parquet(P / "egif_incendios.parquet")
inc = d[d.es_incendio]

# 1. Número de incendios y superficie por año
a = d.groupby("anio").agg(conatos=("es_incendio", lambda s: (~s).sum()), incendios=("es_incendio", "sum"),
                          ha=("sup_forestal_ha", "sum"))
fig, ax = plt.subplots(figsize=(10, 4))
ax.bar(a.index, a.conatos, color="#c9c9c9", label="Conatos (<1 ha)")
ax.bar(a.index, a.incendios, bottom=a.conatos, color="#d95f02", label="Incendios (≥1 ha)")
ax.set_ylabel("Nº de partes"); ax.legend(loc="upper right", frameon=False)
ax2 = ax.twinx(); ax2.plot(a.index, a.ha / 1000, color="#1b1b1b", marker="o", ms=3)
ax2.set_ylabel("Superficie forestal (miles ha)")
ax.set_title("EGIF Andalucía 1990-2023: partes por año y superficie quemada")
fig.tight_layout(); fig.savefig(F / "01_incendios_por_anio.png"); plt.close(fig)

# 2. Mapa de incendios >= 1 ha y perímetros
per = gpd.read_file(P / "rediam_perimetros_1975_2025.gpkg").to_crs(4326)
pts = inc[inc.coordenadas_validas]
fig, ax = plt.subplots(figsize=(10, 6))
per.plot(ax=ax, color="#d95f02", alpha=.5, linewidth=0)
ax.scatter(pts.longitud, pts.latitud, s=2, c="#555", alpha=.35)
ax.set_title("Incendios ≥1 ha (puntos, EGIF 2000-2023) y perímetros REDIAM 1975-2024")
ax.set_xlabel("Longitud"); ax.set_ylabel("Latitud")
fig.tight_layout(); fig.savefig(F / "02_mapa_incendios.png"); plt.close(fig)

# 3. Distribución de tiempos de respuesta
fig, axs = plt.subplots(1, 3, figsize=(12, 3.6))
for ax, (c, t) in zip(axs, [("min_primera_llegada", "Primera llegada de medios"),
                            ("min_control", "Hasta controlado"), ("min_extincion", "Hasta extinguido")]):
    s = inc[c].dropna(); s = s[s <= s.quantile(.95)]
    ax.hist(s, bins=40, color="#7570b3"); ax.set_title(f"{t}\nmediana {inc[c].median():.0f} min")
    ax.set_xlabel("minutos desde la detección")
fig.suptitle("Tiempos de respuesta en incendios ≥1 ha (EGIF)"); fig.tight_layout()
fig.savefig(F / "03_tiempos_respuesta.png"); plt.close(fig)

# 4. Evolución de la respuesta y medios
r = inc.groupby("anio").agg(llegada=("min_primera_llegada", "median"), personal=("n_personal", "mean"),
                            aereos=("n_medios_aereos", "mean"))
fig, ax = plt.subplots(figsize=(10, 4))
ax.plot(r.index, r.llegada, marker="o", color="#1b9e77", label="Mediana primera llegada (min)")
ax.plot(r.index, r.personal, marker="s", color="#d95f02", label="Personal medio por incendio")
ax.plot(r.index, r.aereos * 10, marker="^", color="#7570b3", label="Medios aéreos medios por incendio ×10")
ax.legend(frameon=False); ax.set_title("Respuesta operativa en incendios ≥1 ha por año")
fig.tight_layout(); fig.savefig(F / "04_evolucion_respuesta.png"); plt.close(fig)

# 5. Superficie final vs. primera llegada y viento (relación con el objetivo predictivo)
s = inc.dropna(subset=["min_primera_llegada", "sup_forestal_ha"])
fig, ax = plt.subplots(figsize=(7, 4.5))
sc = ax.scatter(s.min_primera_llegada.clip(upper=240), s.sup_forestal_ha, c=s.viento_kmh.clip(upper=60),
                s=6, cmap="viridis", alpha=.6)
ax.set_yscale("log"); ax.set_xlabel("Minutos hasta primera llegada (recortado a 240)")
ax.set_ylabel("Superficie forestal final (ha, log)"); fig.colorbar(sc, label="Viento en el parte (km/h)")
ax.set_title("Superficie final vs. tiempo de llegada")
fig.tight_layout(); fig.savefig(F / "05_superficie_vs_llegada.png"); plt.close(fig)
print("figuras en", F)
