"""Embeddings con Gemini.

Referencia: referencia/01_embeddings.py

Regla de oro: usar el MISMO modelo (config.EMBEDDING_MODEL) para indexar
los chunks y para embeddear la pregunta del usuario en retrieve.py.
"""

import time

from google.genai import types

from config import BATCH_SIZE, EMBEDDING_MODEL
from rag.client import get_client

MAX_REINTENTOS = 5
ESPERA_ENTRE_LOTES = 3


def _embeddear_lote(client, lote: list[str]):
    """Llama a embed_content para un lote, reintentando si choca con la cuota."""
    contents = [types.Content(parts=[types.Part(text=t)]) for t in lote]
    for intento in range(MAX_REINTENTOS):
        try:
            return client.models.embed_content(model=EMBEDDING_MODEL, contents=contents)
        except Exception as e:
            es_cuota = "RESOURCE_EXHAUSTED" in str(e) or "429" in str(e)
            if es_cuota and intento < MAX_REINTENTOS - 1:
                espera = 20 * (intento + 1)
                print(f"  Límite de cuota alcanzado. Esperando {espera}s (intento {intento + 1}/{MAX_REINTENTOS})...")
                time.sleep(espera)
                continue
            raise


def embeddear_textos(textos: list[str]) -> list[list[float]]:
    if not textos:
        return []
    client = get_client()
    vectores = []
    for inicio in range(0, len(textos), BATCH_SIZE):
        lote = textos[inicio:inicio + BATCH_SIZE]
        result = _embeddear_lote(client, lote)
        for e in result.embeddings:
            valores = list(e.values)
            # Compatibilidad: algunas versiones del SDK envuelven el vector
            # en una lista extra (lista de una lista) en vez de devolver
            # directamente la lista plana de floats.
            if valores and isinstance(valores[0], list):
                valores = valores[0]
            vectores.append(valores)
        time.sleep(ESPERA_ENTRE_LOTES)
    return vectores


def embeddear_consulta(pregunta: str) -> list[float]:
    """Embeddea una única pregunta del usuario (mismo modelo que al indexar)."""
    return embeddear_textos([pregunta])[0]