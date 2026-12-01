"""Testes do Extrator Universal de CCBs multi-financeiras e auditoria (Issue #14)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from PIL import Image
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from adv_tech.extrator_ccb import (
    CoberturaSeguro,
    ContratoExtraido,
    InstituicaoFinanceira,
    SeguroExtraido,
    TarifaAcessoria,
    auditar_contrato,
    categorizar_seguro,
    categorizar_tarifa,
    extrair_ccb,
    identificar_instituicao,
    sanitizar_pii_para_ia,
    validar_extracao_humana,
)
from adv_tech.extrator_ccb.extrator_regex import _extrair_seguros_de_tabelas
from adv_tech.motor_pdf import ResultadoPDF, foto_para_pdf


class _MockProvedorIA:
    def __init__(self, retorno: ContratoExtraido) -> None:
        self.retorno = retorno
        self.ultimo_prompt = ""
        self.paginas_escaneadas_enviadas: list[int] = []

    def extrair(self, resultado_pdf: ResultadoPDF, prompt: str) -> ContratoExtraido:
        self.ultimo_prompt = prompt
        self.paginas_escaneadas_enviadas = [
            p.numero for p in resultado_pdf.paginas if not p.tem_texto and p.imagem_path
        ]
        return self.retorno


def _criar_pdf_texto(destino: Path, linhas: list[str]) -> None:
    c = canvas.Canvas(str(destino), pagesize=A4)
    y = 780
    for linha in linhas:
        c.drawString(40, y, linha)
        y -= 18
    c.save()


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


def test_identificar_instituicao_catalogo_e_fallback() -> None:
    aymore = identificar_instituicao(texto="Contrato emitido por Aymoré Financiamentos")
    assert aymore.cnpj == "07.707.650/0001-10"
    assert aymore.nome_curto == "Santander"

    bv = identificar_instituicao(cnpj="01.858.774/0001-10")
    assert bv.razao_social == "BANCO BV S.A."
    divergente = identificar_instituicao(nome="Banco BV", cnpj="11.111.111/0001-11")
    assert divergente.cnpj == "11.111.111/0001-11"
    assert divergente.razao_social != "BANCO BV S.A."

    regional = identificar_instituicao(
        texto="CREDORA: FINANCEIRA REGIONAL SUL S.A. CNPJ 12.345.678/0001-99",
        nome="Financeira Regional Sul",
    )
    assert regional.nome_curto == "Financeira Regional Sul"
    assert regional.cnpj == "12.345.678/0001-99"


def test_categorizacao_sinonimos_diversos_bancos() -> None:
    assert categorizar_tarifa("Tarifa de Confecção de Cadastro") == "tarifa_cadastro"
    assert categorizar_tarifa("Despesa com Promotora") == "correspondente_bancario"
    assert categorizar_tarifa("Registro Eletrônico SNG") == "registro_contrato"
    assert categorizar_tarifa("Vistoria Prévia do Veículo") == "tarifa_avaliacao"
    assert categorizar_seguro("Seguro Proteção Financeira Total") == "protecao_financeira"
    assert categorizar_seguro("AP Premiado") == "acidentes_pessoais"


def test_extrator_regex_le_premio_da_coluna_e_nao_confunde_cobertura() -> None:
    tabela = [
        ["Cobertura", "Capital segurado", "Prêmio (R$)"],
        ["Seguro Prestamista", "R$ 20.000,00", "R$ 1.234,56"],
    ]

    seguros = _extrair_seguros_de_tabelas([tabela])

    assert len(seguros) == 1
    assert seguros[0].nome_literal == "Seguro Prestamista"
    assert seguros[0].valor_premio == 1234.56


def test_extrator_regex_reconhece_cabecalho_premio_sem_termo_seguro() -> None:
    tabela = [
        ["Descrição", "Prêmio"],
        ["Proteção Financeira", "987,65"],
    ]

    seguros = _extrair_seguros_de_tabelas([tabela])

    assert len(seguros) == 1
    assert seguros[0].valor_premio == 987.65


def test_extrator_regex_ignora_linhas_sem_premio_positivo() -> None:
    tabela = [
        ["Cobertura", "Prêmio"],
        ["*NOME SOCIAL", "prestamista"],
        ["Seguro Proteção Financeira", "0,00"],
    ]

    assert _extrair_seguros_de_tabelas([tabela]) == []


def test_sanitizar_pii_preserva_cnpj_e_valores() -> None:
    bruto = (
        "Credor CNPJ 01.858.774/0001-10 | Cliente CPF 123.456.789-00 | "
        "Email cliente@teste.com | Tel (38) 99999-1234 | CEP 39300-000 | "
        "Valor financiado R$ 29.691,22."
    )
    limpo = sanitizar_pii_para_ia(bruto)
    assert "01.858.774/0001-10" in limpo
    assert "29.691,22" in limpo
    assert "123.456.789-00" not in limpo
    assert "cliente@teste.com" not in limpo
    assert "99999-1234" not in limpo
    assert "39300-000" not in limpo


def test_auditor_detecta_todos_os_6_red_flags() -> None:
    contrato = ContratoExtraido(
        local_assinatura_cidade="MONTES CLAROS",
        local_assinatura_uf="MG",
        valor_liquido_liberado=24002.00,
        valor_total_financiado=30000.00,  # divergência proposital
        iof_total=942.28,
        seguros=[
            SeguroExtraido(
                nome_literal="Seguro Proteção Financeira Total",
                valor_premio=2066.14,
                financiado_junto=True,
                forma_custeio_declarada="Boleto bancário / 100% custeado pelo Seguro",
                termo_apartado=False,
                opcao_recusa_explicita=False,
                liberdade_escolha_seguradora=False,
                coberturas=[
                    CoberturaSeguro(
                        tipo="Desemprego Involuntário",
                        valor=1005.18,
                        elegibilidade="Vínculo CLT de 365 dias",
                    )
                ],
                pagina=8,
            )
        ],
    )
    alertas = auditar_contrato(
        contrato,
        profissao_cliente="TRABALHADOR RURAL",
        domicilio_cidade="SÃO FRANCISCO",
        domicilio_uf="MG",
        texto_completo="Cláusula 7 Oferta Combo sujeita a alteração de taxa.",
    )
    tipos = {a.tipo for a in alertas}
    assert tipos == {
        "seguro_incompativel_profissao",
        "oferta_combo",
        "contradicao_cobranca",
        "venda_casada",
        "divergencia_matematica",
        "foro_desfavoravel",
    }


def test_extrair_ccb_pipeline_hibrido_e_revisao_humana(tmp_path: Path) -> None:
    pdf_path = tmp_path / "ccb_pan.pdf"
    _criar_pdf_texto(
        pdf_path,
        [
            "BANCO PAN S.A. - CNPJ 59.285.411/0001-13 - CÉDULA DE CRÉDITO BANCÁRIO",
            "Cliente CPF 111.222.333-44 | Valor Líquido R$ 20.000,00 | Total Financiado R$ 23.000,00",
            "Seguro Prestamista R$ 1.500,00 | Tarifa de Confecção de Cadastro R$ 1.000,00 | IOF R$ 500,00",
        ],
    )

    retorno_ia = ContratoExtraido(
        instituicao_financeira=InstituicaoFinanceira(nome_curto="Pan"),
        data_contratacao=date(2026, 6, 15),
        valor_liquido_liberado=20000.00,
        valor_total_financiado=24000.00,  # erro simulado da IA para testar baixa confiança
        prazo_meses=36,
        valor_parcela=900.00,
        taxa_juros_mensal_pct=2.10,
        seguros=[
            SeguroExtraido(
                nome_literal="Seguro Prestamista",
                categoria="outro",
                valor_premio=1500.00,
                pagina=1,
            )
        ],
        tarifas_acessorias=[
            TarifaAcessoria(
                nome_literal="Tarifa de Confecção de Cadastro",
                categoria_canonica="outro",
                valor=1000.00,
                pagina=1,
            )
        ],
        iof_total=500.00,
        nivel_confianca="alto",
    )

    mock_ia = _MockProvedorIA(retorno_ia)
    extraido = extrair_ccb(pdf_path, provedor_ia=mock_ia, redact_pii=True)

    assert "111.222.333-44" not in mock_ia.ultimo_prompt
    assert "59.285.411/0001-13" in mock_ia.ultimo_prompt
    assert extraido.instituicao_financeira.razao_social == "BANCO PAN S.A."
    assert extraido.tarifas_acessorias[0].categoria_canonica == "tarifa_cadastro"
    assert extraido.seguros[0].categoria == "prestamista"
    assert extraido.nivel_confianca == "baixo"  # rebaixado por divergência matemática

    # Human-in-the-loop corrige total financiado -> equação fecha e confiança sobe
    validado = validar_extracao_humana(extraido, {"valor_total_financiado": 23000.00})
    assert validado.nivel_confianca == "alto"
    assert not any(a.tipo == "divergencia_matematica" for a in validado.alertas_auditoria)


def test_extrair_ccb_escaneado_envia_imagem_e_limpa_temporarios(tmp_path: Path) -> None:
    foto = tmp_path / "scan_omni.png"
    Image.new("RGB", (300, 300), (255, 255, 255)).save(foto)
    pdf_scan = tmp_path / "omni_scan.pdf"
    foto_para_pdf([foto], pdf_scan)

    retorno = ContratoExtraido(
        instituicao_financeira=InstituicaoFinanceira(nome_curto="Omni"),
        valor_liquido_liberado=10000.00,
        valor_total_financiado=10500.00,
        iof_total=500.00,
        nivel_confianca="alto",
    )
    mock_ia = _MockProvedorIA(retorno)
    res = extrair_ccb(pdf_scan, provedor_ia=mock_ia, limpar_temp=True)

    assert mock_ia.paginas_escaneadas_enviadas == [1]
    assert res.instituicao_financeira.cnpj == "92.228.410/0001-02"
    assert res.nivel_confianca == "medio"  # documento escaneado limitado a medio até revisão
