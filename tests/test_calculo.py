"""Testes matemáticos e de integração para o Motor de Cálculo Financeiro (Issue #15)."""

from __future__ import annotations

from datetime import date

import httpx
import pytest

from adv_tech.calculo import (
    calcular,
    calcular_parcela_price,
    calcular_pro_rata,
    consultar_bacen,
    consultar_bacen_detalhado,
    fatiar_janelas_10_anos,
    fetch_serie_sgs,
    gerar_tabela_price,
    gerar_tabela_sac,
    validar_equacao_ccb,
    verificar_capitalizacao_duodecuplo,
)
from adv_tech.extrator_ccb.extrator import (
    ContratoExtraido,
    InstituicaoFinanceira,
    SeguroExtraido,
    TarifaAcessoria,
)


def _ccb_banco_bv_real() -> ContratoExtraido:
    """Fixture fiel ao contrato real de 22 páginas do Banco BV (issue_08)."""
    return ContratoExtraido(
        instituicao_financeira=InstituicaoFinanceira(
            nome_curto="Banco BV",
            razao_social="BANCO BV S.A.",
            cnpj="01.858.774/0001-10",
        ),
        modalidade="veiculo_pf",
        sistema_amortizacao="price",
        data_contratacao=date(2026, 7, 27),
        local_assinatura_cidade="MONTES CLAROS",
        local_assinatura_uf="MG",
        valor_bem_ou_credito=50000.00,
        valor_entrada=25998.00,
        valor_liquido_liberado=24002.00,
        valor_total_financiado=29691.22,
        prazo_meses=48,
        valor_parcela=1030.00,
        taxa_juros_diaria_pct=0.0751,
        taxa_juros_mensal_pct=2.28,
        taxa_juros_anual_pct=31.02,
        cet_mensal_pct=3.40,
        cet_anual_pct=50.18,
        capitalizacao_diaria_expressa=True,
        seguros=[
            SeguroExtraido(
                nome_literal="Seguro Proteção Financeira Total",
                categoria="protecao_financeira",
                seguradora="Cardif",
                valor_premio=2066.14,
                financiado_junto=True,
                pagina=6,
            ),
            SeguroExtraido(
                nome_literal="Seguro de Acidentes Pessoais Premiado",
                categoria="acidentes_pessoais",
                seguradora="Icatu",
                valor_premio=509.35,
                financiado_junto=True,
                pagina=19,
            ),
        ],
        tarifas_acessorias=[
            TarifaAcessoria(
                nome_literal="Tarifa de Cadastro",
                categoria_canonica="tarifa_cadastro",
                valor=1399.00,
                financiado_junto=True,
                pagina=7,
            ),
            TarifaAcessoria(
                nome_literal="Tarifa de Avaliação",
                categoria_canonica="tarifa_avaliacao",
                valor=479.00,
                financiado_junto=True,
                pagina=7,
            ),
            TarifaAcessoria(
                nome_literal="Registro Detran",
                categoria_canonica="registro_contrato",
                valor=293.45,
                financiado_junto=True,
                pagina=6,
            ),
        ],
        iof_total=942.28,
    )


def test_equacao_ccb_banco_bv_fecha_exato() -> None:
    ccb = _ccb_banco_bv_real()
    valida, diff = validar_equacao_ccb(ccb)
    assert valida is True
    assert diff == 0.0

    resultado = calcular(ccb, parcelas_pagas=5, taxa_bacen_mensal_pct=1.98)
    assert resultado.equacao_valida is True
    # Elimina o erro aritmético da petição manual (4.747,94 -> 4.746,94)
    assert resultado.encargos_acessorios_sem_iof == 4746.94
    assert resultado.encargos_acessorios_com_iof == 5689.22
    assert resultado.total_premios_seguro == 2575.49
    assert resultado.total_premios_prestamista == 2066.14
    assert resultado.total_premios_outros_seguros == 509.35
    assert resultado.total_tarifas_impugnadas == 2171.45
    assert resultado.capitalizacao_duodecuplo is True


