# Face Match Service container image.
# Both models are downloaded and checksum-verified at build time, so the
# container starts without network access.
FROM python:3.15-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY scripts/download_models.py scripts/download_models.py
RUN python scripts/download_models.py

COPY app app

RUN useradd --create-home --uid 10001 face \
    && mkdir -p /app/data \
    && chown face:face /app/data
USER face

VOLUME ["/app/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"]

# Inside the container the service must listen on all interfaces. Publish the
# port as 127.0.0.1:8000:8000 (or not at all) so it stays private on the host.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
