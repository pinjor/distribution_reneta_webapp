FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_DISABLE_PIP_VERSION_CHECK=1
ENV PIP_DEFAULT_TIMEOUT=60

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        postgresql-client \
        ca-certificates \
    && update-ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

# Use Tsinghua PyPI mirror first.
# Fall back to official PyPI if the mirror is unavailable.
RUN python -m pip install \
        --index-url https://pypi.tuna.tsinghua.edu.cn/simple \
        --trusted-host pypi.tuna.tsinghua.edu.cn \
        --prefer-binary \
        --no-cache-dir \
        --progress-bar off \
        --timeout 60 \
        --retries 2 \
        -r requirements.txt \
    || python -m pip install \
        --index-url https://pypi.org/simple \
        --trusted-host pypi.org \
        --trusted-host files.pythonhosted.org \
        --prefer-binary \
        --no-cache-dir \
        --progress-bar off \
        --timeout 60 \
        --retries 2 \
        -r requirements.txt

COPY . .

EXPOSE 8000

# Apply database migrations, then start the API (docker-compose.prod.yml overrides the command)
CMD ["sh", "-c", "alembic upgrade head && uvicorn main:app --host 0.0.0.0 --port 8000"]
