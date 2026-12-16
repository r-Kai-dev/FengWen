# docker build --no-cache -t pi-agent:fengwen .

FROM docker.io/library/node:24-trixie-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    git \
    ca-certificates \
    fd-find \
    ripgrep \
    && ln -s "$(command -v fdfind)" /usr/local/bin/fd \
    && rm -rf /var/lib/apt/lists/*

RUN npm install -g --ignore-scripts @earendil-works/pi-coding-agent

RUN mkdir -p /workspace && chown node:node /workspace

COPY --chmod=755 entrypoint.sh /usr/local/bin/entrypoint.sh

# uv (pin a version in real use, e.g. :0.8.x)
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

ENV UV_PYTHON_PREFERENCE=only-managed \
    UV_CACHE_DIR=/home/node/.cache/uv \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/home/node/.venv \
    PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright

# --- root steps: system libs for Chromium ---
# npm's cache goes to /tmp so root doesn't leave root-owned files under /home/node
RUN npm_config_cache=/tmp/npm-cache npx -y playwright install-deps chromium \
    && rm -rf /tmp/npm-cache /var/lib/apt/lists/* \
    && mkdir -p /opt/ms-playwright \
    && chown node:node /opt/ms-playwright

# --- unprivileged steps ---
USER node
WORKDIR /workspace

RUN uv python install 3.12
RUN npx -y playwright install chromium

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
CMD ["pi"]
