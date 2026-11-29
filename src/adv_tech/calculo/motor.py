"""Orquestrador do Motor de Cálculo Financeiro (Issue #15)."""

from __future__ import annotations

from collections.abc import Iterable

from pydantic import BaseModel, Field

from adv_tech.calculo.amortizacao import (
    calcular_iof_proporcional,
    calcular_parcela_price,
    calcular_pro_rata,
    gerar_tabela_price,
    gerar_tabela_sac,
    validar_equacao_ccb,
    verificar_capitalizacao_duodecuplo,
)
from adv_tech.calculo.bacen import consultar_bacen
from adv_tech.extrator_ccb.extrator import ContratoExtraido

DEFAULT_TARIFAS_IMPUGNAVEIS = frozenset(
    {
        "tarifa_cadastro",
        "tarifa_avaliacao",
        "registro_contrato",
        "servicos_terceiros",
        "correspondente_bancario",
    }
)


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
    encargos_acessorios_sem_iof: float = 0.0
    encargos_acessorios_com_iof: float = 0.0
    capitalizacao_duodecuplo: bool = False
    parcela_original: float
    parcela_recalculada_sem_seguro: float
    parcela_recalculada_sem_seguro_tarifas: float
    total_restituicao_seguro: float
    total_restituicao_tarifas: float
    iof_proporcional_seguro: float = 0.0
    iof_proporcional_seguro_tarifas: float = 0.0
    taxa_media_bacen: float | None = None
    razao_juros: float | None = None
    alerta_abusividade_bacen: bool = False
    ressalva_tema_1378_stj: str = ""
    valor_incontroverso: float
    valor_causa: float
    faixa_alvo_6000_6500: bool = False
    cenarios: list[CenarioCalculo] = Field(default_factory=list)
    pro_rata: float | None = None


def _primeira_parcela_sistema(
    sistema: str,
    principal: float,
    taxa_mensal_pct: float,
    prazo_meses: int,
) -> float:
    if principal <= 0 or prazo_meses <= 0:
        return 0.0
    if sistema == "sac":
        return gerar_tabela_sac(principal, taxa_mensal_pct, prazo_meses)[0].parcela
    return calcular_parcela_price(principal, taxa_mensal_pct, prazo_meses)


def _total_parcelas_sistema(
    sistema: str,
    principal: float,
    taxa_mensal_pct: float,
    prazo_meses: int,
    parcelas_pagas: int,
) -> tuple[float, float]:
    """Retorna (soma_pagas, soma_vincendas) para o sistema escolhido."""
    if principal <= 0 or prazo_meses <= 0:
        return 0.0, 0.0
    tabela = (
        gerar_tabela_sac(principal, taxa_mensal_pct, prazo_meses)
        if sistema == "sac"
        else gerar_tabela_price(principal, taxa_mensal_pct, prazo_meses)
    )
    pagas = round(sum(p.parcela for p in tabela[:parcelas_pagas]), 2)
    vincendas = round(sum(p.parcela for p in tabela[parcelas_pagas:]), 2)
    return pagas, vincendas


def _montar_cenario(
    codigo: str,
    descricao: str,
    contrato: ContratoExtraido,
    novo_principal: float,
    taxa_mensal_pct: float,
    parcelas_pagas: int,
) -> CenarioCalculo:
    prazo = contrato.prazo_meses
    sistema = "sac" if contrato.sistema_amortizacao == "sac" else "price"

    parcela_ref = (
        contrato.valor_parcela
        if contrato.valor_parcela > 0
        else _primeira_parcela_sistema(
            sistema, contrato.valor_total_financiado, contrato.taxa_juros_mensal_pct, prazo
        )
    )
    parcela_nova = _primeira_parcela_sistema(sistema, novo_principal, taxa_mensal_pct, prazo)
    economia_mensal = round(max(0.0, parcela_ref - parcela_nova), 2)

    if sistema == "sac":
        orig_pagas, orig_vinc = _total_parcelas_sistema(
            "sac",
            contrato.valor_total_financiado,
            contrato.taxa_juros_mensal_pct,
            prazo,
            parcelas_pagas,
        )
        novo_pagas, novo_vinc = _total_parcelas_sistema(
            "sac",
            novo_principal,
            taxa_mensal_pct,
            prazo,
            parcelas_pagas,
        )
        restituicao_vencidas = round(max(0.0, orig_pagas - novo_pagas), 2)
        economia_vincendas = round(max(0.0, orig_vinc - novo_vinc), 2)
    else:
        meses_vincendas = max(0, prazo - parcelas_pagas)
        restituicao_vencidas = round(economia_mensal * parcelas_pagas, 2)
        economia_vincendas = round(economia_mensal * meses_vincendas, 2)

    return CenarioCalculo(
        codigo=codigo,
        descricao=descricao,
        valor_financiado_recalculado=round(novo_principal, 2),
        parcela_recalculada=parcela_nova,
        economia_mensal=economia_mensal,
        restituicao_vencidas=restituicao_vencidas,
        economia_vincendas=economia_vincendas,
    )


