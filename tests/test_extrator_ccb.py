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


def test_extrator_regex_santander_cdc_taxas_valores_seguros_tarifas(tmp_path: Path) -> None:
    from adv_tech.calculo import calcular
    from adv_tech.extrator_ccb import extrair_ccb_regex

    pdf_path = tmp_path / "santander_cdc.pdf"
    _criar_pdf_texto(
        pdf_path,
        [
            "SANTANDER SOCIEDADE DE CRÉDITO, FINANCIAMENTO E INVESTIMENTOS S.A. CNPJ: 07.707.650/0001-10",
            "OPERAÇÃO Nº 128701556/709223960",
            "B.1 Valor do veículo à vista R$ 75.990,00",
            "B.6 Seguro Prestamista: Seguro Prestamista CDC Financiado: sim R$ 1.210,38",
            "Seguro Acidente Pessoal: Seguro Acidentes Pessoais Financiado: sim R$ 6.339,32",
            "Seguro Auto: Completo Financiado: sim R$ 2.485,36",
            "Seguro Mão na Roda: Mão na Roda Financiado: sim R$ 800,00",
            "B.8 Registro contrato – Cartório – financiado: não R$ 0,00",
            "B.9 Registro contrato-órgão de trânsito – financiado: sim R$ 736,00",
            "C.1 Valor da entrada R$ 0,00",
            "C.2 Valor Líquido Liberado (B.1+B.2+B.3+B.4+B.5+B.7-C.1) R$ 75.990,00",
            "D.1 Tarifa de cadastro R$ 1.199,00",
            "D.2 Tarifa de avaliação de bem R$ 799,00",
            "E.1 Valor total a ser financiado sem impostos (B.10 - C.1 + D.3) R$ 89.559,06",
            "E.2 IOF – financiado R$ 2.537,15",
            "E.3 IOF – adicional R$ 340,30",
            "E.4 Total de impostos a serem financiados R$ 2.877,45",
            "F.1 Data do 1º Vencimento: 30/04/2026 | F.2 Número de Parcelas mensais: 48",
            "F.4 Taxa de juros remuneratórios: diária: % a.d.: 0,05% mensal: % a.m.: 1,65% anual: % a.a.: 21,68%",
            "F.5 Valor de cada parcela mensal R$ 2.800,67",
            "F.6 VALOR TOTAL FINANCIADO (COM IMPOSTOS) (E.1 + E.4) R$ 92.436,51",
            "G VALOR TOTAL PAGO AO FINAL (soma das parcelas + C.1 valor da entrada) R$ 134.432,16",
            "H CET % a.m.: 2,58% CET % a.a.: 36,39%",
            "I Local: BRASILIA Hora: 17:09:54 Data: 31/03/2026",
            "SAC - Reclamações, cancelamentos, sugestões e informações gerais 0800 762 7777.",
            "PROPOSTA DE ADESÃO SEGURO MÃO NA RODA",
            "IOF R$ 54,98 | DANOS POR TENTATIVAS DE ROUBO E FURTO R$ 327,81",
        ],
    )

    contrato, _ = extrair_ccb_regex(pdf_path)

    assert contrato.instituicao_financeira.nome_curto == "Santander"
    assert contrato.data_contratacao == date(2026, 3, 31)
    assert contrato.sistema_amortizacao == "nao_informado"
    assert contrato.valor_bem_ou_credito == 75990.00
    assert contrato.valor_entrada == 0.0
    assert contrato.valor_liquido_liberado == 75990.00
    assert contrato.valor_total_financiado == 92436.51
    assert contrato.valor_parcela == 2800.67
    assert contrato.prazo_meses == 48
    assert contrato.taxa_juros_diaria_pct == 0.05
    assert contrato.taxa_juros_mensal_pct == 1.65
    assert contrato.taxa_juros_anual_pct == 21.68
    assert contrato.cet_mensal_pct == 2.58
    assert contrato.cet_anual_pct == 36.39
    assert contrato.iof_total == 2877.45

    assert round(sum(s.valor_premio for s in contrato.seguros), 2) == 10835.06
    assert round(sum(t.valor for t in contrato.tarifas_acessorias), 2) == 2734.00
    assert {t.categoria_canonica for t in contrato.tarifas_acessorias} == {
        "tarifa_cadastro",
        "tarifa_avaliacao",
        "registro_contrato",
    }

    # Cobertura de apólice com LMI/FRANQUIA não deve ser extraída como seguro autônomo
    assert (
        _extrair_seguros_de_tabelas(
            [
                [
                    ["COBERTURAS", "LMI", "PRÊMIO", "FRANQUIA"],
                    ["DANOS POR ROUBO E FURTO", "R$ 1.000,00", "R$ 327,81", "R$ 100,00"],
                ]
            ]
        )
        == []
    )

    res = calcular(contrato, parcelas_pagas=10, taxa_bacen_mensal_pct=1.98, incluir_dobro_cdc=True)
    assert res.equacao_valida is True
    assert res.diferenca_equacao == 0.0
    assert res.razao_juros == 0.8333
    assert res.valor_incontroverso == 2375.98
    assert res.valor_causa == 13590.08


def test_provedor_gemini_fallback_entre_modelos(monkeypatch) -> None:
    from google import genai
    from google.genai import errors as genai_errors

    from adv_tech.extrator_ccb.extrator import ProvedorGemini
    from adv_tech.motor_pdf import ResultadoPagina, ResultadoPDF

    tentativas: list[str] = []

    class _FakeResp:
        def __init__(self, payload: str) -> None:
            self.text = payload

    class _FakeModels:
        def generate_content(self, *, model: str, contents, config=None):
            tentativas.append(model)
            if model == "gemini-2.0-flash":
                raise genai_errors.ClientError(404, {"error": {"message": "not found"}})
            if model == "gemini-3.8-flash":
                raise genai_errors.ServerError(503, {"error": {"message": "pico 503"}})
            return _FakeResp('{"valor_total_financiado": 10000.0, "prazo_meses": 24}')

    class _FakeClient:
        def __init__(self, api_key: str) -> None:
            self.api_key = api_key
            self.models = _FakeModels()

    monkeypatch.setattr(genai, "Client", _FakeClient)

    provedor = ProvedorGemini(api_key="AQ.test-key", model="gemini-2.0-flash")
    pdf_fake = ResultadoPDF(
        paginas=[ResultadoPagina(numero=1, texto="CCB teste", tem_texto=True)],
        total_paginas=1,
        tipo="digital",
    )
    contrato = provedor.extrair(pdf_fake, "Extrair CCB")
    assert tentativas == ["gemini-2.0-flash", "gemini-3.8-flash", "gemini-3.5-flash-lite"]
    assert contrato.valor_total_financiado == 10000.0
    assert contrato.prazo_meses == 24
