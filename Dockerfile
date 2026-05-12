# syntax=docker/dockerfile:1.7
ARG PYTHON_VERSION=3.12

# ---------- build stage ----------
FROM python:${PYTHON_VERSION}-slim AS builder

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /build

RUN pip install --upgrade pip build wheel

COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN python -m build --wheel --outdir /wheels

# ---------- runtime stage ----------
FROM python:${PYTHON_VERSION}-slim AS runtime

ARG APP_USER=hunter
ARG APP_UID=10001

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PLAYWRIGHT_BROWSERS_PATH=/opt/playwright

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
        ca-certificates \
        libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 \
        libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 \
        libgbm1 libpango-1.0-0 libcairo2 libasound2 \
 && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --uid ${APP_UID} ${APP_USER}

COPY --from=builder /wheels /wheels
RUN pip install --no-cache-dir /wheels/*.whl \
 && python -m playwright install chromium \
 && chown -R ${APP_USER}:${APP_USER} ${PLAYWRIGHT_BROWSERS_PATH} \
 && rm -rf /wheels

USER ${APP_USER}
WORKDIR /home/${APP_USER}

ENTRYPOINT ["spotify-hunter"]
CMD ["--help"]
