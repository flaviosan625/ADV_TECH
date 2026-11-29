"""Testes estruturais e de compliance do setup inicial (Issue #12)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from fastapi.testclient import TestClient

from adv_tech.api.celery_app import celery_app
from adv_tech.api.main import app
from adv_tech.config import CONFIG_DIR, Settings, load_yaml_catalog


def _load_anti_mupdf_main():
    script_path = Path(__file__).resolve().parent.parent / "scripts" / "check_no_mupdf.py"
    spec = importlib.util.spec_from_file_location("check_no_mupdf", script_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.main


def test_no_mupdf_installed() -> None:
    """Garante que nenhum pacote MuPDF/fitz está disponível no ambiente."""
    for mod in ("fitz", "pymupdf", "mupdf"):
        assert importlib.util.find_spec(mod) is None


def test_anti_mupdf_script() -> None:
    """Executa o script oficial anti-MuPDF e exige retorno 0."""
    check_main = _load_anti_mupdf_main()
    assert check_main() == 0


def test_catalogs_exist_and_parse() -> None:
    """Valida que os catálogos YAML multi-financeiras carregam corretamente."""
    for name in ("bacen_series.yaml", "sinonimos_encargos.yaml", "instituicoes.yaml"):
        assert (CONFIG_DIR / name).exists()
        data = load_yaml_catalog(name)
        assert isinstance(data, dict) and len(data) > 0


def test_settings_and_celery_app_load() -> None:
    """Valida carregamento de configurações e app Celery."""
    settings = Settings()
    assert settings.adv_tech_max_upload_mb == 50
    assert Path(settings.adv_tech_temp_dir).name == "adv_tech"
    assert celery_app.main == "adv_tech"


def test_health_endpoint() -> None:
    """Valida o endpoint de saúde da API FastAPI."""
    client = TestClient(app)
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
