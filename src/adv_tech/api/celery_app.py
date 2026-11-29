"""Instância Celery para processamento assíncrono de PDFs e pipelines (Issue #17/#18)."""

from __future__ import annotations

from celery import Celery

from adv_tech.config import Settings

settings = Settings()

celery_app = Celery(
    "adv_tech",
    broker=settings.redis_url,
    backend=settings.redis_url,
)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="America/Sao_Paulo",
    enable_utc=True,
)
