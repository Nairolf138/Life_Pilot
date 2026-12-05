FROM ghcr.io/astral-sh/uv:0.13.9@sha256:d3b601f0c7b118bc1753febf7c41cc80981df678445e0254284eecf84db79a7d AS uv
FROM python:3.12.14-slim-bookworm@sha256:392307d22300de8b5986851a12d9176dfc0fc073e65bf6523ebd7dcbeb23564e
WORKDIR /srv/api
ENV PATH="/srv/api/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
COPY apps/api/pyproject.toml apps/api/uv.lock ./
RUN --mount=from=uv,source=/uv,target=/bin/uv uv sync --locked --no-dev --no-install-project --no-cache
COPY --chown=nobody:nogroup apps/api/app ./app
COPY --chown=nobody:nogroup database /srv/database
RUN mkdir /tmp/lifepilot-documents && chown nobody:nogroup /tmp/lifepilot-documents
COPY --chmod=755 apps/api/start.sh ./start.sh
USER nobody
EXPOSE 8000
CMD ["./start.sh"]
