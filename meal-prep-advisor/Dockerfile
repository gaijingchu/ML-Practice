FROM node:22-bookworm-slim AS agent-tools
RUN npm install --global --prefix /opt/agent-tools \
    @openai/codex@0.170.0 @playwright/mcp@0.0.86

FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends curl chromium \
    && rm -rf /var/lib/apt/lists/*
COPY --from=agent-tools /usr/local/bin/node /usr/local/bin/node
COPY --from=agent-tools /opt/agent-tools /opt/agent-tools
ENV PATH="/opt/agent-tools/bin:${PATH}"
COPY --from=ghcr.io/astral-sh/uv:0.10.10 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml ./
RUN uv sync --no-dev --no-install-project
COPY app app
COPY static static
COPY harness harness
COPY PREFERENCES.md .
EXPOSE 8000
CMD ["uv", "run", "--no-dev", "flask", "--app", "app.main", "run", \
     "--host", "0.0.0.0", "--port", "8000"]