def test_cenarios_abc_e_bacen_caso_bv() -> None:
    ccb = _ccb_banco_bv_real()
    res = calcular(
        ccb,
        parcelas_pagas=8,
        taxa_bacen_mensal_pct=1.98,
        incluir_dobro_cdc=True,
    )

    assert len(res.cenarios) == 3
    assert [c.codigo for c in res.cenarios] == ["A", "B", "C"]
    assert res.parcela_recalculada_sem_seguro < ccb.valor_parcela
    assert res.parcela_recalculada_sem_seguro_tarifas < res.parcela_recalculada_sem_seguro
    assert res.cenarios[2].parcela_recalculada < res.parcela_recalculada_sem_seguro_tarifas
    assert res.razao_juros == pytest.approx(2.28 / 1.98, abs=1e-4)
    assert res.alerta_abusividade_bacen is False  # 1.15x < 1.5x
    assert "Tema 1.378 STJ" in res.ressalva_tema_1378_stj
    assert res.valor_incontroverso == res.cenarios[2].parcela_recalculada
    base = res.cenarios[-1]
    assert res.valor_causa == round(
        2 * base.restituicao_vencidas + res.economia_vincendas_valor_causa, 2
    )
    assert res.total_premios_seguro == 2575.49  # dobro só nas parcelas já pagas


def test_parcelas_pagas_nao_podem_ser_descartadas_silenciosamente() -> None:
    ccb = _ccb_banco_bv_real()
    sem_pagas = calcular(ccb, parcelas_pagas=0, taxa_bacen_mensal_pct=1.98)
    oito_pagas = calcular(ccb, parcelas_pagas=8, taxa_bacen_mensal_pct=1.98)
    assert sem_pagas.valor_causa == 2629.08
    assert oito_pagas.valor_causa == 4381.80
    assert round(oito_pagas.valor_causa - sem_pagas.valor_causa, 2) == 1752.72
    with pytest.raises(ValueError, match="Parcelas pagas"):
        calcular(ccb, parcelas_pagas=49)
    with pytest.raises(ValueError, match="Parcelas pagas"):
        calcular(ccb, parcelas_pagas=-1)


def test_campos_incompletos_nao_geram_valor_da_causa_enganoso() -> None:
    ccb = _ccb_banco_bv_real()
    seguros_sem_valor = [s.model_copy(update={"valor_premio": 0.0}) for s in ccb.seguros]
    with pytest.raises(ValueError, match="cada seguro"):
        calcular(ccb.model_copy(update={"seguros": seguros_sem_valor}), parcelas_pagas=8)


def test_tabela_price_e_sac_zeram_saldo() -> None:
    parcela = calcular_parcela_price(10000.0, 2.0, 12)
    assert parcela == 945.60

    price = gerar_tabela_price(10000.0, 2.0, 12)
    assert len(price) == 12
    assert price[-1].saldo_devedor == 0.0

    sac = gerar_tabela_sac(12000.0, 1.5, 12)
    assert len(sac) == 12
    assert sac[0].amortizacao == 1000.0
    assert sac[0].parcela > sac[-1].parcela
    assert sac[-1].saldo_devedor == 0.0


def test_calculo_sac_contrato() -> None:
    ccb = _ccb_banco_bv_real()
    ccb.sistema_amortizacao = "sac"
    res = calcular(ccb, parcelas_pagas=4, taxa_bacen_mensal_pct=1.98)
    assert res.cenarios[0].restituicao_vencidas > 0
    assert res.cenarios[1].economia_vincendas > res.cenarios[0].economia_vincendas
    assert res.cenarios[0].economia_mensal == round(
        gerar_tabela_sac(ccb.valor_total_financiado, ccb.taxa_juros_mensal_pct, ccb.prazo_meses)[0].parcela
        - res.cenarios[0].parcela_recalculada, 2
    )
    base = res.cenarios[-1]
    original = gerar_tabela_sac(ccb.valor_total_financiado, ccb.taxa_juros_mensal_pct, ccb.prazo_meses)
    revisada = gerar_tabela_sac(
        base.valor_financiado_recalculado, base.taxa_juros_mensal_pct, ccb.prazo_meses
    )
    diferenca_proximas_12 = round(
        sum(p.parcela for p in original[4:16]) - sum(p.parcela for p in revisada[4:16]), 2
    )
    assert res.economia_vincendas_valor_causa == diferenca_proximas_12
    assert res.valor_causa == round(base.restituicao_vencidas + diferenca_proximas_12, 2)


