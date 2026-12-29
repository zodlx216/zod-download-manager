# Stage 1: Build native Rust core (zdm-core)
FROM rust:1-slim AS rust-builder
WORKDIR /src/core-rust
COPY core-rust/Cargo.toml core-rust/Cargo.lock ./
COPY core-rust/src ./src
RUN cargo build --release

# Stage 2: Minimal Python 3.12 runtime image for servers & NAS
FROM python:3.12-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/zdm
COPY --from=rust-builder /src/core-rust/target/release/zdm-core /opt/zdm/bin/zdm-core
COPY backend-python ./backend-python
COPY frontend-web ./frontend-web
COPY plugins ./plugins
COPY assets ./assets
COPY scripts/zdm-cli.sh ./scripts/zdm-cli.sh

RUN chmod +x /opt/zdm/bin/zdm-core /opt/zdm/scripts/zdm-cli.sh \
    && ln -sf /opt/zdm/scripts/zdm-cli.sh /usr/local/bin/zdm \
    && mkdir -p /data /downloads

ENV ZDM_DATA_DIR=/data \
    ZDM_DOWNLOADS_DIR=/downloads \
    ZDM_NO_IDLE_EXIT=1 \
    ZDM_LAN_ENABLED=1 \
    ZDM_LAN_PORT=8765 \
    ZDM_LAN_PIN=246810

VOLUME ["/data", "/downloads"]
EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD curl -fsS http://127.0.0.1:${ZDM_LAN_PORT}/remote/manifest.webmanifest >/dev/null || exit 1

ENTRYPOINT ["python3", "/opt/zdm/backend-python/server.py", "--no-window", "--no-idle-exit", "--data", "/data", "--downloads", "/downloads"]
