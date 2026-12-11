# Agente del TFM — API MLOps (PB3)

Despliegue del agente multiagente del PB2 (LangGraph + RAG) como un servicio web real:
API REST con FastAPI, persistencia en PostgreSQL, contenedor Docker y despliegue en Render.

## Arquitectura

```
Front (Streamlit) --HTTP--> API (FastAPI) --SQLModel--> PostgreSQL (Render)
                                  |
                                  +--> Agente LangGraph (supervisor + especialistas)
                                         |
                                         +--> RAG (ChromaDB) + Gemini + Semantic Scholar
```

- **`app.py`**: API REST (`/health`, `/ask`, `/approve`, `/threads/{id}/messages`).
- **`src/`**: el agente LangGraph (sin cambios de lógica respecto al PB2, salvo una
  corrección de compatibilidad del SDK y prompts más estrictos contra alucinaciones).
- **`rag/`**: indexado y recuperación sobre ChromaDB.
- **`front/streamlit_app.py`**: cliente HTTP puro — no importa nada de `src/`/`rag/`,
  solo llama a la API por HTTP.
- **`security.py`**: API key, rate limiting y logging de peticiones.
- **`src/db.py` / `src/models.py`**: conexión y modelos de PostgreSQL (`Conversation`, `Message`).

## Despliegue en producción

- **API en vivo**: https://agente-mlops.onrender.com
- **Swagger / documentación interactiva**: https://agente-mlops.onrender.com/docs
- El servicio corre en el plan gratuito de Render: si lleva un rato sin uso, la primera
  petición puede tardar 50s o más en responder (el contenedor estaba "dormido").

## Puesta en marcha en local

### 1. Clonar y crear entorno

```powershell
git clone https://github.com/nimart2002/agente-mlops.git
cd agente-mlops
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### 2. Variables de entorno

Copia `.env.example` a `.env` y rellena:

```
GEMINI_API_KEY=       # clave de la API de Gemini
API_KEY=              # clave propia para proteger la API (cualquier string)
DATABASE_URL=         # ver más abajo
CORS_ORIGINS=http://localhost:8501
ASK_TIMEOUT_SECONDS=300
RATE_LIMIT_PER_MINUTE=20
API_BASE_URL=http://127.0.0.1:8000   # usado solo por el front
```

**Sobre `DATABASE_URL` (PostgreSQL) en local:** en vez de levantar un contenedor Docker
(ver nota más abajo sobre la limitación de entorno), usamos directamente la **External
Database URL** de la instancia de PostgreSQL gestionada en Render, tal como permite el
enunciado ("Local: Postgres de verdad — un contenedor Docker, o la URL externa de Render
mientras desarrolláis"). Se obtiene desde el dashboard de Render, en la sección de la
base de datos → "Connections" → "External Database URL".

### 3. Construir el índice RAG

```powershell
python -m rag.cli --index
```

Reconstruye el índice de ChromaDB a partir de los documentos de `data/`. Es necesario
la primera vez (el índice no se versiona en git).

### 4. Arrancar la API

```powershell
python -m uvicorn app:app --reload
```

Swagger disponible en `http://127.0.0.1:8000/docs`.

### 5. Arrancar el front (opcional, en otra terminal)

```powershell
python -m streamlit run front/streamlit_app.py
```

## Docker

```
Dockerfile   -> imagen de la API (Python 3.12 + dependencias)
start.sh     -> construye el índice RAG si falta, luego arranca uvicorn en $PORT
.dockerignore -> excluye .env, .venv, .git, output/ (el índice no viaja en la imagen)
```

**Nota importante de entorno:** el desarrollo se ha hecho en un equipo Windows
corporativo sin permisos de administrador, lo que impide instalar Docker Desktop
(requiere habilitar la característica de Windows "Plataforma de máquina virtual",
que necesita permisos de administrador). Por tanto, `docker build` / `docker run` **no
se han podido probar en local** — se han validado directamente dejando que Render
construya y ejecute la imagen a partir del propio repositorio, que es donde se ha
confirmado que el build y el arranque funcionan correctamente (incluida la
construcción del índice RAG dentro del contenedor al arrancar).

## Variables de entorno en Render

Configuradas en el panel del Web Service (nunca en el repo):
`GEMINI_API_KEY`, `API_KEY`, `DATABASE_URL` (Internal o External Database URL de la
misma instancia de Postgres), `CORS_ORIGINS`, `ASK_TIMEOUT_SECONDS`, `RATE_LIMIT_PER_MINUTE`.

## Más documentación

Ver `entregables/informe_decisiones.md` para el detalle de arquitectura, qué persiste
en Postgres frente a qué se pierde al reiniciar, prueba de persistencia tras un
redeploy real, conclusiones de coste/arquitectura y CI/CD, y los fallos reales
encontrados durante el desarrollo.