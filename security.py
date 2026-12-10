"""Seguridad y observabilidad: API key, rate limit, logging de peticiones.

Todo esto corre ANTES de llegar a la lógica del agente — una petición sin
autorizar nunca llega a gastar una llamada al LLM (fail-closed, mismo
principio que el PB2).
"""

import time
from collections import defaultdict

from fastapi import HTTPException, Query, Request

from config import API_KEY, RATE_LIMIT_PER_MINUTE

_peticiones_por_cliente: dict[str, list[float]] = defaultdict(list)


def verificar_api_key(api_key: str | None = Query(default=None)) -> None:
    """Dependencia de FastAPI: exige ?api_key=... en rutas protegidas."""
    if not API_KEY:
        raise HTTPException(status_code=503, detail="Servicio sin API_KEY configurada.")
    if api_key != API_KEY:
        raise HTTPException(status_code=401, detail="API key ausente o incorrecta.")


def verificar_rate_limit(request: Request) -> None:
    """Límite simple en memoria: RATE_LIMIT_PER_MINUTE peticiones por cliente."""
    cliente = request.client.host if request.client else "desconocido"
    ahora = time.monotonic()
    ventana = [t for t in _peticiones_por_cliente[cliente] if ahora - t < 60]

    if len(ventana) >= RATE_LIMIT_PER_MINUTE:
        raise HTTPException(status_code=429, detail="Demasiadas peticiones. Inténtalo en un minuto.")

    ventana.append(ahora)
    _peticiones_por_cliente[cliente] = ventana


async def middleware_logging(request: Request, call_next):
    """Log de una línea por petición: método, ruta, status, duración — sin secretos."""
    inicio = time.perf_counter()
    respuesta = await call_next(request)
    duracion_ms = round((time.perf_counter() - inicio) * 1000, 1)
    print(f"[{request.method}] {request.url.path} status={respuesta.status_code} duration_ms={duracion_ms}")
    return respuesta