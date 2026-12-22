ARG BUILD_FROM=ghcr.io/home-assistant/amd64-base-python:3.13-alpine3.21

FROM node:22-alpine AS frontend-builder
WORKDIR /frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM ${BUILD_FROM}
WORKDIR /app

RUN python3 -m venv /opt/venv
COPY backend/requirements.txt ./
RUN /opt/venv/bin/pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
COPY --from=frontend-builder /frontend/dist ./static
COPY run.sh /run.sh
RUN chmod a+x /run.sh

ENV STATIC_DIR=/app/static
EXPOSE 8099

CMD ["/run.sh"]
