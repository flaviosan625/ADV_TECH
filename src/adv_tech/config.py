"""Carregamento centralizado de configurações e catálogos YAML."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def _resolve_config_dir() -> Path:
    env_dir = os.getenv("ADV_TECH_CONFIG_DIR")
    if env_dir:
        return Path(env_dir)
    return PROJECT_ROOT / "config"


CONFIG_DIR = _resolve_config_dir()


def _default_temp_dir() -> str:
    return str(Path(tempfile.gettempdir()) / "adv_tech")


class Settings(BaseSettings):
    """Configurações de ambiente do projeto ADV_TECH."""

    adv_tech_env: str = "development"
    adv_tech_api_key: str = ""
    adv_tech_log_level: str = "INFO"
    adv_tech_max_upload_mb: int = 50
    adv_tech_redact_pii: bool = True
    adv_tech_temp_dir: str = Field(default_factory=_default_temp_dir)

    database_url: str = "sqlite:///./adv_tech_dev.db"
    redis_url: str = "redis://localhost:6379/0"

    anthropic_api_key: str = ""
    gemini_api_key: str = ""
    openai_api_key: str = ""

    google_sheets_spreadsheet_id: str = ""
    zapsign_api_token: str = ""
    datajud_api_key: str = ""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


def load_yaml_catalog(filename: str) -> dict[str, Any]:
    """Lê um arquivo YAML do diretório config/."""
    path = _resolve_config_dir() / filename
    if not path.exists():
        raise FileNotFoundError(f"Catálogo não encontrado: {path}")
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return data or {}
