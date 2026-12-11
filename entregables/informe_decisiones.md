# Informe de decisiones — PB3 (MLOps)

## 1. Diagrama del sistema

```
┌─────────────────┐      HTTP       ┌──────────────────┐
│ Front (Streamlit)│ ───────────────▶│  API (FastAPI)   │
│ cliente HTTP puro│◀─────────────── │  app.py          │
└─────────────────┘                  └─────────┬────────┘
                                                │
                        ┌───────────────────────┼───────────────────────┐
                        ▼                       ▼                       ▼
              ┌──────────────────┐   ┌─────────────────────┐  ┌──────────────────┐
              │ PostgreSQL        │   │ Agente LangGraph     │  │ security.py      │
              │ (Render managed)  │   │ supervisor+           │  │ api_key, rate    │
              │ Conversation,     │   │ especialistas+        │  │ limit, logging   │
              │ Message           │   │ sintetizar+HITL       │  └──────────────────┘
              └──────────────────┘   └──────────┬───────────┘
                                                 │
                                   ┌─────────────┼─────────────┐
                                   ▼             ▼             ▼
                            ┌───────────┐ ┌─────────────┐ ┌──────────────┐
                            │ RAG        │ │ Gemini API  │ │ Semantic      │
                            │ ChromaDB   │ │ (LLM)       │ │ Scholar API   │
                            └───────────┘ └─────────────┘ └──────────────┘
```

Despliegue: el front puede correr en local o donde se quiera (cliente HTTP puro); la
API corre como Web Service Docker en Render; Postgres es una instancia gestionada de
Render; el resto son servicios externos consumidos por el agente.
(Nota: el diagrama anterior ha sido generado con la ayuda de la IA)

## 2. Contrato público / privado

| Ruta | Autenticación | Rate limit | Timeout |
|---|---|---|---|
| `GET /health` | **Pública** (sin `api_key`) | No | No |
| `POST /ask` | `api_key` (query param) | 20 req/min por IP | 300s (`asyncio.wait_for`) |
| `POST /approve` | `api_key` | 20 req/min por IP | 300s |
| `GET /threads/{id}/messages` | `api_key` | 20 req/min por IP | No |

`/health` se deja pública a propósito: la usa el propio Render (y cualquier monitor
externo) para comprobar que el servicio está vivo, sin necesidad de credenciales.
Las demás rutas, al tocar el agente o los datos de conversación, exigen `api_key`.
Se demostraron en local y en producción los tres códigos de error relevantes:
`401` (key ausente/incorrecta), `429` (límite superado) y `504` (timeout superado).

## 3. Qué sobrevive a un reinicio y qué no

**Sobrevive (vive en PostgreSQL):** las tablas `conversation` y `message` — el
historial completo de cada `thread_id` (quién dijo qué y cuándo). Verificado
explícitamente: tras reiniciar el proceso de `uvicorn` en local, y tras un
**redeploy real en Render** (contenedor destruido y sustituido por uno nuevo),
`GET /threads/{id}/messages` siguió devolviendo intacto un mensaje creado en el
contenedor anterior (mismo `created_at`, mismo contenido — ver sección 4).

**No sobrevive (vive solo en memoria del proceso):** el checkpoint interno de
LangGraph (`MemorySaver`), que guarda en qué nodo del grafo está un turno y qué
plan propuso el supervisor durante la pausa de HITL. Si el proceso se reinicia
con un turno pendiente de aprobación, ese turno queda huérfano: el historial en
Postgres seguiría mostrando la pregunta, pero `/approve` ya no encontraría el
estado del grafo para resolverla, porque `MemorySaver` no persiste a disco.
Es una limitación conocida y esperada por diseño (no un bug), consecuencia
directa de usar un checkpointer en memoria en vez de uno persistente. Mejora
futura: sustituir `MemorySaver` por un checkpointer de PostgreSQL
(`langgraph-checkpoint-postgres`), que permitiría retomar turnos pendientes de
HITL incluso después de un reinicio.

## 4. Prueba de vida

1. Turno creado en Render con `thread_id=render-test-1`, pregunta "¿Qué es un
   esquema?", aprobado automáticamente (`auto_aprobar: true`). Guardado en
   Postgres con `created_at: 2026-12-11T09:31:43Z`.
2. Se hizo un commit con prompts más estrictos para el especialista de
   bibliografía (sección 7, fallo 1) y se empujó a `main`.
