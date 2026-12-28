FROM rust:1.94.0-bookworm@sha256:365468470075493dc4583f47387001854321c5a8583ea9604b297e67f01c5a4f AS compile
WORKDIR /app
COPY Cargo.toml Cargo.lock rust-toolchain.toml openapi.json ./
COPY src src
RUN cargo build --locked --release --no-default-features --bins

FROM debian:bookworm-slim@sha256:8fc23199a66929a35c183c2592c022cd5a99f07fd512fc0e1b9cee4b7329fe2c AS runtime
COPY --from=compile /app/target/release/api /app/target/release/voice /bin/
RUN mkdir /ledger && chown 65534:65534 /ledger
USER 65534:65534

FROM postgres:17.12-alpine@sha256:84962f84a57fd2e6333de040999ad81cb6497e10bbf428579955fec06c5db325 AS records
COPY migrations/*.sql /docker-entrypoint-initdb.d/
COPY deploy/server/lock.sql /docker-entrypoint-initdb.d/999_lock.sql

FROM postgres:17.12-alpine@sha256:84962f84a57fd2e6333de040999ad81cb6497e10bbf428579955fec06c5db325 AS receipts
COPY offline/checkpoint.sql /docker-entrypoint-initdb.d/001_receipts.sql
RUN echo 'alter role cs_checkpoint nologin;' > /docker-entrypoint-initdb.d/999_lock.sql

FROM alpine:3.24@sha256:f59abe656b692d901e184be3445e084786602108599d2a51d229c0f5a48c71bf AS gateway
RUN apk add --no-cache asterisk=22.9.0-r0
# No feature codes, fax, named ACLs, peer overrides or Stasis overrides.
RUN for module in features acl udptl pjproject stasis; do touch "/etc/asterisk/$module.conf"; done
COPY deploy/server/pbx/ /etc/asterisk/
USER asterisk
CMD ["asterisk","-f","-q"]

FROM node:24-alpine@sha256:deb5d6677935319519001805859a80efb24b45a7e9e291f574809f3b938eba6f AS site
WORKDIR /app
COPY web/package*.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN VITE_SERVER_PREP=1 npm run build
FROM nginx:alpine@sha256:25a0ee122bb000ec1286aa01f6dd34c8e01fb1a2c730e723398c513093cdc2c8 AS web
COPY --from=site /app/build /srv/site
COPY deploy/server/nginx.conf /etc/nginx/nginx.conf
USER nginx
ENTRYPOINT ["nginx","-g","daemon off;"]

FROM records AS pilotdb
COPY deploy/server/runtime/init.sh /docker-entrypoint-initdb.d/zz-runtime.sh
FROM receipts AS pilotreceipts
COPY deploy/server/runtime/init.sh /docker-entrypoint-initdb.d/zz-runtime.sh

FROM gateway AS pilotpbx
USER root
RUN apk add --no-cache python3 postgresql17-client && mkdir /ownership && chown asterisk /ownership
COPY deploy/server/runtime/*.conf /etc/asterisk/
COPY deploy/server/runtime/gateway.py /opt/gateway.py
USER asterisk
CMD ["python3","-IB","/opt/gateway.py"]

FROM web AS pilotweb
COPY deploy/server/runtime/nginx.cfg /etc/nginx/nginx.conf

FROM site AS pilotbrowser
RUN apk add --no-cache chromium openssl
COPY checks/pilot_browser.mjs /app/
ENTRYPOINT ["node","/app/pilot_browser.mjs"]

FROM pilotpbx AS pilotpeer
COPY offline/registrar.py /opt/registrar.py
ENV CS_DISPOSABLE_REGISTRAR=1
CMD ["python3","-IB","/opt/registrar.py"]

FROM site AS fullsite
RUN VITE_SERVER_PREP=0 VITE_SERVER_SITE=1 npm run build
FROM web AS siteweb
COPY --from=fullsite /app/build /srv/site
COPY deploy/server/runtime/site.cfg /etc/nginx/nginx.conf

FROM web AS closed

FROM pilotpbx AS inboundpbx
USER root
COPY deploy/server/runtime/inventory.py deploy/server/runtime/receive.py deploy/server/runtime/receive.inc gateway/control.py /opt/
RUN chmod 755 /opt/receive.py && printf '#include /tmp/receive.inc\n' > /etc/asterisk/extensions.conf && \
    for module in res_rtp_asterisk res_pjsip_pubsub res_pjsip_session res_pjsip_sdp_rtp \
        res_pjsip_caller_id chan_pjsip codec_ulaw codec_alaw res_timing_timerfd res_speech res_agi func_channel func_timeout \
        res_audiosocket app_audiosocket; do echo "load => $module.so" >> /etc/asterisk/modules.conf; done && \
    printf '[general]\nenable=no\n' >/etc/asterisk/cdr.conf && cp /etc/asterisk/cdr.conf /etc/asterisk/cel.conf
USER asterisk

FROM alpine:3.24@sha256:f59abe656b692d901e184be3445e084786602108599d2a51d229c0f5a48c71bf AS inboundrelay
RUN apk add --no-cache python3 py3-aiohttp ca-certificates
COPY deploy/server/runtime/inventory.py deploy/server/runtime/model_relay.py deploy/server/runtime/service_limits.py /opt/
ENTRYPOINT ["python3","-IuB","/opt/model_relay.py"]

FROM inboundrelay AS telegramrelay
COPY deploy/server/runtime/bot_transport.py /opt/bot_transport.py
ENTRYPOINT ["python3","-IuB","/opt/bot_transport.py"]

FROM closed AS defaultweb
