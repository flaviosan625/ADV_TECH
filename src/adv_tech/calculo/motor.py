"""Interfaces do Motor de Cálculo Financeiro (Issue #15)."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field

from adv_tech.extrator_ccb.extrator import ContratoExtraido


class CenarioCalculo(BaseModel):
    """Cenário objetivo de recálculo contratual."""

    codigo: str
    descricao: str
    valor_financiado_recalculado: float
    parcela_recalculada: float
    economia_mensal: float
    restituicao_vencidas: float
    economia_vincendas: float


class ResultadoCalculo(BaseModel):
    """Resultado completo da perícia financeira automatizada."""

    equacao_valida: bool
    diferenca_equacao: float = 0.0
    parcela_original: float
    parcela_recalculada_sem_seguro: float
    parcela_recalculada_sem_seguro_tarifas: float
    total_restituicao_seguro: float
    total_restituicao_tarifas: float
    taxa_media_bacen: float | None = None
    razao_juros: float | None = None
    valor_incontroverso: float
    valor_causa: float
    cenarios: list[CenarioCalculo] = Field(default_factory=list)
    pro_rata: float | None = None


def calcular(contrato: ContratoExtraido) -> ResultadoCalculo:
    """Executa cálculos revisionais a partir do contrato extraído (Issue #15)."""
    raise NotImplementedError("Implementação prevista na Issue #15.")


def consultar_bacen(modalidade: str, data: date) -> float:
    """Consulta série SGS BACEN respeitando limite de 10 anos (Issue #15)."""
    raise NotImplementedError("Implementação prevista na Issue #15.")
