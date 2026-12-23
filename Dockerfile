# One container: Node builds the website, then Python serves it together with the API.
FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
# Shows a "Read the code" link in the footer when it's set.
ARG VITE_REPOSITORY=""
RUN VITE_REPOSITORY="$VITE_REPOSITORY" npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY payfence ./payfence
COPY bench/results ./bench/results
COPY --from=web /web/dist ./web/dist

# The app only ever writes to data/, and doesn't run as root.
RUN useradd --system --uid 10001 --no-create-home app && mkdir data && chown app data
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s \
  CMD python -c "import os, urllib.request as u; u.urlopen(f'http://127.0.0.1:{os.getenv(\"PORT\", \"8000\")}/api/health', timeout=4)"
CMD ["sh", "-c", "exec uvicorn payfence.app:create_app --factory --host 0.0.0.0 --port ${PORT:-8000}"]
