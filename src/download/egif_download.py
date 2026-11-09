"""Descarga la Estadística General de Incendios Forestales (EGIF, MITECO/MAPA)
para Andalucía, en XML completo (todos los capítulos del parte de incendio).

Reproduce el flujo de exportación del buscador público:
https://servicio.mapa.gob.es/incendios/Search/Publico

Uso:  python src/download/egif_download.py [--desde 2000] [--hasta 2025]
Salida: data/raw/incendios/egif_xml/egif_andalucia_<desde>_<hasta>_<n>.zip
"""
import argparse
import http.cookiejar
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://servicio.mapa.gob.es/incendios"
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "raw" / "incendios" / "egif_xml"
CA_ANDALUCIA = 4
TODOS_CAPITULOS = "|".join(["1"] * 17)


def opener():
    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    op.addheaders = [("User-Agent", "Mozilla/5.0 (TFM incendios Andalucia)"),
                     ("X-Requested-With", "XMLHttpRequest")]
    return op


def main(desde: int, hasta: int, bloque: int):
    OUT.mkdir(parents=True, exist_ok=True)
    op = opener()
    busq_url = f"soypm=0&CA2={CA_ANDALUCIA}&AD={desde}&AH={hasta}"
    page = op.open(f"{BASE}/Search/PublicoPag?sBusqueda={urllib.parse.quote(busq_url)}&NumPag=12",
                   timeout=300).read().decode("utf8", "replace")
    token = re.search(r'name="__RequestVerificationToken" type="hidden" value="([^"]+)"', page).group(1)
    total = re.search(r'id="hddPifTotal" value="(\d+)"', page).group(1)
    sbus = re.search(r'data-busqueda="([^"]+)"', page).group(1)
    pin = re.search(r'id="egif_pin" value="([^"]*)"', page).group(1)
    print(f"{total} partes encontrados ({desde}-{hasta})")

    skip, guid, proc, empak, pak = 0, pin, 0, 0, ""
    paquetes = []
    while True:
        crit = dict(sBusqueda=sbus, capitulos=TODOS_CAPITULOS, bloque=str(bloque), skip=skip,
                    total=total, sguid=guid, procesado=proc, enpaketado=empak, pakete=pak, tipo="")
        data = urllib.parse.urlencode({"__RequestVerificationToken": token,
                                       "jsonCriterios": json.dumps(crit)}).encode()
        r = json.loads(op.open(f"{BASE}/Search/Public_XmlZip", data=data, timeout=900).read())
        if r.get("IsError"):
            raise RuntimeError(r.get("Mensaje"))
        print("  progreso:", r.get("Porcentaje"), "| paquete:", r.get("Paquete"))
        for k in ("Paquete", "PaqueteAux"):
            if r.get("IsPaquete") or r.get("IsFin"):
                if r.get(k) and r[k] not in paquetes:
                    paquetes.append(r[k])
        guid = r["Guid"]
        if r.get("IsFin"):
            break
        skip, bloque, proc = r["Skip"], r["Bloque"], r["Procesado"]
        empak = 0 if r.get("IsPaquete") else r.get("Empaketado", 0)
        pak = (r.get("PaqueteAux") or "") if r.get("IsPaquete") else (r.get("Paquete") or "")
        time.sleep(1)

    for i, p in enumerate(paquetes or [""]):
        url = f"{BASE}/Search/DescargaZipXml?guid={guid}&pakete={urllib.parse.quote(p)}"
        dest = OUT / f"egif_andalucia_{desde}_{hasta}_{i}.zip"
        dest.write_bytes(op.open(url, timeout=900).read())
        print("  guardado", dest, dest.stat().st_size, "bytes")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--desde", type=int, default=2000)
    ap.add_argument("--hasta", type=int, default=2025)
    ap.add_argument("--bloque", type=int, default=40000)
    a = ap.parse_args()
    main(a.desde, a.hasta, a.bloque)
