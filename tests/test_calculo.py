"""Testes iniciais dos modelos do Motor de Cálculo (Issue #15)."""

from adv_tech.calculo.motor import CenarioCalculo, ResultadoCalculo


def test_resultado_calculo_model() -> None:
    res = ResultadoCalculo(
        equacao_valida=True,
        parcela_original=1030.0,
        parcela_recalculada_sem_seguro=920.0,
        parcela_recalculada_sem_seguro_tarifas=860.0,
        total_restituicao_seguro=2575.49,
        total_restituicao_tarifas=1878.00,
        valor_incontroverso=860.0,
        valor_causa=6200.0,
        cenarios=[
            CenarioCalculo(
                codigo="A",
                descricao="Expurgo de seguros",
                valor_financiado_recalculado=27115.73,
                parcela_recalculada=920.0,
                economia_mensal=110.0,
                restituicao_vencidas=550.0,
                economia_vincendas=4730.0,
            )
        ],
    )
    assert res.equacao_valida is True
    assert res.cenarios[0].codigo == "A"
