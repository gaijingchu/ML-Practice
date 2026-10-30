FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.10.10 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml ./
RUN uv sync --no-dev --no-install-project
COPY app app
COPY static static
COPY harness harness
EXPOSE 8000
CMD ["uv", "run", "--no-dev", "flask", "--app", "app.main", "run", \
     "--host", "0.0.0.0", "--port", "8000"]
