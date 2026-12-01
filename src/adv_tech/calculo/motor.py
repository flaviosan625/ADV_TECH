"""Orquestrador do Motor de Cálculo Financeiro (Issue #15)."""

from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import date, datetime
from hashlib import sha256
from urllib.parse import parse_qs, urlsplit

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
from adv_tech.calculo.bacen import (
    MODALIDADE_TO_CATALOG_KEY,
    TaxaBacen,
    consultar_bacen_detalhado,
)
from adv_tech.config import load_yaml_catalog
from adv_tech.extrator_ccb.schemas import ContratoExtraido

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
    taxa_juros_mensal_pct: float | None = None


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
    total_premios_seguro: float
    total_premios_prestamista: float = 0.0
    total_premios_outros_seguros: float = 0.0
    total_tarifas_impugnadas: float
    iof_proporcional_seguro: float = 0.0
    iof_proporcional_seguro_tarifas: float = 0.0
    taxa_media_bacen: float | None = None
    taxa_bacen_detalhada: TaxaBacen | None = None
    razao_juros: float | None = None
    alerta_abusividade_bacen: bool = False
    ressalva_tema_1378_stj: str = ""
    valor_incontroverso: float
    valor_causa: float
    cenarios: list[CenarioCalculo] = Field(default_factory=list)
    pro_rata: float | None = None
    parcelas_pagas: int = 0
    dobro_cdc_aplicado: bool = False
    cenario_base_valor_causa: str = "B"
    meses_vincendas_valor_causa: int = 0
    restituicao_direta_seguro: float = 0.0
    economia_vincendas_valor_causa: float = 0.0
    assinatura_contrato: str = ""


def assinatura_contrato(contrato: ContratoExtraido) -> str:
    """Identifica os dados da CCB usados no cálculo, sem incluir alertas e dados do bem."""
    dados = contrato.model_dump(
        mode="json",
        exclude={
            "alertas_auditoria": True,
            "nivel_confianca": True,
            "bem": True,
            "instituicao_financeira": {"endereco": True},
        },
    )
    canonico = json.dumps(dados, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(canonico.encode("utf-8")).hexdigest()


def validar_vinculo_calculo(contrato: ContratoExtraido, resultado: ResultadoCalculo) -> None:
    """Impede misturar dados de uma CCB com a memória financeira de outra."""
    if not resultado.assinatura_contrato:
        raise ValueError("ResultadoCalculo sem assinatura da CCB; recalcule o contrato")
    if resultado.assinatura_contrato != assinatura_contrato(contrato):
        raise ValueError("ResultadoCalculo pertence a outra versão da CCB; recalcule o contrato")


def validar_taxa_bacen(contrato: ContratoExtraido, taxa: TaxaBacen) -> None:
    """Confere modalidade, série SGS e competência da taxa usada no contrato."""
    if taxa.modalidade != contrato.modalidade:
        raise ValueError("Modalidade da taxa BACEN diverge da CCB")
    chave = MODALIDADE_TO_CATALOG_KEY.get(contrato.modalidade, contrato.modalidade)
    series = load_yaml_catalog("bacen_series.yaml").get("modalidades", {})
    esperada = series.get(chave, {}).get("serie_mensal")
    if esperada is None or taxa.serie_mensal != int(esperada):
        raise ValueError("Série BACEN diverge da modalidade da CCB")
    if contrato.data_contratacao is None:
        raise ValueError("Data da contratação necessária para validar competência BACEN")
    try:
        competencia = datetime.strptime(taxa.competencia, "%d/%m/%Y").date()
    except ValueError:
        try:
            competencia = datetime.strptime(taxa.competencia, "%m/%Y").date()
        except ValueError as erro:
            raise ValueError("Competência BACEN deve estar em MM/AAAA ou DD/MM/AAAA") from erro
    mes_contrato = contrato.data_contratacao.year * 12 + contrato.data_contratacao.month
    mes_competencia = competencia.year * 12 + competencia.month
    if not 0 <= mes_contrato - mes_competencia <= 3:
        raise ValueError("Competência BACEN fora do período da contratação")
    fonte = urlsplit(taxa.fonte_url)
    caminho_esperado = f"/dados/serie/bcdata.sgs.{taxa.serie_mensal}/dados"
    if (
        fonte.scheme != "https"
        or fonte.hostname != "api.bcb.gov.br"
        or fonte.path.rstrip("/") != caminho_esperado
    ):
        raise ValueError("Fonte BACEN deve apontar para a série SGS oficial")
    parametros = parse_qs(fonte.query)
    try:
        inicio = datetime.strptime(parametros["dataInicial"][0], "%d/%m/%Y").date()
        fim = datetime.strptime(parametros["dataFinal"][0], "%d/%m/%Y").date()
    except (KeyError, IndexError, ValueError) as erro:
        raise ValueError("Fonte BACEN precisa informar dataInicial e dataFinal") from erro
    primeiro_dia_competencia = date(competencia.year, competencia.month, 1)
    if not inicio <= primeiro_dia_competencia <= fim:
        raise ValueError("Fonte BACEN não cobre a competência informada")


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

    parcela_teorica_original = _primeira_parcela_sistema(
        sistema, contrato.valor_total_financiado, contrato.taxa_juros_mensal_pct, prazo
    )
    parcela_ref = (
        parcela_teorica_original
        if sistema == "sac" or contrato.valor_parcela <= 0
        else contrato.valor_parcela
    )
    parcela_nova = _primeira_parcela_sistema(sistema, novo_principal, taxa_mensal_pct, prazo)
    if sistema == "price" and parcela_ref + 0.01 < parcela_nova:
        raise ValueError(
            "A parcela informada é menor que a parcela recalculada; confira valor, prazo e taxa da CCB"
        )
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
        taxa_juros_mensal_pct=taxa_mensal_pct,
    )


