FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    ADV_TECH_CONFIG_DIR=/app/config \
    ADV_TECH_TEMP_DIR=/tmp/adv_tech

WORKDIR /app

RUN useradd --create-home --shell /bin/bash appuser \
    && mkdir -p /tmp/adv_tech \
    && chown -R appuser:appuser /app /tmp/adv_tech

COPY pyproject.toml README.md ./
COPY src ./src
COPY config ./config
COPY templates ./templates
COPY scripts ./scripts

RUN pip install --upgrade pip \
    && pip install . \
    && python scripts/check_no_mupdf.py

USER appuser

EXPOSE 8000

CMD ["uvicorn", "adv_tech.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
