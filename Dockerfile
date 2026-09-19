FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VANTAGE_ENV=prod \
    VANTAGE_STORAGE=sqlite \
    VANTAGE_DB_PATH=/data/vantageos.db \
    VANTAGE_API_HOST=0.0.0.0 \
    VANTAGE_API_PORT=8000

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY multimodal_os.py vantageos.py ./
COPY src ./src

RUN pip install --no-cache-dir ".[api]" && mkdir -p /data

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"

CMD ["python", "-m", "vantageos", "serve", "--host", "0.0.0.0", "--port", "8000"]
