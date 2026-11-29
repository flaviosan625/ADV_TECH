"""Ponto de entrada FastAPI para o ADV_TECH."""

from __future__ import annotations

from fastapi import FastAPI

from adv_tech import __version__

app = FastAPI(
    title="ADV_TECH API",
    version=__version__,
    description="Microserviços de revisão de CCBs e cancelamento de seguro prestamista.",
)


@app.get("/api/v1/health")
def health_check() -> dict[str, str]:
    """Verifica disponibilidade básica da API."""
    return {"status": "ok", "version": __version__}