def calcular(
    contrato: ContratoExtraido,
    *,
    parcelas_pagas: int = 0,
    taxa_bacen_mensal_pct: float | None = None,
    consultar_api_bacen: bool = False,
    dias_restantes_seguro: int | None = None,
    dias_totais_seguro: int | None = None,
    categorias_tarifas_impugnadas: Iterable[str] = DEFAULT_TARIFAS_IMPUGNAVEIS,
    incluir_dobro_cdc: bool = False,
) -> ResultadoCalculo:
    """Executa cálculos revisionais completos a partir de um ContratoExtraido (Issue #15)."""
    equacao_valida, diferenca_equacao = validar_equacao_ccb(contrato)

    seguros_fin = round(sum(s.valor_premio for s in contrato.seguros if s.financiado_junto), 2)
    seguros_nao_fin = round(
        sum(s.valor_premio for s in contrato.seguros if not s.financiado_junto), 2
    )
    total_seguros = round(seguros_fin + seguros_nao_fin, 2)

    categorias_alvo = set(categorias_tarifas_impugnadas)
    tarifas_impugnadas_fin = round(
        sum(
            t.valor
            for t in contrato.tarifas_acessorias
            if t.financiado_junto and t.categoria_canonica in categorias_alvo
        ),
        2,
    )
    total_tarifas_fin = round(
        sum(t.valor for t in contrato.tarifas_acessorias if t.financiado_junto), 2
    )

    encargos_sem_iof = round(total_tarifas_fin + seguros_fin, 2)
    encargos_com_iof = round(encargos_sem_iof + contrato.iof_total, 2)

    base_sem_iof = max(0.0, contrato.valor_total_financiado - contrato.iof_total)
    iof_prop_a = calcular_iof_proporcional(contrato.iof_total, seguros_fin, base_sem_iof)
    principal_a = round(max(0.0, contrato.valor_total_financiado - seguros_fin - iof_prop_a), 2)

    expurgo_b = round(seguros_fin + tarifas_impugnadas_fin, 2)
    iof_prop_b = calcular_iof_proporcional(contrato.iof_total, expurgo_b, base_sem_iof)
    principal_b = round(max(0.0, contrato.valor_total_financiado - expurgo_b - iof_prop_b), 2)

    parcelas_pagas_validas = max(0, min(parcelas_pagas, contrato.prazo_meses))
    cenario_a = _montar_cenario(
        "A",
        "Expurgo de seguros financiados e IOF proporcional",
        contrato,
        principal_a,
        contrato.taxa_juros_mensal_pct,
        parcelas_pagas_validas,
    )
    cenario_b = _montar_cenario(
        "B",
        "Expurgo de seguros, tarifas impugnadas e IOF proporcional",
        contrato,
        principal_b,
        contrato.taxa_juros_mensal_pct,
        parcelas_pagas_validas,
    )
    cenarios = [cenario_a, cenario_b]

    taxa_bacen = taxa_bacen_mensal_pct
    if taxa_bacen is None and consultar_api_bacen and contrato.data_contratacao is not None:
        taxa_bacen = consultar_bacen(contrato.modalidade, contrato.data_contratacao)

    razao_juros: float | None = None
    alerta_abusividade = False
    ressalva_1378 = ""
    if taxa_bacen is not None and taxa_bacen > 0:
        razao_juros = round(contrato.taxa_juros_mensal_pct / taxa_bacen, 4)
        alerta_abusividade = razao_juros >= 1.5
        ressalva_1378 = (
            "Tema 1.378 STJ: a comparação com a taxa média BACEN deve ser combinada "
            "com os achados contratuais e perfil de risco, evitando critério isolado."
        )
        if taxa_bacen < contrato.taxa_juros_mensal_pct:
            cenario_c = _montar_cenario(
                "C",
                "Recálculo à taxa média BACEN SGS sobre principal expurgado",
                contrato,
                principal_b,
                taxa_bacen,
                parcelas_pagas_validas,
            )
            cenarios.append(cenario_c)

    pro_rata_val: float | None = None
    if dias_restantes_seguro is not None and dias_totais_seguro is not None:
        pro_rata_val = calcular_pro_rata(total_seguros, dias_restantes_seguro, dias_totais_seguro)

    # Art. 330, § 2º, CPC: parcela objetiva incontroversa (nunca percentual arbitrário)
    cenario_base_causa = cenarios[-1] if len(cenarios) == 3 else cenario_b
    valor_incontroverso = cenario_base_causa.parcela_recalculada

    # Art. 292, §§ 1º e 2º, CPC: vencidas + até 12 parcelas vincendas + restituição direta
    fator_cdc = 2.0 if incluir_dobro_cdc else 1.0
    meses_vincendas_cap = min(12, max(0, contrato.prazo_meses - parcelas_pagas_validas))
    valor_causa = round(
        (cenario_base_causa.restituicao_vencidas * fator_cdc)
        + (cenario_base_causa.economia_mensal * meses_vincendas_cap)
        + (seguros_nao_fin * fator_cdc),
        2,
    )

    return ResultadoCalculo(
        equacao_valida=equacao_valida,
        diferenca_equacao=diferenca_equacao,
        encargos_acessorios_sem_iof=encargos_sem_iof,
        encargos_acessorios_com_iof=encargos_com_iof,
        capitalizacao_duodecuplo=verificar_capitalizacao_duodecuplo(
            contrato.taxa_juros_mensal_pct,
            contrato.taxa_juros_anual_pct,
        ),
        parcela_original=contrato.valor_parcela,
        parcela_recalculada_sem_seguro=cenario_a.parcela_recalculada,
        parcela_recalculada_sem_seguro_tarifas=cenario_b.parcela_recalculada,
        total_restituicao_seguro=round(total_seguros * fator_cdc, 2),
        total_restituicao_tarifas=round(tarifas_impugnadas_fin * fator_cdc, 2),
        iof_proporcional_seguro=iof_prop_a,
        iof_proporcional_seguro_tarifas=iof_prop_b,
        taxa_media_bacen=taxa_bacen,
        razao_juros=razao_juros,
        alerta_abusividade_bacen=alerta_abusividade,
        ressalva_tema_1378_stj=ressalva_1378,
        valor_incontroverso=valor_incontroverso,
        valor_causa=valor_causa,
        faixa_alvo_6000_6500=(6000.0 <= valor_causa <= 6500.0),
        cenarios=cenarios,
        pro_rata=pro_rata_val,
    )
