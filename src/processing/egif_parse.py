"""Convierte los XML de la EGIF (Andalucía) en tablas limpias.

Entradas : data/raw/incendios/egif_xml/*.zip  +  data/raw/incendios/egif_catalogos/*.csv
Salidas  : data/processed/egif_incendios.{parquet,csv}  (1 fila por incendio)
           data/processed/egif_medios.{parquet,csv}     (formato largo: medios por incendio)

Limpieza aplicada:
- Decodificación de códigos (provincia, municipio, causa, combustible, detección...) en español.
- Fechas/horas a datetime; duraciones derivadas en minutos desde la detección.
  Duraciones negativas o > 60 días se marcan como NaN (errores de registro).
- Superficies en ha; superficie_total = arbolada + no arbolada (forestal).
- Coordenadas: lat/lon WGS84 del parte; se descartan las que caen fuera de Andalucía.
- Eliminación de duplicados por número de parte.
"""
import glob
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
XML_DIR = ROOT / "data" / "raw" / "incendios" / "egif_xml"
CAT = ROOT / "data" / "raw" / "incendios" / "egif_catalogos"
OUT = ROOT / "data" / "processed"

GRUPO_CAUSA = {1: "Rayo", 2: "Negligencia", 3: "Accidente", 4: "Intencionado",
               5: "Desconocida", 6: "Reproducido"}
BBOX = dict(lat=(35.9, 38.8), lon=(-7.6, -1.6))


def cat(nombre, clave, valor="Descripcion"):
    df = pd.read_csv(CAT / f"{nombre}.csv", encoding="utf-8")
    if "IdIdioma" in df.columns:
        df = df[df.IdIdioma == 0]
    return dict(zip(df[clave], df[valor]))


def txt(el, tag):
    x = el.find(tag)
    return x.text if x is not None and x.text not in (None, "") else None


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return np.nan


def parse_pif(p):
    r, medios = {}, []
    np_ = txt(p, "numeroparte")
    r["numeroparte"] = int(np_)
    r["idpif"] = txt(p, "idpif")
    if (c := p.find("pif_comun")) is not None:
        r["anio"] = txt(c, "anio")
        r["idestadopif"] = txt(c, "idestadopif")
        r["probabilidad_ignicion"] = num(txt(c, "probabilidadignicion"))
        r["idpeligro"] = txt(c, "idpeligro")
    if (c := p.find("pif_localizacion")) is not None:
        for k in ("idprovincia", "idmunicipio", "idcomarcaisla", "paraje", "huso", "x", "y",
                  "latitud", "longitud", "nummunicipiosafectados"):
            r[k] = txt(c, k)
    if (c := p.find("pif_tiempos")) is not None:
        for k in ("deteccion", "llegadapmt", "llegadapmae", "llegadapbh", "llegadapac",
                  "controlado", "extinguido"):
            r[k] = txt(c, k)
    if (c := p.find("pif_deteccion")) is not None:
        r["iddetectadopor"] = txt(c, "iddetectadopor")
        r["notificacion_112"] = txt(c, "primeranotificaciondesde112")
    if (c := p.find("pif_causa")) is not None:
        for k in ("idcausa", "idcertidumbrecausa", "idmotivacion", "idclasedia"):
            r[k] = txt(c, k)
    if (c := p.find("pif_condiciones")) is not None:
        for k in ("tempmaxima", "humrelativa", "velocidadviento", "direccionviento",
                  "diasultimalluvia", "diastormenta", "idestacionmeteorologica"):
            r[k] = num(txt(c, k))
        mods = [txt(m, "idmodelocombustion") for m in c.findall("RelModeloCombustionPif")]
        r["idmodelocombustion"] = mods[0] if mods else None
    if (c := p.find("pif_propagacion")) is not None:
        tf = sorted({txt(m, "idtipofuego") for m in c.findall("RelTipoFuegoPif")} - {None})
        r["tipos_fuego"] = "|".join(tf) or None
    if (c := p.find("pif_medios")) is not None:
        r["actuaron_medios_estatales"] = txt(c, "actuaronmediosestatales")
        for tag, tipo, idk in (("RelMedioPersonalPif", "personal", "idmediopersonalext"),
                               ("RelMedioAereoPif", "aereo", "idmedioaereo"),
                               ("RelMedioPesadoPif", "pesado", "idmediopesado")):
            for m in c.findall(tag):
                medios.append(dict(numeroparte=r["numeroparte"], tipo_medio=tipo,
                                   id_medio=txt(m, idk), titularidad=txt(m, "idtitularidadmedio"),
                                   numero=num(txt(m, "numero")), descargas=num(txt(m, "descargas")),
                                   brigadas_transportadas=num(txt(m, "brigadastrans"))))
    if (c := p.find("pif_perdidas")) is not None:
        r["sup_arbolada_ha"] = num(txt(c, "superficiearboladatotal"))
        r["sup_no_arbolada_ha"] = num(txt(c, "superficienoarboladatotal"))
        r["sup_no_forestal_ha"] = num(txt(c, "superficienoforestal"))
        r["gastos_extincion_eur"] = num(txt(c, "gastosextincion"))
        r["perdidas_eur"] = num(txt(c, "totalperdidas"))
    if (c := p.find("pif_incidencias")) is not None:
        for k in ("afectozonasinterfazurbanoforestal", "afectoespacionnatprot"):
            r[k] = txt(c, k)
        r["n_victimas"] = len(c.findall("RelVictimaPif"))
    return r, medios


