FROM node:24-slim AS web
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY web web
COPY cowork/agent.md cowork/agent.md
RUN npx vite build web

FROM python:3.14-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PORT=8080 \
    COOKIE_SECURE=true \
    # Cloud Run's own proxy reaches us from this range. Trusting only it means the visitor's address is
    # the one Google added, not one the visitor typed into X-Forwarded-For.
    FORWARDED_ALLOW_IPS=169.254.0.0/16
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY galla galla
COPY --from=web /app/web/dist web/dist
RUN useradd --no-create-home galla
USER galla
# exec, so uvicorn gets Cloud Run's stop signal. One worker, because the limits are kept in memory.
CMD ["sh", "-c", "exec uvicorn galla.main:app --host 0.0.0.0 --port $PORT --workers 1"]
