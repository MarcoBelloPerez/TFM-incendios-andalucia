"""Exporta las tablas de códigos (Cod*, Provincia, Municipio, Comunidad, ComarcaIsla)
de la plantilla Access del EGIF a CSV, para decodificar los identificadores del XML.

Salida: data/raw/incendios/egif_catalogos/<tabla>.csv
"""
from pathlib import Path

import pandas as pd
from access_parser import AccessParser

ROOT = Path(__file__).resolve().parents[2]
MDB = ROOT / "docs" / "referencias" / "egif_plantilla" / "PlantillaEgifWebDetalle.mdb"
OUT = ROOT / "data" / "raw" / "incendios" / "egif_catalogos"

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    db = AccessParser(str(MDB))
    tablas = [t for t in db.catalog if t.startswith("Cod") or t in
              ("Provincia", "Municipio", "Comunidad", "ComarcaIsla", "EspacioProtegido")]
    for t in tablas:
        try:
            df = pd.DataFrame(db.parse_table(t))
            df.to_csv(OUT / f"{t}.csv", index=False, encoding="utf-8")
            print(t, df.shape)
        except Exception as e:
            print("ERROR", t, e)
