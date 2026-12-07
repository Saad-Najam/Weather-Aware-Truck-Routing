# --- build the React app ---
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
# vite.config.ts writes into ../backend for local dev; override for the container build
RUN npm run build -- --outDir /web/dist --emptyOutDir

# --- Django API + static React build served by WhiteNoise ---
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ .
COPY --from=web /web/dist ./frontend_dist
ENV PORT=8000
EXPOSE 8000
# One worker + threads: requests are I/O bound on third-party APIs, and a single process
# shares the in-memory cache (weather/route lookups) between all requests.
CMD gunicorn config.wsgi --bind 0.0.0.0:${PORT} --workers 1 --threads 8 --timeout 120
