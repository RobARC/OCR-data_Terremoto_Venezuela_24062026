"""
Módulo de monitoreo de Twitter/X para detectar listas de pacientes
publicadas por hospitales y cuentas oficiales de Venezuela.

Usa TwexAPI (https://twexapi.io) como reemplazo económico de la API oficial.

Uso:
    python twitter_monitor.py                    # ejecuta una búsqueda única
    python twitter_monitor.py --watch            # modo loop cada N minutos
    python twitter_monitor.py --dry-run          # solo muestra, no escribe CSV
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os

from dotenv import load_dotenv

load_dotenv()
import re
import sys
import time
from typing import Any
from urllib.request import Request, urlopen
from urllib.error import HTTPError

HERE = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.normpath(os.path.join(HERE, "..", "consolidado.csv"))
API_KEY = os.environ.get("TWEXAPI_KEY", "")
API_URL = "https://api.twexapi.io/twitter/advanced_search"

# Hospitales reales del CSV — buscar menciones en Twitter
HOSPITAL_NAMES = [
    "Hospital Miguel Pérez Carreño",
    "Hospital Domingo Luciani",
    "Campo de Golf Caribe",
    "Hospital José María Vargas",
    "Periférico de Catia",
    "Hospital Vargas de Caracas",
    "Centro de Acopio Caraballeda",
    "Hospital Carlos Arvelo",
    "Seguro Social La Guaira",
    "Hospital Universitario de Caracas",
    "Hospital Ana Francisca Pérez de León",
    "Hospital José Gregorio Hernández",
    "Clínica El Ávila",
    "Cruz Roja Caracas",
    "Hospital General del Oeste",
    "Hospital Ricardo Baquero",
    "Hospital J.M. de los Ríos",
]

# Cuentas de X conocidas de hospitales/entes de salud
HOSPITAL_ACCOUNTS = [
    "SaludPublicaVE",
    "MIPPSVE",
    "HospitalesVE",
    "OPSVenezuela",
    "ICDS_VE",
    "GobLaGuaira",
    "GobVeSalud",
]

# Palabras clave para detectar listados de pacientes
KEYWORDS = [
    "lista de pacientes",
    "pacientes ingresados",
    "heridos",
    "fallecidos",
    "reporte de pacientes",
    "lista de heridos",
    "listado de pacientes",
    "pacientes atendidos",
    "ingresos por sismo",
    "terremoto",
    "sismo",
    "rescate",
    "sobrevivientes",
    "campo de golf",
    "centro de acopio",
    "albergue",
    "personas rescatadas",
    "actualización de pacientes",
]

# Palabras para filtrar ruido (tweets no relevantes)
EXCLUDE = [
    "solidaridad",
    "oración",
    "donación",
    "campaña",
    "entrevista",
    "rueda de prensa",
    "comunicado",
    "pronóstico",
    "feliz",
]


def search_tweets(
    api_key: str,
    query: str,
    max_items: int = 50,
    sort_by: str = "Latest",
) -> list[dict[str, Any]]:
    """Busca tweets en TwexAPI (un solo string query, estilo Twitter avanzado)."""
    payload = json.dumps({
        "searchTerms": [query],
        "maxItems": max_items,
        "sortBy": sort_by,
    }).encode()

    req = Request(API_URL, data=payload, headers={
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    })
    try:
        with urlopen(req, timeout=45) as resp:
            data = json.loads(resp.read())
        return data.get("data", [])
    except HTTPError as e:
        body = e.read().decode(errors="replace")
        print(f"  Error API: {e.code} {body[:200]}")
        return []


def es_relevante(texto: str) -> bool:
    """Determina si un tweet parece contener datos de pacientes."""
    t = texto.lower()
    # Excluir ruido
    for ex in EXCLUDE:
        if ex in t:
            return False
    # Buscar palabras clave
    for kw in KEYWORDS:
        if kw in t:
            return True
    return False


def extraer_pacientes(texto: str, hospital: str, tweet_url: str) -> list[dict[str, str]]:
    """
    Intenta extraer nombres de pacientes de un tweet.
    Patrones comunes:
      - "1. Nombre Apellido, 25, cédula, diagnóstico"
      - "Nombre Apellido - 25 - cédula"
      - Listas separadas por saltos de línea
    """
    pacientes = []
    lineas = texto.replace("\n\n", "\n").split("\n")

    for linea in lineas:
        linea = linea.strip()
        if not linea or len(linea) < 5:
            continue
        if re.match(r"^\d+[\.\)]\s*", linea):
            linea = re.sub(r"^\d+[\.\)]\s*", "", linea)

        # Patrón: Nombre, edad, cédula, observación
        partes = re.split(r"[,;–\-|/]\s*", linea)
        if len(partes) >= 1 and len(partes[0]) > 3:
            nombre = partes[0].strip().title()
            edad = ""
            cedula = ""
            nota = ""

            for p in partes[1:]:
                p = p.strip()
                if re.match(r"^\d{6,10}$", p.replace(".", "")):
                    cedula = p.replace(".", "")
                elif re.match(r"^\d{1,3}$", p) or "m" in p.lower():
                    edad = p
                else:
                    nota = (nota + "; " + p).strip("; ")

            pacientes.append({
                "nombre": nombre,
                "edad": edad,
                "cedula": cedula,
                "nota": f"{nota}; Fuente: {tweet_url}".strip("; ").strip(),
            })

    return pacientes


def cargar_csv(ruta: str) -> tuple[list[dict[str, str]], set[str]]:
    """Carga el CSV existente y devuelve (rows, set de nombres normalizados)."""
    if not os.path.exists(ruta):
        return [], set()
    with open(ruta, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    existentes = set()
    for r in rows:
        n = r.get("Nombre", "").lower().strip()
        h = r.get("Hospital / Área", "").lower().strip()
        c = r.get("Cédula", "").strip()
        if c:
            existentes.add(("ced", c))
        if n:
            existentes.add(("nom", n, h))
    return rows, existentes


def es_nuevo(row: dict[str, str], existentes: set) -> bool:
    """Verifica si el registro ya existe."""
    n = row.get("nombre", "").lower().strip()
    c = row.get("cedula", "").strip()
    if c and ("ced", c) in existentes:
        return False
    if n:
        return ("nom", n, "") not in existentes
    return True


def agregar_al_csv(
    rows: list[dict[str, str]],
    nuevos: list[dict[str, str]],
    hospital: str,
    ruta: str,
    dry_run: bool = False,
) -> int:
    """Agrega nuevos pacientes al CSV."""
    fieldnames = [
        "Hospital / Área", "Nombre", "Edad", "Cédula",
        "Procedencia / Zona", "Servicio / Lista", "Nota",
    ]
    agregados = 0
    for n in nuevos:
        row = {
            "Hospital / Área": hospital,
            "Nombre": n.get("nombre", ""),
            "Edad": n.get("edad", ""),
            "Cédula": n.get("cedula", ""),
            "Procedencia / Zona": "",
            "Servicio / Lista": "",
            "Nota": n.get("nota", ""),
        }
        if es_nuevo(row, set()):
            rows.append(row)
            agregados += 1

    if not dry_run:
        with open(ruta, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)

    return agregados


def run_once(api_key: str, dry_run: bool = False) -> None:
    """Ejecuta una ronda de búsqueda y extracción."""
    print(f"[{dt.datetime.now():%H:%M:%S}] Buscando tweets...")

    rows, existentes = cargar_csv(CSV_PATH)
    total_nuevos = 0

    # Búsqueda 1: por nombre de hospital + palabras clave
    for hospital in HOSPITAL_NAMES:
        print(f"  [{hospital}]...", end=" ", flush=True)
        query = f'"{hospital}" pacientes lista'
        tweets = search_tweets(api_key, query, max_items=10)
        for tweet in tweets:
            texto = tweet.get("text") or tweet.get("full_text") or ""
            if not es_relevante(texto):
                continue
            tweet_id = tweet.get("id", "")
            tweet_url = f"https://x.com/i/status/{tweet_id}"
            pacientes = extraer_pacientes(texto, hospital, tweet_url)
            if pacientes:
                n = agregar_al_csv(rows, pacientes, hospital, CSV_PATH, dry_run)
                total_nuevos += n
                print(f"  +{n} -> {tweet_url}")
        time.sleep(5)

    # Búsqueda 2: desde cuentas oficiales conocidas
    for account in HOSPITAL_ACCOUNTS:
        print(f"  @{account}...", end=" ", flush=True)
        tweets = search_tweets(api_key, f"from:{account} pacientes lista", max_items=10)
        for tweet in tweets:
            texto = tweet.get("text") or tweet.get("full_text") or ""
            if not es_relevante(texto):
                continue
            tweet_id = tweet.get("id", "")
            tweet_url = f"https://x.com/{account}/status/{tweet_id}"
            pacientes = extraer_pacientes(texto, account, tweet_url)
            if pacientes:
                n = agregar_al_csv(rows, pacientes, account, CSV_PATH, dry_run)
                total_nuevos += n
                print(f"  +{n} -> {tweet_url}")
        time.sleep(5)

    if dry_run:
        print(f"\nModo dry-run. Se habrían agregado {total_nuevos} pacientes nuevos.")
    else:
        print(f"\nAgregados {total_nuevos} pacientes nuevos al CSV.")
        if total_nuevos > 0:
            print(f"Total en CSV: {len(rows)} registros.")


def watch_loop(api_key: str, interval_min: int = 15) -> None:
    """Loop infinito que ejecuta búsquedas cada N minutos."""
    print(f"Modo vigilancia: cada {interval_min} minutos. Ctrl+C para salir.")
    while True:
        run_once(api_key, dry_run=False)
        print(f"\nEsperando {interval_min} min...")
        time.sleep(interval_min * 60)


def main() -> None:
    ap = argparse.ArgumentParser(description="Monitoreo de Twitter para listas de pacientes")
    ap.add_argument("--watch", action="store_true", help="Modo loop continuo")
    ap.add_argument("--interval", type=int, default=15, help="Minutos entre búsquedas")
    ap.add_argument("--dry-run", action="store_true", help="No escribe el CSV")
    args = ap.parse_args()

    if args.watch:
        watch_loop(API_KEY, args.interval)
    else:
        run_once(API_KEY, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
