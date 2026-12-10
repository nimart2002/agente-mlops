"""Cliente LLM compartido para el grafo del agente (supervisor,
especialistas, sintetizador).

Centralizado aquí por el mismo motivo que rag/client.py: evitar crear un
ChatGoogleGenerativeAI distinto en cada nodo del grafo.
"""

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from config import AGENT_MODEL, AGENT_TEMPERATURE, GEMINI_API_KEY

_llm: ChatGoogleGenerativeAI | None = None


def get_llm() -> ChatGoogleGenerativeAI:
    global _llm
    if _llm is None:
        if not GEMINI_API_KEY:
            raise RuntimeError("Falta GEMINI_API_KEY. Copia .env.example a .env y rellénala.")
        _llm = ChatGoogleGenerativeAI(
            model=AGENT_MODEL,
            google_api_key=GEMINI_API_KEY,
            temperature=AGENT_TEMPERATURE,
        )
    return _llm


def invocar(system: str, human: str) -> str:
    """Llama al LLM con un system prompt + un mensaje humano y devuelve texto.

    Algunos modelos (Gemini con "thinking") devuelven `.content` como una
    lista de bloques [{"type": "text", "text": "...", ...}] en vez de un
    string plano. Aquí extraemos solo el texto real de cada bloque.
    """
    mensajes = [SystemMessage(content=system), HumanMessage(content=human)]
    contenido = get_llm().invoke(mensajes).content

    if isinstance(contenido, str):
        return contenido

    if isinstance(contenido, list):
        partes = []
        for bloque in contenido:
            if isinstance(bloque, str):
                partes.append(bloque)
            elif isinstance(bloque, dict) and "text" in bloque:
                partes.append(bloque["text"])
        return "".join(partes)

    return str(contenido)