"""Testes iniciais de contrato de interface para o Motor PDF (Issue #13)."""

from adv_tech.motor_pdf.leitor import ResultadoPagina, ResultadoPDF


def test_motor_pdf_models() -> None:
    pagina = ResultadoPagina(numero=1, texto="Quadro Resumo", tem_texto=True)
    doc = ResultadoPDF(total_paginas=1, tipo="digital", paginas=[pagina])
    assert doc.total_paginas == 1
    assert doc.paginas[0].tem_texto is True
