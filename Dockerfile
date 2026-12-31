# ---- appointments-api ----
FROM python:3.15-slim

LABEL org.opencontainers.image.source=https://github.com/KlebersonDuarte/appointments-api \
      org.opencontainers.image.licenses=Apache-2.0

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATABASE_URL=sqlite:////data/appointments.db

WORKDIR /app

# Dependencies first, so Docker reuses this layer while only the code changes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# Never run as root inside the container
RUN useradd --uid 1000 --create-home appuser && mkdir /data && chown appuser /data
USER 1000

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health').status == 200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
