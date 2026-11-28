# One image for every Python service (api, worker, mcp servers, gigsim stand-in); the service
# picks its command in docker-compose.yml.
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
COPY pyproject.toml ./
COPY agent agent
COPY rag rag
COPY mcp_servers mcp_servers
COPY apps/api apps/api
COPY apps/__init__.py apps/__init__.py
COPY worker worker
COPY evals evals
COPY sim sim
COPY scripts scripts
COPY data/personas data/personas
COPY data/policy_pack data/policy_pack
RUN pip install ".[postgres]" && python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5')" || true
RUN useradd -m app && mkdir -p /app/data/processed && chown -R app /app
USER app
EXPOSE 8000
CMD ["uvicorn", "apps.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
