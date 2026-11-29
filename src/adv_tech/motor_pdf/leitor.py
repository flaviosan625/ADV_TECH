"""Interfaces do Motor PDF sem MuPDF (Issue #13)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


class ResultadoPagina(BaseModel):
    """Representação extraída de uma página de PDF."""

    numero: int
    texto: str
    tabelas: list[list[list[str | None]]] = Field(default_factory=list)
    tem_texto: bool
    imagem_path: str | None = None


class ResultadoPDF(BaseModel):
    """Resultado consolidado da leitura de um PDF."""

    total_paginas: int
    tipo: Literal["digital", "escaneado", "misto"]
    criptografado: bool = False
    paginas: list[ResultadoPagina] = Field(default_factory=list)


def ler_pdf(caminho: str | Path, senha: str | None = None, dpi: int = 200) -> ResultadoPDF:
    """Lê texto/tabelas ou rasteriza páginas escaneadas (a implementar na Issue #13)."""
    raise NotImplementedError("Implementação prevista na Issue #13.")


def foto_para_pdf(caminhos_fotos: list[str | Path], saida: str | Path) -> Path:
    """Converte imagens JPG/PNG em PDF legível (a implementar na Issue #13)."""
    raise NotImplementedError("Implementação prevista na Issue #13.")
