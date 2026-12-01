"""Cálculos matemáticos de amortização (Price/SAC), equação CCB e pro rata (Issue #15)."""

from __future__ import annotations

import numpy_financial as npf
from pydantic import BaseModel

from adv_tech.extrator_ccb.schemas import ContratoExtraido


class ParcelaAmortizacao(BaseModel):
    """Linha da evolução mensal de financiamento."""

    numero: int
    parcela: float
    juros: float
    amortizacao: float
    saldo_devedor: float


def validar_equacao_ccb(
    contrato: ContratoExtraido,
    tolerancia: float = 0.05,
) -> tuple[bool, float]:
    """Valida se Líquido + Tarifas financiadas + Seguros financiados + IOF == Total Financiado.

    Quando valor_liquido_liberado não foi extraído (== 0), deduz automaticamente
    para não travar o fluxo por falta de um campo que muitas CCBs não declaram
    de forma explícita.
    """
    tarifas_fin = sum(t.valor for t in contrato.tarifas_acessorias if t.financiado_junto)
    seguros_fin = sum(s.valor_premio for s in contrato.seguros if s.financiado_junto)
    liquido = contrato.valor_liquido_liberado
    if liquido <= 0 and contrato.valor_total_financiado > 0:
        liquido = round(
            contrato.valor_total_financiado - tarifas_fin - seguros_fin - contrato.iof_total,
            2,
        )
        liquido = max(0.0, liquido)
    soma = liquido + tarifas_fin + seguros_fin + contrato.iof_total
    diferenca = round(contrato.valor_total_financiado - soma, 2)
    return abs(diferenca) <= tolerancia, diferenca


def calcular_parcela_price(principal: float, taxa_mensal_pct: float, prazo_meses: int) -> float:
    """Calcula prestação fixa pela Tabela Price."""
    if prazo_meses <= 0:
        raise ValueError("prazo_meses deve ser positivo")
    if principal <= 0:
        return 0.0
    i = taxa_mensal_pct / 100.0
    if i == 0.0:
        return round(principal / prazo_meses, 2)
    parcela = float(-npf.pmt(rate=i, nper=prazo_meses, pv=principal))
    return round(parcela, 2)


def gerar_tabela_price(
    principal: float,
    taxa_mensal_pct: float,
    prazo_meses: int,
) -> list[ParcelaAmortizacao]:
    """Gera evolução parcela a parcela pela Tabela Price."""
    if prazo_meses <= 0:
        raise ValueError("prazo_meses deve ser positivo")
    i = taxa_mensal_pct / 100.0
    parcela_base = calcular_parcela_price(principal, taxa_mensal_pct, prazo_meses)
    saldo = float(principal)
    tabela: list[ParcelaAmortizacao] = []

    for n in range(1, prazo_meses + 1):
        juros = round(saldo * i, 2)
        if n == prazo_meses:
            amortizacao = round(saldo, 2)
            parcela = round(amortizacao + juros, 2)
            saldo = 0.0
        else:
            amortizacao = round(parcela_base - juros, 2)
            parcela = parcela_base
            saldo = round(max(0.0, saldo - amortizacao), 2)
        tabela.append(
            ParcelaAmortizacao(
                numero=n,
                parcela=parcela,
                juros=juros,
                amortizacao=amortizacao,
                saldo_devedor=saldo,
            )
        )
    return tabela


def gerar_tabela_sac(
    principal: float,
    taxa_mensal_pct: float,
    prazo_meses: int,
) -> list[ParcelaAmortizacao]:
    """Gera evolução parcela a parcela pelo SAC (amortização constante)."""
    if prazo_meses <= 0:
        raise ValueError("prazo_meses deve ser positivo")
    i = taxa_mensal_pct / 100.0
    amort_const = principal / prazo_meses
    saldo = float(principal)
    tabela: list[ParcelaAmortizacao] = []

    for n in range(1, prazo_meses + 1):
        juros = round(saldo * i, 2)
        amortizacao = round(saldo, 2) if n == prazo_meses else round(amort_const, 2)
        parcela = round(amortizacao + juros, 2)
        saldo = 0.0 if n == prazo_meses else round(max(0.0, saldo - amortizacao), 2)
        tabela.append(
            ParcelaAmortizacao(
                numero=n,
                parcela=parcela,
                juros=juros,
                amortizacao=amortizacao,
                saldo_devedor=saldo,
            )
        )
    return tabela


def calcular_pro_rata(premio_pago: float, dias_restantes: int, dias_totais: int) -> float:
    """Calcula devolução pro rata temporis do seguro (Resolução CNSP nº 439/2022)."""
    if dias_totais <= 0:
        raise ValueError("dias_totais deve ser positivo")
    if dias_restantes < 0 or dias_restantes > dias_totais:
        raise ValueError("dias_restantes deve estar entre 0 e dias_totais")
    if premio_pago <= 0:
        return 0.0
    return round(premio_pago * (dias_restantes / dias_totais), 2)


def verificar_capitalizacao_duodecuplo(taxa_mensal_pct: float, taxa_anual_pct: float) -> bool:
    """Teste do duodécuplo (Súmula 541 STJ): taxa anual > 12x taxa mensal."""
    if taxa_mensal_pct <= 0 or taxa_anual_pct <= 0:
        return False
    return taxa_anual_pct > (12.0 * taxa_mensal_pct + 1e-6)


def calcular_iof_proporcional(
    iof_total: float,
    valor_expurgado: float,
    total_financiado_sem_iof: float,
) -> float:
    """Estima IOF proporcional incidente sobre seguros/tarifas expurgados."""
    if iof_total <= 0 or valor_expurgado <= 0 or total_financiado_sem_iof <= 0:
        return 0.0
    proporcao = min(1.0, valor_expurgado / total_financiado_sem_iof)
    return round(iof_total * proporcao, 2)