def leer_xml():
    filas, medios = [], []
    for z in sorted(glob.glob(str(XML_DIR / "*.zip"))):
        with zipfile.ZipFile(z) as zf:
            for n in zf.namelist():
                with zf.open(n) as fh:
                    for _, el in ET.iterparse(fh, events=("end",)):
                        if el.tag == "Pif":
                            r, m = parse_pif(el)
                            filas.append(r)
                            medios.extend(m)
                            el.clear()
        print(" ", Path(z).name, len(filas))
    return pd.DataFrame(filas), pd.DataFrame(medios)


def limpiar(df, med):
    df = df.drop_duplicates("numeroparte").copy()
    for c in ("anio", "idprovincia", "idmunicipio", "idcomarcaisla", "idcausa", "idestadopif",
              "idpeligro", "iddetectadopor", "idclasedia", "idmodelocombustion",
              "idcertidumbrecausa", "idmotivacion", "huso", "nummunicipiosafectados"):
        df[c] = pd.to_numeric(df[c], errors="coerce").astype("Int64")
    for c in ("x", "y", "latitud", "longitud"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    for c in ("notificacion_112", "actuaron_medios_estatales",
              "afectozonasinterfazurbanoforestal", "afectoespacionnatprot"):
        df[c] = df[c].map({"True": True, "False": False}).astype("boolean")

    # --- decodificación
    prov = cat("Provincia", "IdProvincia", "Nombre")
    mun = pd.read_csv(CAT / "Municipio.csv")
    mun = mun.drop_duplicates(["IdProvincia", "IdMunicipio"]).set_index(["IdProvincia", "IdMunicipio"])["Nombre"]
    com = pd.read_csv(CAT / "ComarcaIsla.csv").drop_duplicates("IdComarcaIsla").set_index("IdComarcaIsla")["Nombre"]
    df["provincia"] = df.idprovincia.map(prov)
    df["municipio"] = [mun.get((p, m)) for p, m in zip(df.idprovincia, df.idmunicipio)]
    df["comarca"] = df.idcomarcaisla.map(com)
    df["causa"] = df.idcausa.map(cat("CodCausa", "IdCausa"))
    df["causa_grupo"] = (df.idcausa // 100).map(GRUPO_CAUSA)
    df["causa_subgrupo"] = (df.idcausa // 10).map(cat("CodGrupoCausa", "IdGrupoCausa"))
    df["detectado_por"] = df.iddetectadopor.map(cat("CodDetectadoPor", "IdDetectadoPor", "Nombre"))
    df["clase_dia"] = df.idclasedia.map(cat("CodClaseDia", "IdClaseDia"))
    df["nivel_peligro"] = df.idpeligro.map(cat("CodPeligro", "IdPeligro"))
    df["modelo_combustible"] = df.idmodelocombustion.map(cat("CodModeloCombustion", "IdModeloCombustion"))
    df["estado_parte"] = df.idestadopif.map(cat("CodEstadoPif", "IdEstadoPif"))
    tf = cat("CodTipoFuego", "IdTipoFuego")
    df["tipos_fuego"] = df.tipos_fuego.map(
        lambda s: "|".join(str(tf.get(int(i), i)).strip() for i in s.split("|")) if isinstance(s, str) else None)

    # --- tiempos
    tcols = {"deteccion": "fecha_deteccion", "llegadapmt": "fecha_llegada_medios_terrestres",
             "llegadapmae": "fecha_llegada_medios_aereos", "llegadapbh": "fecha_llegada_brigada_heli",
             "llegadapac": "fecha_llegada_aeronave_coord", "controlado": "fecha_controlado",
             "extinguido": "fecha_extinguido"}
    df = df.rename(columns=tcols)
    for c in tcols.values():
        df[c] = pd.to_datetime(df[c], errors="coerce")
    det = df.fecha_deteccion

    def mins(col):
        m = (df[col] - det).dt.total_seconds() / 60
        return m.where((m >= 0) & (m <= 60 * 24 * 60))

    df["min_llegada_terrestre"] = mins("fecha_llegada_medios_terrestres")
    df["min_llegada_aereo"] = mins("fecha_llegada_medios_aereos")
    df["min_primera_llegada"] = df[["min_llegada_terrestre", "min_llegada_aereo"]].min(axis=1)
    df["min_control"] = mins("fecha_controlado")
    df["min_extincion"] = mins("fecha_extinguido")
    df["mes"] = det.dt.month.astype("Int64")
    df["hora_deteccion"] = det.dt.hour.astype("Int64")
    df["dia_semana"] = det.dt.dayofweek.astype("Int64")

    # --- superficies
    df["sup_forestal_ha"] = df[["sup_arbolada_ha", "sup_no_arbolada_ha"]].sum(axis=1, min_count=1)
    df["es_incendio"] = df.sup_forestal_ha >= 1          # EGIF: conato < 1 ha
    df["es_gran_incendio"] = df.sup_forestal_ha >= 500   # GIF: >= 500 ha

    # --- coordenadas: 1) lat/lon del parte, 2) UTM del parte, 3) centroide del municipio
    from pyproj import Transformer
    df = df[df.provincia.isin(["ALMERIA", "CADIZ", "CORDOBA", "GRANADA", "HUELVA", "JAEN",
                               "MALAGA", "SEVILLA"])].copy()

    def dentro(la, lo):
        return la.between(*BBOX["lat"]) & lo.between(*BBOX["lon"])

    ok = dentro(df.latitud, df.longitud)
    df.loc[~ok, ["latitud", "longitud"]] = np.nan
    df["coord_fuente"] = np.where(ok, "parte_latlon", None)
    for huso, epsg in ((29, 23029), (30, 23030)):        # UTM ED50 (datum del EGIF)
        tr = Transformer.from_crs(epsg, 4326, always_xy=True)
        m = df.latitud.isna() & (df.huso == huso) & (df.x > 0) & (df.y > 0)
        lo, la = tr.transform(df.loc[m, "x"].values, df.loc[m, "y"].values)
        okm = dentro(pd.Series(la, index=df.index[m]), pd.Series(lo, index=df.index[m]))
        idx = df.index[m][okm.values]
        df.loc[idx, "longitud"], df.loc[idx, "latitud"] = lo[okm.values], la[okm.values]
        df.loc[idx, "coord_fuente"] = "parte_utm"
    mu = pd.read_csv(CAT / "Municipio.csv").dropna(subset=["X", "Y", "Huso"])
    mu = mu.drop_duplicates(["IdProvincia", "IdMunicipio"])
    for huso, epsg in ((29, 23029), (30, 23030)):
        s = mu[mu.Huso == huso]
        lo, la = Transformer.from_crs(epsg, 4326, always_xy=True).transform(s.X.values, s.Y.values)
        mu.loc[s.index, "lon"], mu.loc[s.index, "lat"] = lo, la
    cen = mu.set_index(["IdProvincia", "IdMunicipio"])[["lat", "lon"]]
    m = df.latitud.isna()
    keys = list(zip(df.loc[m, "idprovincia"], df.loc[m, "idmunicipio"]))
    vals = cen.reindex(keys)
    df.loc[m, "latitud"], df.loc[m, "longitud"] = vals.lat.values, vals.lon.values
    df.loc[m & df.latitud.notna(), "coord_fuente"] = "centroide_municipio"
    df["coordenadas_validas"] = df.coord_fuente.isin(["parte_latlon", "parte_utm"])

    # --- meteo del parte: valores imposibles -> NaN
    df.loc[~df.tempmaxima.between(-10, 50), "tempmaxima"] = np.nan
    df.loc[~df.humrelativa.between(1, 100), "humrelativa"] = np.nan
    df.loc[~df.velocidadviento.between(0, 150), "velocidadviento"] = np.nan
    df.loc[~df.direccionviento.between(0, 360), "direccionviento"] = np.nan
    df = df.rename(columns={"tempmaxima": "temp_max_c", "humrelativa": "hum_relativa_pct",
                            "velocidadviento": "viento_kmh", "direccionviento": "viento_dir_grados",
                            "diasultimalluvia": "dias_ultima_lluvia", "diastormenta": "dias_tormenta",
                            "afectozonasinterfazurbanoforestal": "afecto_interfaz_urbano_forestal",
                            "afectoespacionnatprot": "afecto_espacio_protegido"})

    # --- medios: decodificar y agregar por incendio
    if len(med):
        med["id_medio"] = pd.to_numeric(med.id_medio, errors="coerce").astype("Int64")
        med["titularidad"] = pd.to_numeric(med.titularidad, errors="coerce").map(
            cat("CodTitularidadMedio", "IdTitularidadMedio"))
        dic = {"personal": cat("CodMedioPersonalExt", "IdMedioPersonalExt"),
               "aereo": cat("CodMedioAereo", "IdMedioAereo"),
               "pesado": cat("CodMedioPesado", "IdMedioPesado")}
        med["medio"] = [dic[t].get(i) for t, i in zip(med.tipo_medio, med.id_medio)]
        med = med[med.numero.fillna(0) > 0]
        agg = med.pivot_table(index="numeroparte", columns="tipo_medio", values="numero",
                              aggfunc="sum").add_prefix("n_")
        agg["n_descargas_aereas"] = med[med.tipo_medio == "aereo"].groupby("numeroparte").descargas.sum()
        agg["n_autobombas"] = med[(med.tipo_medio == "pesado") & (med.id_medio == 1)].groupby("numeroparte").numero.sum()
        agg["n_tipos_aeronave"] = med[med.tipo_medio == "aereo"].groupby("numeroparte").id_medio.nunique()
        agg = agg.rename(columns={"n_personal": "n_personal", "n_aereo": "n_medios_aereos",
                                  "n_pesado": "n_medios_pesados"})
        df = df.merge(agg, left_on="numeroparte", right_index=True, how="left")
        for c in agg.columns:
            df[c] = df[c].fillna(0)

    keep = ["numeroparte", "anio", "mes", "dia_semana", "hora_deteccion", "clase_dia",
            "provincia", "comarca", "municipio", "paraje", "latitud", "longitud", "x", "y", "huso",
            "coord_fuente", "coordenadas_validas", "nummunicipiosafectados",
            "causa_grupo", "causa_subgrupo", "causa", "idcausa", "idcertidumbrecausa",
            "detectado_por", "notificacion_112", "nivel_peligro", "probabilidad_ignicion",
            "temp_max_c", "hum_relativa_pct", "viento_kmh", "viento_dir_grados",
            "dias_ultima_lluvia", "dias_tormenta", "modelo_combustible", "tipos_fuego",
            "fecha_deteccion", "fecha_llegada_medios_terrestres", "fecha_llegada_medios_aereos",
            "fecha_llegada_brigada_heli", "fecha_llegada_aeronave_coord", "fecha_controlado",
            "fecha_extinguido", "min_llegada_terrestre", "min_llegada_aereo", "min_primera_llegada",
            "min_control", "min_extincion",
            "n_personal", "n_medios_aereos", "n_descargas_aereas", "n_tipos_aeronave",
            "n_medios_pesados", "n_autobombas", "actuaron_medios_estatales",
            "sup_arbolada_ha", "sup_no_arbolada_ha", "sup_forestal_ha", "sup_no_forestal_ha",
            "es_incendio", "es_gran_incendio",
            "afecto_interfaz_urbano_forestal", "afecto_espacio_protegido", "n_victimas",
            "estado_parte"]
    df = df[[c for c in keep if c in df.columns]].sort_values("fecha_deteccion")
    return df, med


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    df, med = leer_xml()
    df, med = limpiar(df, med)
    df.to_parquet(OUT / "egif_incendios.parquet", index=False)
    df.to_csv(OUT / "egif_incendios.csv", index=False, encoding="utf-8-sig")
    med.to_parquet(OUT / "egif_medios.parquet", index=False)
    med.to_csv(OUT / "egif_medios.csv", index=False, encoding="utf-8-sig")
    print(df.shape, med.shape)
    print(df.groupby("anio").agg(n=("numeroparte", "size"), ha=("sup_forestal_ha", "sum")).T)
