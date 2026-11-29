"""Interfaces do Gerador de Peças DOCX e Laudos PDF (Issue #16)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel


class DadosAutor(BaseModel):
    """Dados do cliente para qualificação e flexão de gênero."""

    nome_completo: str
    genero: Literal["M", "F"]
    nacionalidade_base: str = "brasileir"
    estado_civil_base: str = ""
    profissao: str = ""
    cpf: str = ""
    cep: str = ""
    cidade: str = ""
    uf: str = ""


def flexionar_genero(radical: str, genero: Literal["M", "F"], masc: str = "o", fem: str = "a") -> str:
    """Flexiona termo conforme gênero do autor (ex.: brasileir + o/a)."""
    return f"{radical}{masc if genero == 'M' else fem}"


def gerar_peticao(template_path: str | Path, contexto: dict, saida: str | Path) -> Path:
    """Gera petição inicial DOCX via docxtpl (implementação prevista na Issue #16)."""
    raise NotImplementedError("Implementação prevista na Issue #16.")
