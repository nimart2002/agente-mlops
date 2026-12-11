#!/bin/sh
set -e

if [ ! -d "output/chroma_db" ] || [ -z "$(ls -A output/chroma_db 2>/dev/null)" ]; then
  echo "Construyendo índice RAG (primer arranque de este contenedor)..."
  python -m rag.cli --index
else
  echo "Índice RAG ya presente, se omite la construcción."
fi

exec uvicorn app:app --host 0.0.0.0 --port "${PORT:-8000}"