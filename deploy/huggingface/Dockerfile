# Hugging Face Space: builds GigBid straight from the public GitHub repo (no code copied here).
FROM node:20-alpine AS web
RUN apk add --no-cache git && git clone --depth 1 https://github.com/fastiantaha23/gigbid /src
WORKDIR /src/apps/web
RUN npm ci && npm run build

FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
RUN useradd -m -u 1000 user
WORKDIR /app
COPY --from=web --chown=user /src /app
COPY --from=web --chown=user /src/apps/web/dist /app/apps/web/dist
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 WORKER_MODE=inline MCP_TRANSPORT=memory \
    GIGSIM_BASE_URL=http://127.0.0.1:8081 PORT=7860 HOME=/home/user HF_HOME=/home/user/.cache
RUN pip install . && chmod +x infra/docker/start.sh && mkdir -p data/processed && chown -R user /app
USER user
RUN python -c "from fastembed import TextEmbedding; from fastembed.rerank.cross_encoder import TextCrossEncoder; TextEmbedding('BAAI/bge-small-en-v1.5'); TextCrossEncoder('Xenova/ms-marco-MiniLM-L-6-v2')"
EXPOSE 7860
CMD ["infra/docker/start.sh"]
