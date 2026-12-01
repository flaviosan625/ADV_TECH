"""Fluxo de correção de campos incompletos na revisão da CCB."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from adv_tech.extrator_ccb.schemas import ContratoExtraido, SeguroExtraido


def test_revisao_indica_seguro_e_campo_com_erro() -> None:
    contrato = ContratoExtraido(
        numero_contrato_ccb="CCB-TESTE",
        valor_total_financiado=1200.0,
        valor_liquido_liberado=1100.0,
        valor_parcela=110.0,
        prazo_meses=12,
        seguros=[SeguroExtraido(nome_literal="Seguro teste", valor_premio=0.0)],
    )
    app_path = Path(__file__).resolve().parents[1] / "src" / "adv_tech" / "streamlit_app.py"
    app = AppTest.from_file(app_path).run(timeout=20)
    app.session_state["etapa_atual"] = 3
    app.session_state["contrato_extraido"] = contrato
    app.run(timeout=20)

    next(x for x in app.form_submit_button if x.label == "Validar e Prosseguir").click().run(timeout=20)
    assert app.session_state["etapa_atual"] == 3
    assert "Prêmio do seguro 1 (R$)" in app.session_state["erros_validacao"]
    assert any("Prêmio do seguro 1 (R$)" in error.value for error in app.error)
    assert not app.exception

    next(x for x in app.number_input if "seguro 1" in x.label and "(R$)" in x.label).set_value(100.0)
    next(x for x in app.form_submit_button if x.label == "Validar e Prosseguir").click().run(timeout=20)
    assert app.session_state["etapa_atual"] == 4
    assert app.session_state["erros_validacao"] is None
    assert not app.exception
