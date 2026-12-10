"""Front Streamlit — cliente HTTP puro de la API del agente."""

import os
import uuid

import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

API_BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")
API_KEY = os.getenv("API_KEY", "")

st.set_page_config(page_title="Agente TFM — Front", page_icon="🧩", layout="centered")


def nueva_conversacion() -> None:
    st.session_state.thread_id = str(uuid.uuid4())
    st.session_state.pendiente = None


if "thread_id" not in st.session_state:
    nueva_conversacion()

with st.sidebar:
    st.header("Agente del TFM")
    st.caption(f"API: {API_BASE_URL}")
    st.caption(f"thread_id: `{st.session_state.thread_id}`")
    try:
        salud = requests.get(f"{API_BASE_URL}/health", timeout=5).json()
        st.success(f"Servicio: {salud['status']} ({salud['storage']})")
    except requests.RequestException:
        st.error("No se puede conectar con la API.")
    if st.button("Nueva conversación", use_container_width=True):
        nueva_conversacion()
        st.rerun()

st.title("Agente de investigación — TFM")
st.caption("Front HTTP contra la API")

try:
    mensajes = requests.get(
        f"{API_BASE_URL}/threads/{st.session_state.thread_id}/messages",
        params={"api_key": API_KEY},
        timeout=10,
    ).json()
except requests.RequestException:
    mensajes = []

for mensaje in mensajes:
    with st.chat_message(mensaje["role"]):
        st.markdown(mensaje["content"])

if st.session_state.pendiente:
    with st.chat_message("assistant"):
        st.markdown("**Respuesta propuesta — pendiente de tu aprobación:**")
        st.markdown(st.session_state.pendiente["respuesta"])
        col_aprobar, col_rechazar = st.columns(2)
        aprobar = col_aprobar.button("Aprobar", use_container_width=True)
        rechazar = col_rechazar.button("Rechazar", use_container_width=True)
        if aprobar or rechazar:
            try:
                requests.post(
                    f"{API_BASE_URL}/approve",
                    params={"api_key": API_KEY},
                    json={"thread_id": st.session_state.thread_id, "aprobado": aprobar},
                    timeout=60,
                ).raise_for_status()
            except requests.RequestException as error:
                st.error(f"No se pudo registrar tu decisión: {error}")
            st.session_state.pendiente = None
            st.rerun()
else:
    if prompt := st.chat_input("Escribe tu pedido de investigación..."):
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.spinner("El agente está trabajando..."):
            try:
                respuesta_http = requests.post(
                    f"{API_BASE_URL}/ask",
                    params={"api_key": API_KEY},
                    json={"pregunta": prompt, "thread_id": st.session_state.thread_id, "auto_aprobar": False},
                    timeout=120,
                )
                respuesta_http.raise_for_status()
                respuesta = respuesta_http.json()
            except requests.RequestException as error:
                st.error(
                    "El agente no ha podido responder (el servicio puede estar "
                    f"caído o sobrecargado). Detalle: {error}"
                )
                st.stop()
        if respuesta.get("pendiente_hitl"):
            st.session_state.pendiente = {"respuesta": respuesta["respuesta"]}
        st.rerun()