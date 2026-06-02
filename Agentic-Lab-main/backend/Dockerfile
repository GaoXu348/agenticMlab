FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app

WORKDIR /app

# 不装系统包：psycopg2-binary / asyncpg 都用 manylinux wheel，无需编译。
# 想要 curl 之类调试工具时，再用一行 RUN apt-get install -y curl 单独加。

COPY backend/pyproject.toml /app/pyproject.toml
RUN python -c "import subprocess, sys, tomllib; deps = tomllib.load(open('/app/pyproject.toml', 'rb'))['project']['dependencies']; subprocess.check_call([sys.executable, '-m', 'pip', 'install', *deps])"

COPY backend /app

# EasyAgent reads model config from this file when EA_DEFAULT_CONFIG is set.
ENV EA_DEFAULT_CONFIG=/app/easyagent.yaml

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
