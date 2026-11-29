"""Testes iniciais do schema canônico multi-financeiras (Issue #14)."""

from adv_tech.extrator_ccb.extrator import ContratoExtraido, SeguroExtraido, TarifaAcessoria


def test_contrato_extraido_schema() -> None:
    contrato = ContratoExtraido(
        valor_liquido_liberado=24002.00,
        valor_total_financiado=29691.22,
        seguros=[SeguroExtraido(nome_literal="Seguro Proteção Financeira", valor_premio=2066.14)],
        tarifas_acessorias=[
            TarifaAcessoria(
                nome_literal="Tarifa de Cadastro",
                categoria_canonica="tarifa_cadastro",
                valor=1399.00,
            )
        ],
    )
    assert contrato.seguros[0].categoria == "prestamista"
    assert contrato.tarifas_acessorias[0].categoria_canonica == "tarifa_cadastro"
