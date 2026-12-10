"""Tool de API externa: busca papers relacionados en Semantic Scholar.

Si falla la red (timeout, sin conexión, error HTTP), se usa un fallback
local en JSON — la tool nunca debe fallar de forma dura solo porque no
hay internet.
"""

import json

import requests

from config import (
    SEMANTIC_SCHOLAR_FALLBACK,
    SEMANTIC_SCHOLAR_TIMEOUT,
    SEMANTIC_SCHOLAR_URL,
)

MAX_RESULTADOS = 3


def _buscar_en_api(query: str) -> list[dict]:
    params = {
        "query": query,
        "limit": MAX_RESULTADOS,
        "fields": "title,year,authors,citationCount",
    }
    respuesta = requests.get(
        SEMANTIC_SCHOLAR_URL, params=params, timeout=SEMANTIC_SCHOLAR_TIMEOUT
    )
    respuesta.raise_for_status()
    return respuesta.json().get("data", [])


def _buscar_en_fallback(query: str) -> list[dict]:
    with open(SEMANTIC_SCHOLAR_FALLBACK, encoding="utf-8") as f:
        datos = json.load(f)
    palabras = query.lower().split()
    coincidencias = [
        item for item in datos
        if any(palabra in item["title"].lower() for palabra in palabras)
    ]
    return coincidencias[:MAX_RESULTADOS] or datos[:MAX_RESULTADOS]

def _formatear_resultados(resultados: list[dict]) -> str:
    if not resultados:
        return "No se encontraron papers relacionados."
    lineas = []
    for p in resultados:
        autores = ", ".join(a["name"] for a in p.get("authors", [])[:3]) or "autor desconocido"
        lineas.append(
            f"- {p.get('title', '(sin título)')} ({p.get('year', '?')}) "
            f"— {autores} — {p.get('citationCount', '?')} citas"
        )
    return "\n".join(lineas)


def API_semantic_scholar(query: str) -> str:
    """Busca papers relacionados con `query` en Semantic Scholar.

    Si la API no responde (red caída, timeout, error HTTP), recurre al
    fallback local en JSON.
    """
    try:
        resultados = _buscar_en_api(query)
        origen = "Semantic Scholar (en vivo)"
    except Exception as e:
        resultados = _buscar_en_fallback(query)
        origen = f"fallback local (sin red: {e.__class__.__name__})"

    return f"[{origen}]\n{_formatear_resultados(resultados)}"