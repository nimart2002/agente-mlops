"""API REST: FastAPI expone el agente del PB2 por HTTP."""

import asyncio

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Session, select

from config import ASK_TIMEOUT_SECONDS, CORS_ORIGINS
from schemas import ApproveIn, AskIn, AskOut, MessageOut
from security import middleware_logging, verificar_api_key, verificar_rate_limit
from src.agent import aprobar_plan, esperando_hitl, procesar_turno
from src.db import crear_tablas, get_session
from src.models import Conversation, Message

app = FastAPI(title="Agente del TFM — API MLOps")

app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])
app.middleware("http")(middleware_logging)


@app.on_event("startup")
def on_startup() -> None:
    crear_tablas()


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "storage": "postgresql"}


def _asegurar_conversacion(session: Session, thread_id: str) -> None:
    if session.get(Conversation, thread_id) is None:
        session.add(Conversation(thread_id=thread_id))
        session.commit()


def _guardar_turno(session: Session, thread_id: str, pregunta: str, respuesta: str) -> None:
    session.add(Message(thread_id=thread_id, role="user", content=pregunta))
    session.add(Message(thread_id=thread_id, role="assistant", content=respuesta))
    session.commit()


async def _con_timeout(func, *args):
    try:
        return await asyncio.wait_for(asyncio.to_thread(func, *args), timeout=ASK_TIMEOUT_SECONDS)
    except asyncio.TimeoutError:
        raise HTTPException(status_code=504, detail="El turno ha superado el tiempo máximo de espera.")


@app.post(
    "/ask",
    response_model=AskOut,
    dependencies=[Depends(verificar_api_key), Depends(verificar_rate_limit)],
)
async def ask(payload: AskIn, session: Session = Depends(get_session)) -> AskOut:
    print(f"[/ask] thread_id={payload.thread_id}")
    _asegurar_conversacion(session, payload.thread_id)

    estado = await _con_timeout(procesar_turno, payload.pregunta, payload.thread_id)
    pendiente = esperando_hitl(payload.thread_id)

    if payload.auto_aprobar and pendiente:
        final = await _con_timeout(aprobar_plan, payload.thread_id, True)
        _guardar_turno(session, payload.thread_id, payload.pregunta, final["resultado"])
        return AskOut(respuesta=final["resultado"], thread_id=payload.thread_id, done=True, pendiente_hitl=False, error=None)

    if pendiente:
        return AskOut(respuesta=estado["respuesta"], thread_id=payload.thread_id, done=False, pendiente_hitl=True, error=None)

    _guardar_turno(session, payload.thread_id, payload.pregunta, estado["respuesta"])
    return AskOut(respuesta=estado["respuesta"], thread_id=payload.thread_id, done=True, pendiente_hitl=False, error=None)


@app.post(
    "/approve",
    response_model=AskOut,
    dependencies=[Depends(verificar_api_key), Depends(verificar_rate_limit)],
)
async def approve(payload: ApproveIn, session: Session = Depends(get_session)) -> AskOut:
    print(f"[/approve] thread_id={payload.thread_id} aprobado={payload.aprobado}")

    final = await _con_timeout(aprobar_plan, payload.thread_id, payload.aprobado)

    if payload.aprobado:
        _guardar_turno(session, payload.thread_id, final["pedido"], final["resultado"])

    return AskOut(respuesta=final["resultado"], thread_id=payload.thread_id, done=True, pendiente_hitl=False, error=None)


@app.get(
    "/threads/{thread_id}/messages",
    response_model=list[MessageOut],
    dependencies=[Depends(verificar_api_key), Depends(verificar_rate_limit)],
)
def obtener_mensajes(thread_id: str, session: Session = Depends(get_session)) -> list[MessageOut]:
    mensajes = session.exec(
        select(Message).where(Message.thread_id == thread_id).order_by(Message.created_at)
    ).all()
    return [MessageOut(role=m.role, content=m.content, created_at=m.created_at) for m in mensajes]