def calcular(
    contrato: ContratoExtraido,
    *,
    parcelas_pagas: int = 0,
    taxa_bacen_mensal_pct: float | None = None,
    taxa_bacen_detalhada: TaxaBacen | None = None,
    consultar_api_bacen: bool = False,
    dias_restantes_seguro: int | None = None,
    dias_totais_seguro: int | None = None,
    categorias_tarifas_impugnadas: Iterable[str] = DEFAULT_TARIFAS_IMPUGNAVEIS,
    incluir_dobro_cdc: bool = False,
) -> ResultadoCalculo:
    """Executa cálculos revisionais completos a partir de um ContratoExtraido (Issue #15)."""
    if contrato.valor_total_financiado <= 0 or contrato.valor_parcela <= 0 or contrato.prazo_meses <= 0:
        raise ValueError("Total financiado, parcela e prazo devem ser positivos para calcular")
    if any(s.valor_premio <= 0 for s in contrato.seguros):
        raise ValueError("Confirme o valor positivo de cada seguro antes de calcular")
    equacao_valida, diferenca_equacao = validar_equacao_ccb(contrato)

    seguros_fin = round(sum(s.valor_premio for s in contrato.seguros if s.financiado_junto), 2)
    seguros_nao_fin = round(
        sum(s.valor_premio for s in contrato.seguros if not s.financiado_junto), 2
    )
    total_seguros = round(seguros_fin + seguros_nao_fin, 2)
    seguros_prestamista = [
        seguro
        for seguro in contrato.seguros
        if seguro.categoria in {"prestamista", "protecao_financeira"}
    ]
    total_prestamista = round(
        sum(seguro.valor_premio for seguro in seguros_prestamista),
        2,
    )
    total_outros_seguros = round(
        max(0.0, total_seguros - total_prestamista),
        2,
    )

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

    if not 0 <= parcelas_pagas <= contrato.prazo_meses:
        raise ValueError("Parcelas pagas deve estar entre zero e o prazo da CCB")
    parcelas_pagas_validas = parcelas_pagas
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
    if taxa_bacen_detalhada is not None:
        validar_taxa_bacen(contrato, taxa_bacen_detalhada)
        if taxa_bacen is not None and abs(taxa_bacen - taxa_bacen_detalhada.taxa_mensal_pct) > 0.0001:
            raise ValueError("Taxa BACEN detalhada diverge da taxa mensal informada")
        taxa_bacen = taxa_bacen_detalhada.taxa_mensal_pct
    if taxa_bacen is None and consultar_api_bacen and contrato.data_contratacao is not None:
        taxa_bacen_detalhada = consultar_bacen_detalhado(
            contrato.modalidade, contrato.data_contratacao
        )
        validar_taxa_bacen(contrato, taxa_bacen_detalhada)
        taxa_bacen = taxa_bacen_detalhada.taxa_mensal_pct

    razao_juros: float | None = None
    alerta_abusividade = False
    ressalva_1378 = ""
    if taxa_bacen is not None and taxa_bacen > 0:
        razao_juros = round(contrato.taxa_juros_mensal_pct / taxa_bacen, 4)
        alerta_abusividade = razao_juros >= 1.5
        if taxa_bacen_detalhada:
            ressalva_1378 = (
                "Tema 1.378 STJ: a comparação com a taxa média BACEN deve ser combinada "
                "com os achados contratuais e perfil de risco, evitando critério isolado."
            )
        else:
            ressalva_1378 = (
                "Tema 1.378 STJ: taxa de referência informada sem série SGS comprovada; "
                "confirmar a média BACEN pertinente e avaliar os achados contratuais e perfil de risco."
            )
        if taxa_bacen < contrato.taxa_juros_mensal_pct:
            cenario_c = _montar_cenario(
                "C",
                (
                    "Recálculo à taxa média BACEN SGS sobre principal expurgado"
                    if taxa_bacen_detalhada
                    else "Recálculo à taxa de referência informada, sem série SGS, sobre principal expurgado"
                ),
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
    if contrato.sistema_amortizacao == "sac":
        original = gerar_tabela_sac(
            contrato.valor_total_financiado,
            contrato.taxa_juros_mensal_pct,
            contrato.prazo_meses,
        )
        revisada = gerar_tabela_sac(
            cenario_base_causa.valor_financiado_recalculado,
            cenario_base_causa.taxa_juros_mensal_pct
            if cenario_base_causa.taxa_juros_mensal_pct is not None
            else contrato.taxa_juros_mensal_pct,
            contrato.prazo_meses,
        )
        intervalo = slice(parcelas_pagas_validas, parcelas_pagas_validas + meses_vincendas_cap)
        vincendas_causa = round(
            max(0.0, sum(p.parcela for p in original[intervalo])
                - sum(p.parcela for p in revisada[intervalo])),
            2,
        )
    else:
        vincendas_causa = round(cenario_base_causa.economia_mensal * meses_vincendas_cap, 2)
    valor_causa = round(
        (cenario_base_causa.restituicao_vencidas * fator_cdc)
        + vincendas_causa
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
        total_premios_seguro=total_seguros,
        total_premios_prestamista=total_prestamista,
        total_premios_outros_seguros=total_outros_seguros,
        total_tarifas_impugnadas=tarifas_impugnadas_fin,
        iof_proporcional_seguro=iof_prop_a,
        iof_proporcional_seguro_tarifas=iof_prop_b,
        taxa_media_bacen=taxa_bacen,
        taxa_bacen_detalhada=taxa_bacen_detalhada,
        razao_juros=razao_juros,
        alerta_abusividade_bacen=alerta_abusividade,
        ressalva_tema_1378_stj=ressalva_1378,
        valor_incontroverso=valor_incontroverso,
        valor_causa=valor_causa,
        cenarios=cenarios,
        pro_rata=pro_rata_val,
        parcelas_pagas=parcelas_pagas_validas,
        dobro_cdc_aplicado=incluir_dobro_cdc,
        cenario_base_valor_causa=cenario_base_causa.codigo,
        meses_vincendas_valor_causa=meses_vincendas_cap,
        restituicao_direta_seguro=round(seguros_nao_fin * fator_cdc, 2),
        economia_vincendas_valor_causa=vincendas_causa,
        assinatura_contrato=assinatura_contrato(contrato),
    )
