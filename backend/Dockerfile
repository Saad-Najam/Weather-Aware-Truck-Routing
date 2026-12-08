# API-only image for Railway (set the service's Root Directory to "backend").
# The React app is deployed separately (Vercel), so no Node stage here.
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Railway injects $PORT. One worker + threads: requests are I/O bound on third-party APIs, and a single
# process shares the in-memory cache (weather/route lookups) between all requests.
CMD gunicorn config.wsgi --bind 0.0.0.0:${PORT:-8000} --workers 1 --threads 8 --timeout 120