def test_pro_rata_e_duodecuplo() -> None:
    # CNSP 439/2022: 2066.14 com metade da vigência restante
    assert calcular_pro_rata(2066.14, 180, 360) == 1033.07
    with pytest.raises(ValueError):
        calcular_pro_rata(1000.0, 400, 360)

    assert verificar_capitalizacao_duodecuplo(2.28, 31.02) is True
    assert verificar_capitalizacao_duodecuplo(2.00, 24.00) is False


def test_fatiamento_10_anos_bacen() -> None:
    janelas = fatiar_janelas_10_anos(date(2010, 1, 1), date(2026, 10, 1))
    assert len(janelas) == 2
    assert janelas[0] == (date(2010, 1, 1), date(2019, 12, 31))
    assert janelas[1] == (date(2020, 1, 1), date(2026, 10, 1))


def test_consultar_bacen_com_mock_http() -> None:
    chamadas: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        chamadas.append(url)
        if "bcdata.sgs.25471" in url:
            return httpx.Response(200, json=[{"data": "01/07/2026", "valor": "1.98"}])
        if "bcdata.sgs.20749" in url:
            return httpx.Response(200, json=[{"data": "01/07/2026", "valor": "26.48"}])
        if "bcdata.sgs.25444" in url:
            return httpx.Response(200, json=[{"data": "01/07/2026", "valor": "1.84"}])
        if "bcdata.sgs.20725" in url:
            return httpx.Response(200, json=[{"data": "01/07/2026", "valor": "24.41"}])
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        taxa_m = consultar_bacen("veiculo_pf", date(2026, 7, 27), client=client)
        detalhe = consultar_bacen_detalhado("pronampe", date(2026, 7, 27), client=client)

    assert taxa_m == 1.98
    assert detalhe.serie_mensal == 25444  # pronampe mapeado para capital_giro_pj
    assert detalhe.taxa_mensal_pct == 1.84
    assert detalhe.taxa_anual_pct == 24.41
    assert len(chamadas) == 4  # mensal + anual para veiculo_pf e pronampe

    with pytest.raises(ValueError):
        consultar_bacen("outro", date(2026, 7, 27))


def test_fallback_bacen_preserva_janela_na_fonte() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "bcdata.sgs.25471" in str(request.url):
            if request.url.params["dataInicial"] == "01/07/2026":
                return httpx.Response(200, json=[])
            return httpx.Response(200, json=[{"data": "01/06/2026", "valor": "1.98"}])
        return httpx.Response(200, json=[])

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        detalhe = consultar_bacen_detalhado("veiculo_pf", date(2026, 7, 27), client=client)
    assert detalhe.competencia == "01/06/2026"
    assert "dataInicial=02/04/2026" in detalhe.fonte_url
    assert "dataFinal=31/07/2026" in detalhe.fonte_url
    assert calcular(_ccb_banco_bv_real(), taxa_bacen_detalhada=detalhe).taxa_media_bacen == 1.98


def test_fetch_serie_sgs_fatiado_com_mock() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            200,
            json=[{"data": request.url.params["dataInicial"], "valor": "1.50"}],
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        dados = fetch_serie_sgs(25471, date(2010, 1, 1), date(2025, 1, 1), client=client)

    assert calls == 2
    assert len(dados) == 2


def test_bacen_trata_404_mes_nao_divulgado_e_ordena_por_data() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "bcdata.sgs.25471" in str(request.url):
            if request.url.params["dataInicial"] == "01/05/2026":
                return httpx.Response(404, json={"erro": {"statusCode": 404}})
            return httpx.Response(
                200,
                json=[
                    {"data": "01/04/2026", "valor": "1.99"},
                    {"data": "01/02/2026", "valor": "2.03"},
                    {"data": "01/03/2026", "valor": "1.98"},
                ],
            )
        return httpx.Response(
            200,
            json=[
                {"data": "01/02/2026", "valor": "27.28"},
                {"data": "01/04/2026", "valor": "26.64"},
            ],
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        detalhe = consultar_bacen_detalhado("veiculo_pf", date(2026, 5, 20), client=client)

    assert detalhe.competencia == "01/04/2026"
    assert detalhe.taxa_mensal_pct == 1.99
    assert detalhe.taxa_anual_pct == 26.64
    # Em maio, a janela não pode recuar para janeiro (> 3 meses de diferença)
    assert "dataInicial=01/02/2026" in detalhe.fonte_url
