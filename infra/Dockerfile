FROM node:22.22.0-bookworm-slim AS frontend
WORKDIR /build
COPY apps/web/ .
RUN npm ci && npm run build

FROM python:3.13.12-slim
WORKDIR /app
RUN useradd --create-home --uid 10001 astra && mkdir -p /data && chown astra:astra /data
COPY requirements-api.txt requirements-sandbox.txt ./
RUN pip install --no-cache-dir -r requirements-api.txt -r requirements-sandbox.txt psycopg[binary]==3.3.2 redis==7.1.0
COPY astra astra
COPY services services
COPY packages packages
COPY --from=frontend /build/dist apps/web/dist
USER astra
CMD ["python", "-m", "uvicorn", "services.api.app:app", "--host", "0.0.0.0", "--port", "8766"]

