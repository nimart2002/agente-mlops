"""Contrato HTTP: modelos Pydantic de entrada y salida de la API."""

from datetime import datetime

from pydantic import BaseModel


class AskIn(BaseModel):
    pregunta: str
    thread_id: str
    auto_aprobar: bool = True


class AskOut(BaseModel):
    respuesta: str
    thread_id: str
    done: bool
    pendiente_hitl: bool
    error: str | None = None


class ApproveIn(BaseModel):
    thread_id: str
    aprobado: bool


class MessageOut(BaseModel):
    role: str
    content: str
    created_at: datetime