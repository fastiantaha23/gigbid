# Single-container deploy for free hosts (Render / Railway / Fly.io): built UI + API + inline worker
# + MCP servers in-process + the GigSim stand-in on an internal port. Open profile, no GPU, no paid API.
FROM node:20-alpine AS web
WORKDIR /web
COPY apps/web/package.json apps/web/package-lock.json ./
RUN npm ci
COPY apps/web ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 WORKER_MODE=inline MCP_TRANSPORT=memory \
    GIGSIM_BASE_URL=http://127.0.0.1:8081 PORT=8000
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
COPY --from=web /web/dist apps/web/dist
COPY infra/docker/start.sh /start.sh
ARG PRELOAD_MODELS=0
RUN pip install . && chmod +x /start.sh && if [ "$PRELOAD_MODELS" = "1" ]; then python -c "from fastembed import TextEmbedding; \
from fastembed.rerank.cross_encoder import TextCrossEncoder; TextEmbedding('BAAI/bge-small-en-v1.5'); TextCrossEncoder('Xenova/ms-marco-MiniLM-L-6-v2')"; fi
EXPOSE 8000
CMD ["/start.sh"]
