FROM node:22-bookworm-slim AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY index.html vite.config.js ./
COPY src ./src
COPY public ./public
RUN npm run build

FROM python:3.12-slim-bookworm
WORKDIR /app
COPY --from=build /app/dist ./dist
COPY server.py backup_db.py pilot_check.py ./

RUN mkdir -p /data && chown 10001:10001 /data
ENV GARAGELOG_DB=/data/garage.sqlite3
ENV PYTHONUNBUFFERED=1

USER 10001:10001
CMD ["python", "server.py"]
