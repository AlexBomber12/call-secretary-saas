FROM rust:1.94.0-bookworm AS compile
WORKDIR /app
COPY Cargo.toml Cargo.lock rust-toolchain.toml openapi.json ./
COPY src src
RUN cargo build --features sandbox --locked --release

FROM debian:bookworm-slim AS runtime
COPY --from=compile /app/target/release/api /app/target/release/voice /bin/
RUN mkdir /ledger && chown 65534:65534 /ledger
USER 65534:65534

FROM postgres:17.12-alpine AS db
COPY migrations/*.sql /docker-entrypoint-initdb.d/
COPY offline/seed.sql /docker-entrypoint-initdb.d/900_seed.sql
COPY offline/roles.sh /docker-entrypoint-initdb.d/999_roles.sh

FROM postgres:17.12-alpine AS witness
COPY offline/checkpoint.sql /docker-entrypoint-initdb.d/001-witness.sql
COPY offline/checkpoint.sh /docker-entrypoint-initdb.d/002-writer.sh

FROM alpine:3.24 AS peer
RUN apk add --no-cache python3 py3-aiohttp py3-jwt py3-cryptography
COPY offline/peer.py offline/smtp_peer.py offline/product_link.py /offline/

FROM alpine:3.24 AS pbx
RUN apk add --no-cache asterisk=22.9.0-r0 espeak-ng python3
COPY gateway /gateway
COPY offline/registrar.py /offline/
CMD ["sh","/gateway/start.sh"]

FROM alpine:3.24 AS test
RUN apk add --no-cache py3-requests espeak-ng sipp
COPY checks /checks
COPY offline/product_link.py offline/product_broker.py offline/sufficiency.py /checks/
COPY src/context.json src/sufficiency.json src/native.json src/turn.txt /src/

FROM node:24-alpine AS site
WORKDIR /app
COPY web/package*.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run check && npm run build
FROM nginx:alpine AS web
RUN apk add --no-cache openssl
COPY --from=site /app/build /usr/share/nginx/html
COPY offline/nginx.conf /etc/nginx/conf.d/default.conf
CMD ["sh","-ec","openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj /CN=localhost -addext subjectAltName=DNS:localhost -keyout /tmp/key -out /tmp/cert 2>/dev/null && exec nginx -g 'daemon off;'"]