3. Render disparó un **redeploy real**: build de la imagen Docker desde cero,
   contenedor anterior destruido, contenedor nuevo arrancado (reconstruyendo
   el índice RAG en el proceso, visible en los logs: *"Índice construido en
   ChromaDB: 362 chunks (desde 56 documentos)"*).
4. Tras el redeploy, `GET /threads/render-test-1/messages` se volvió a
   consultar: devolvió el mismo mensaje exacto del paso 1, con el mismo
   `created_at`, a pesar de que el contenedor que lo generó ya no existía.

Conclusión verificada: el estado de la aplicación que importa (el historial de
conversación) es independiente del ciclo de vida de cualquier contenedor
concreto — justo el objetivo de sacar la persistencia del proceso a una base
de datos externa.

## 5. Conclusiones de arquitectura y coste

**Piezas del sistema:** front (sin estado, cliente HTTP), API (sin estado,
Docker en Render), Postgres (con estado, gestionado por Render), LLM y
Semantic Scholar (servicios externos de pago por uso).

**Limitación real detectada:** en el plan gratuito de Render, el contenedor
"duerme" tras un rato de inactividad, y la primera petición después puede
tardar 50 segundos o más en responder (lo vimos directamente al probar la API
desplegada). Además, como el disco del contenedor es efímero y el índice RAG
no se incluye en la imagen (para no depender de tener `GEMINI_API_KEY` en
tiempo de build), **cada contenedor nuevo reconstruye el índice desde cero al
arrancar** — un coste de tiempo y de llamadas a la API de embeddings que se
repite en cada redeploy y en cada "despertar" tras dormir.

## 6. Conclusiones de CI/CD

**Qué se comprobaría antes de cada deploy:** de momento no hay una suite de
tests automatizada; lo mínimo razonable antes de fusionar a `main` sería un
smoke test de `/health` y un `/ask` con una pregunta fija y aserciones básicas
(código 200, `done=true` o `pendiente_hitl=true`), más un lint/typecheck. No
se ha implementado en este proyecto por límite de tiempo — queda como mejora
pendiente explícita.

**Dónde viven los secretos:** nunca en el repositorio (confirmado: `.env` está
en `.gitignore` desde el principio, y se verificó con `git status` antes de
cada commit). En local viven en `.env` (no versionado); en producción, en el
panel de variables de entorno del Web Service de Render.

**Cómo funcionan deploy y rollback:** Render hace auto-deploy en cada push a
`main` — se observó en vivo varias veces durante este proyecto (cada commit
disparó un build y redeploy automático). Un rollback se haría revirtiendo el
commit problemático (nuevo push, nuevo auto-deploy) o, más rápido, usando la
función de Render de volver manualmente a un deploy anterior desde su
historial, sin tocar el repositorio.

**Separación dev/prod:** es la limitación más clara de este proyecto: tanto
el desarrollo local como la API desplegada en Render apuntan a la **misma**
instancia de PostgreSQL. En un entorno real se usarían bases de datos
separadas (al menos dev/staging vs. producción), para que las pruebas locales
nunca puedan tocar datos reales de producción.

## 7. Tres fallos reales encontrados

**Fallo 1 — Alucinación parcial dentro de una respuesta correctamente
anclada.** El especialista de bibliografía, aun recuperando contenido real del
corpus vía RAG, añadía frases de relleno no presentes en ningún documento
(confirmado con `grep` sobre `data/`, sin resultados). Diagnóstico: el prompt
original solo decía "nunca inventes contenido de los papers", sin prohibir
explícitamente añadir generalizaciones propias. Fix: se reforzaron los
prompts de `nodo_bibliografia` y `nodo_sintetizar` para exigir citar
únicamente lo recuperado y declarar explícitamente los huecos no cubiertos en
vez de rellenarlos. Verificado antes/después en producción: la respuesta
posterior al fix se contrastó contra `data/Spens(2023).pdf` y coincidía casi
palabra por palabra con el original en inglés ("schemas are rules or priors
... for reconstructing").

**Fallo 2 — Incompatibilidad de versión del SDK de Gemini.** El código del
PB2, que funcionaba con `types.Content(role="tool", ...)` para devolver el
resultado de una tool al modelo, falló en este proyecto con
`400 INVALID_ARGUMENT: Role 'tool' is not supported` — la versión instalada
de `google-genai` en el nuevo entorno ya no acepta ese rol. Fix: cambiar a
`role="user"`. Lección: fijar versiones exactas de dependencias (`==`) en
`requirements.txt` evitaría este tipo de rotura silenciosa entre entornos.

**Fallo 3 — Error transitorio de Gemini sin reintento, con propagación
descontrolada.** Una respuesta `503 UNAVAILABLE` ("high demand") de Gemini
durante la tarea del especialista de bibliografía no se capturaba en ningún
sitio: la excepción llegaba sin control hasta el cliente, que recibía una
respuesta vacía y rompía con `JSONDecodeError`. Fix de dos capas: (a)
reintento con backoff (3 intentos, espera creciente) en la llamada interna del
especialista ante 429/503; (b) manejo defensivo en el front
(`try/except requests.RequestException` + `st.error`) para que un fallo del
backend nunca rompa la interfaz con un traceback crudo. Se demostró en vivo
que el segundo parche funciona: forzando un timeout de 1s se obtuvo un
`504` mostrado correctamente como mensaje de error en el front, en vez de un
crash.