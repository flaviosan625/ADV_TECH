"""Extrator universal de CCBs de financeiras diversas (Issue #14)."""

from adv_tech.extrator_ccb.auditor import auditar_contrato
from adv_tech.extrator_ccb.extrator import (
    ProvedorAnthropic,
    ProvedorExtracaoIA,
    ProvedorGemini,
    extrair_ccb,
    montar_prompt_extracao,
    validar_extracao_humana,
)
from adv_tech.extrator_ccb.extrator_regex import extrair_ccb_regex
from adv_tech.extrator_ccb.normalizador import (
    categorizar_seguro,
    categorizar_tarifa,
    identificar_instituicao,
    normalizar_contrato_extraido,
    sanitizar_pii_para_ia,
)
from adv_tech.extrator_ccb.schemas import (
    AlertaAuditoria,
    BemOperacao,
    CoberturaSeguro,
    ContratoExtraido,
    DadosCliente,
    InstituicaoFinanceira,
    ModalidadeCCB,
    SeguroExtraido,
    TarifaAcessoria,
)

__all__ = [
    "AlertaAuditoria",
    "BemOperacao",
    "CoberturaSeguro",
    "ContratoExtraido",
    "DadosCliente",
    "InstituicaoFinanceira",
    "ModalidadeCCB",
    "ProvedorAnthropic",
    "ProvedorExtracaoIA",
    "ProvedorGemini",
    "SeguroExtraido",
    "TarifaAcessoria",
    "auditar_contrato",
    "categorizar_seguro",
    "categorizar_tarifa",
    "extrair_ccb",
    "extrair_ccb_regex",
    "identificar_instituicao",
    "montar_prompt_extracao",
    "normalizar_contrato_extraido",
    "sanitizar_pii_para_ia",
    "validar_extracao_humana",
]
