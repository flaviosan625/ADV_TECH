"""Integração do template, mapeamento de foro e laudo com cálculos sintéticos."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pytest
from docx import Document
from jinja2 import UndefinedError
from pypdf import PdfReader

from adv_tech.calculo import TaxaBacen, calcular
from adv_tech.calculo.amortizacao import gerar_tabela_sac
from adv_tech.extrator_ccb.normalizador import normalizar_contrato_extraido
from adv_tech.extrator_ccb.schemas import (
    AlertaAuditoria,
    BemOperacao,
    ContratoExtraido,
    InstituicaoFinanceira,
    SeguroExtraido,
    TarifaAcessoria,
)
from adv_tech.gerador import (
    DadosAutor,
    DadosBem,
    DadosPatrono,
    flexionar_genero,
    gerar_laudo_pdf,
    gerar_peticao,
    preparar_contexto_peticao,
    resolver_comarca,
)
from adv_tech.gerador.formatacao import moeda

TEMPLATE = Path(__file__).resolve().parents[1] / "templates" / "revisional_veiculo_v1.docx"


def contrato_sintetico(nome_banco: str = "Banco BV", cnpj: str = "01.858.774/0001-10") -> ContratoExtraido:
    return ContratoExtraido(
        instituicao_financeira=InstituicaoFinanceira(nome_curto=nome_banco, cnpj=cnpj),
        numero_contrato_ccb="CCB-TESTE-001",
        numero_cac="CAC-TESTE-001",
        data_contratacao=date(2026, 6, 15),
        modalidade="veiculo_pf",
        sistema_amortizacao="price",
        valor_liquido_liberado=9200,
        valor_total_financiado=10000,
        prazo_meses=48,
        valor_parcela=330,
        taxa_juros_mensal_pct=2.0,
        taxa_juros_anual_pct=26.8,
        seguros=[
            SeguroExtraido(nome_literal="Proteção financeira teste", valor_premio=300),
        ],
        tarifas_acessorias=[
            TarifaAcessoria(nome_literal="Cadastro teste", categoria_canonica="tarifa_cadastro", valor=400),
            TarifaAcessoria(nome_literal="Avaliação teste", categoria_canonica="tarifa_avaliacao", valor=100),
        ],
        alertas_auditoria=[
            AlertaAuditoria(
                tipo="seguro_incompativel_profissao", descricao="Alerta sintético de cobertura"
            ),
            AlertaAuditoria(tipo="oferta_combo", descricao="Alerta sintético de oferta"),
        ],
    )


def autor_sintetico(genero: str = "F") -> DadosAutor:
    return DadosAutor(
        nome_completo="Pessoa Exemplo",
        genero=genero,
        estado_civil_base="divorciad",
        profissao_base="profissional autônom",
        cpf="000.000.000-00",
        endereco="Rua Exemplo, 10",
        cep="39400-001",
        cidade="Montes Claros",
        uf="MG",
    )


def patrono_sintetico() -> DadosPatrono:
    return DadosPatrono(nome="Patrono Exemplo", oab_uf="MG", oab_numero="000000")


def _texto_docx(caminho: Path) -> str:
    doc = Document(caminho)
    return "\n".join(
        [p.text for p in doc.paragraphs]
        + [c.text for tabela in doc.tables for linha in tabela.rows for c in linha.cells]
    )


def test_flexao_e_mapeamento_foro() -> None:
    assert flexionar_genero("brasileir", "M") == "brasileiro"
    assert flexionar_genero("brasileir", "F") == "brasileira"
    assert flexionar_genero("obrigad", "F") == "obrigada"
    assert resolver_comarca("39400-001", "Montes Claros", "MG").sistema_e_cidade == "eproc - Montes Claros/MG"
    assert resolver_comarca("01000-001", "São Paulo", "SP").sistema == "eproc"
    assert resolver_comarca("40010-000", "Salvador", "BA").sistema == "PJe"
    assert resolver_comarca(cidade="Montes Claros", uf="MG").cep_confirmado is False
    foro_sem_cep = resolver_comarca("69900-000", "Montes Claros", "MG")
    assert foro_sem_cep.cep_confirmado is False
    assert foro_sem_cep.fonte_cep == ""
    with pytest.raises(ValueError, match="diverge"):
        resolver_comarca("39400-001", "São Paulo", "SP")
    with pytest.raises(LookupError):
        resolver_comarca("69900-000", "Rio Branco", "AC")
    with pytest.raises(ValueError, match="CEP"):
        resolver_comarca("CEP: 39400-001", "Montes Claros", "MG")


def test_catalogo_customizado_suporta_e_saj(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "comarcas.yaml").write_text(
        """comarcas:
  - cidade: Cidade Teste
    uf: ZZ
    comarca: Comarca Teste
    sistema: e-SAJ
    faixas_cep: [[12345000, 12345999]]
    fonte_sistema: https://exemplo.invalid/tribunal
    revisado_em: 2026-11-29
""",
        encoding="utf-8",
    )
    monkeypatch.setenv("ADV_TECH_CONFIG_DIR", str(tmp_path))
    foro = resolver_comarca("12345-100", "Cidade Teste", "ZZ")
    assert foro.sistema_e_cidade == "e-SAJ - Cidade Teste/ZZ"


@pytest.mark.parametrize(
    ("banco", "cnpj", "razao"),
    [
        ("Banco BV", "01.858.774/0001-10", "BANCO BV S.A."),
        ("Itaú", "", "ITAÚ UNIBANCO S.A."),
        ("Banco Pan", "", "BANCO PAN S.A."),
    ],
)
def test_catalogo_financeiras_e_fallback(banco: str, cnpj: str, razao: str) -> None:
    contrato = contrato_sintetico(banco, cnpj)
    resultado = calcular(contrato, parcelas_pagas=4)
    contexto = preparar_contexto_peticao(
        autor_sintetico(), patrono_sintetico(), contrato, resultado,
    )
    assert contexto["reu"]["razao_social"] == razao
    assert contexto["reu"]["endereco"]
    assert contexto["resultado"]["valor_causa"] == resultado.valor_causa


def test_financeira_fora_do_catalogo_usa_ccb() -> None:
    contrato = contrato_sintetico()
    contrato.instituicao_financeira = InstituicaoFinanceira(
        nome_curto="Nova Financeira",
        razao_social="NOVA FINANCEIRA S.A.",
        cnpj="11.111.111/0001-11",
        endereco="Endereço extraído da CCB de teste",
    )
    contrato = normalizar_contrato_extraido(contrato)
    resultado = calcular(contrato)
    contexto = preparar_contexto_peticao(
        autor_sintetico(), patrono_sintetico(), contrato, resultado
    )
    assert contexto["reu"]["razao_social"] == "NOVA FINANCEIRA S.A."
    assert contexto["reu"]["cnpj"] == "11.111.111/0001-11"
    assert contexto["reu"]["endereco"] == "Endereço extraído da CCB de teste"


def test_cnpj_divergente_nao_herda_dados_do_catalogo() -> None:
    contrato = contrato_sintetico("Banco BV", "11.111.111/0001-11")
    resultado = calcular(contrato)
    with pytest.raises(ValueError, match="Razão social, CNPJ e endereço"):
        preparar_contexto_peticao(autor_sintetico(), patrono_sintetico(), contrato, resultado)
    contrato.instituicao_financeira.razao_social = "BANCO DE TESTE S.A."
    contrato.instituicao_financeira.endereco = "Endereço comprovado na CCB"
    resultado = calcular(contrato)
    contexto = preparar_contexto_peticao(
        autor_sintetico(), patrono_sintetico(), contrato, resultado
    )
    assert contexto["reu"]["razao_social"] == "BANCO DE TESTE S.A."
    assert contexto["reu"]["endereco"] == "Endereço comprovado na CCB"


def test_cnpj_catalogado_prioriza_razao_social_verificada() -> None:
    contrato = contrato_sintetico()
    contrato.instituicao_financeira.razao_social = "Nome incompleto extraído"
    resultado = calcular(contrato)
    contexto = preparar_contexto_peticao(
        autor_sintetico(), patrono_sintetico(), contrato, resultado
    )
    assert contexto["reu"]["razao_social"] == "BANCO BV S.A."


@pytest.mark.parametrize(
    ("banco", "principal", "premio", "tarifa", "taxa"),
    [
        ("Itaú", 12000.0, 450.0, 240.0, 1.8),
        ("Banco Pan", 15000.0, 600.0, 360.0, 2.2),
    ],
)
def test_documentos_com_duas_financeiras_e_numeros_distintos(
    tmp_path: Path, banco: str, principal: float, premio: float, tarifa: float, taxa: float,
) -> None:
    contrato = contrato_sintetico(banco, "")
    contrato.numero_contrato_ccb = f"CCB-{banco.replace(' ', '-')}"
    contrato.valor_total_financiado = principal
    contrato.seguros[0].valor_premio = premio
    contrato.tarifas_acessorias[0].valor = tarifa
    contrato.tarifas_acessorias[1].valor = 0
    contrato.valor_liquido_liberado = principal - premio - tarifa
    contrato.taxa_juros_mensal_pct = taxa
    contrato.valor_parcela = 450 if banco == "Itaú" else 600
    resultado = calcular(contrato, parcelas_pagas=6)
    assert resultado.equacao_valida
    contexto = preparar_contexto_peticao(
        autor_sintetico(), patrono_sintetico(), contrato, resultado
    )
    texto_docx = _texto_docx(gerar_peticao(TEMPLATE, contexto, tmp_path / "peticao.docx"))
    texto_pdf = "\n".join(
        pagina.extract_text()
        for pagina in PdfReader(gerar_laudo_pdf(contrato, resultado, tmp_path / "laudo.pdf")).pages
    )
    assert moeda(principal) in texto_docx and moeda(principal) in texto_pdf
    assert moeda(premio) in texto_docx
    assert moeda(resultado.valor_causa) in texto_docx and moeda(resultado.valor_causa) in texto_pdf
    assert contexto["reu"]["razao_social"] in texto_docx


def test_peticao_docxtpl_condicionais_genero_e_tabelas(tmp_path: Path) -> None:
    contrato = contrato_sintetico()
    resultado = calcular(contrato, parcelas_pagas=4, taxa_bacen_mensal_pct=1.0)
    assert resultado.alerta_abusividade_bacen is True
    contexto = preparar_contexto_peticao(
        autor_sintetico("F"), patrono_sintetico(), contrato, resultado,
        endereco_reu="Endereço de teste da ré",
        dados_bem=DadosBem(marca="Marca Teste", modelo="Modelo Teste"),
        tutela_busca_apreensao=True,
        fundamento_tutela="Risco documentado de apreensão no caso de teste.",
        justica_gratuita=True,
        fundamento_gratuidade="Declaração de insuficiência juntada no caso de teste.",
        data_geracao=date(2026, 11, 29),
    )
    caminho = gerar_peticao(TEMPLATE, contexto, tmp_path / "peticao_f.docx")
    texto = _texto_docx(caminho)
    assert "brasileira" in texto
    assert "inscrita" in texto
    assert "divorciada" in texto
    assert "profissional autônoma" in texto
    assert "R$ 10.000,00" in texto
    assert "R$ 800,00" in texto
    assert "Proteção financeira teste" in texto
    assert "Cadastro teste" in texto
    assert "Cenário" in texto and "R$" in texto
    assert "Expurgo de seguros" in texto
    assert "Taxa: 2,00%" in texto
    assert "Marca Teste" in texto
    assert "Tema 972" in texto
    assert "A Autora não pode ser obrigada" in texto
    assert "possível incompatibilidade" in texto
    assert "oferta conjunta" in texto
    assert "Tutela de urgência" in texto
    assert "Justiça gratuita" in texto
    assert "parâmetro de alerta" in texto
    assert "{%" not in texto and "{{" not in texto

    contrato.alertas_auditoria.clear()
    contrato.seguros.clear()
    contrato.tarifas_acessorias.clear()
    contrato.valor_liquido_liberado = 10000
    resultado_m = calcular(contrato)
    contexto_m = preparar_contexto_peticao(
        autor_sintetico("M"), patrono_sintetico(), contrato, resultado_m,
        endereco_reu="Endereço de teste da ré",
    )
    texto_m = _texto_docx(gerar_peticao(TEMPLATE, contexto_m, tmp_path / "peticao_m.docx"))
    assert "brasileiro" in texto_m and "inscrito" in texto_m
    assert "Seguro prestamista" not in texto_m
    assert "Seguros identificados" not in texto_m
    assert "Tarifas e despesas identificadas" not in texto_m
    assert "Tutela de urgência" not in texto_m
    assert "Justiça gratuita" not in texto_m
    assert "A documentação contém indício" not in texto_m

    contrato.bem = BemOperacao(marca="Marca da CCB", placa="ABC1D23")
    contexto_bem = preparar_contexto_peticao(
        autor_sintetico("M"), patrono_sintetico(), contrato, resultado_m,
        endereco_reu="Endereço de teste da ré",
    )
    assert "Marca da CCB" in contexto_bem["descricao_bem"]


def test_blocos_cobranca_e_tarifas_especificas(tmp_path: Path) -> None:
    contrato = contrato_sintetico()
    contrato.alertas_auditoria.append(
        AlertaAuditoria(tipo="contradicao_cobranca", descricao="Alerta sintético de cobrança")
    )
    contrato.tarifas_acessorias.extend(
        [
            TarifaAcessoria(
                nome_literal="Registro teste", categoria_canonica="registro_contrato", valor=50
            ),
            TarifaAcessoria(
                nome_literal="Serviço teste", categoria_canonica="servicos_terceiros", valor=60
            ),
        ]
    )
    contrato.valor_liquido_liberado -= 110
    resultado = calcular(contrato)
    contexto = preparar_contexto_peticao(
        autor_sintetico(), patrono_sintetico(), contrato, resultado,
        endereco_reu="Endereço de teste da ré",
    )
    texto = _texto_docx(gerar_peticao(TEMPLATE, contexto, tmp_path / "blocos.docx"))
    assert "divergência sinalizada" in texto
    assert "Despesa de registro do contrato" in texto
    assert "Serviços de terceiros" in texto


def test_peticao_recusa_dados_ausentes(tmp_path: Path) -> None:
    contrato = contrato_sintetico()
    contrato.instituicao_financeira = InstituicaoFinanceira(
        nome_curto="Financeira sem cadastro", razao_social="FINANCEIRA TESTE S.A.",
        cnpj="11.111.111/0001-11",
    )
    resultado = calcular(contrato)
    with pytest.raises(ValueError, match="endereço da ré"):
        preparar_contexto_peticao(autor_sintetico(), patrono_sintetico(), contrato, resultado)
    with pytest.raises(ValueError, match="Fundamento da tutela"):
        preparar_contexto_peticao(
            autor_sintetico(), patrono_sintetico(), contrato, resultado,
            endereco_reu="Endereço de teste", tutela_busca_apreensao=True,
        )
    with pytest.raises(UndefinedError):
        gerar_peticao(TEMPLATE, {}, tmp_path / "invalida.docx")


def test_vinculo_resultado_ccb_e_cep_exigem_conferencia(tmp_path: Path) -> None:
    contrato = contrato_sintetico()
    resultado = calcular(contrato)
    outra_ccb = contrato.model_copy(deep=True)
    outra_ccb.numero_contrato_ccb = "CCB-TESTE-002"
    with pytest.raises(ValueError, match="outra versão da CCB"):
        preparar_contexto_peticao(
            autor_sintetico(), patrono_sintetico(), outra_ccb, resultado,
        )
    with pytest.raises(ValueError, match="outra versão da CCB"):
        gerar_laudo_pdf(outra_ccb, resultado, tmp_path / "misturado.pdf")
    assert not (tmp_path / "misturado.pdf").exists()
    with pytest.raises(ValueError, match="recalcule"):
        gerar_laudo_pdf(
            contrato, resultado.model_copy(update={"assinatura_contrato": ""}),
            tmp_path / "antigo.pdf",
        )

    autor = autor_sintetico()
    autor.cep = "69900-000"
    with pytest.raises(ValueError, match="CEP fora da faixa"):
        preparar_contexto_peticao(autor, patrono_sintetico(), contrato, resultado)
    contexto = preparar_contexto_peticao(
        autor, patrono_sintetico(), contrato, resultado,
        foro_confirmado_manualmente=True,
    )
    assert contexto["foro"]["cep_confirmado"] is False
    assert contexto["foro_confirmado_manualmente"] is True


def test_tabela_docx_cenario_com_cabecalho_repetido() -> None:
    documento = Document(TEMPLATE)
    tabela = documento.tables[-1]
    assert len(tabela.columns) == 4
    assert all(celula.paragraphs[0].runs[0].bold for celula in tabela.rows[0].cells)
    assert "tblHeader" in tabela.rows[0]._tr.xml
    assert "cenario.descricao" in tabela.rows[2].cells[0].text


def test_laudo_pdf_com_cenarios_e_memoria(tmp_path: Path) -> None:
    contrato = contrato_sintetico()
    detalhe = TaxaBacen(
        modalidade="veiculo_pf", serie_mensal=25471,
        taxa_mensal_pct=1.5, competencia="06/2026",
        fonte_url=(
            "https://api.bcb.gov.br/dados/serie/bcdata.sgs.25471/dados?formato=json"
            "&dataInicial=01/06/2026&dataFinal=30/06/2026"
        ),
    )
    resultado = calcular(contrato, parcelas_pagas=4, taxa_bacen_detalhada=detalhe)
    caminho = gerar_laudo_pdf(
        contrato, resultado, tmp_path / "laudo.pdf",
        data_emissao=date(2026, 11, 29),
    )
    leitor = PdfReader(caminho)
    texto = "\n".join(pagina.extract_text() for pagina in leitor.pages)
    assert len(leitor.pages) >= 2
    assert "LAUDO TÉCNICO DE CÁLCULO" in texto
    assert "Cenário C" in texto
    assert "25471" in texto and "06/2026" in texto
    assert "Diferença (total - soma)" in texto
    assert "Valor da causa" in texto
    assert "Página" in texto
    assert moeda(resultado.valor_causa) in texto
    assert resultado.ressalva_tema_1378_stj in re.sub(r"\s+", " ", texto)
    assert "48" in texto

    sem_bacen = calcular(contrato, parcelas_pagas=4)
    caminho_ab = gerar_laudo_pdf(contrato, sem_bacen, tmp_path / "laudo_ab.pdf")
    texto_ab = "\n".join(p.extract_text() for p in PdfReader(caminho_ab).pages)
    assert "Cenário C" not in texto_ab
    assert "Taxa média BACEN não fornecida" in texto_ab
    with pytest.raises(ValueError, match="Memória do valor da causa"):
        gerar_laudo_pdf(
            contrato, resultado.model_copy(update={"valor_causa": resultado.valor_causa + 1}),
            tmp_path / "inconsistente.pdf",
        )


def test_laudo_caso_bv_financeiro_sem_dados_pessoais(tmp_path: Path) -> None:
    contrato = ContratoExtraido(
        instituicao_financeira=InstituicaoFinanceira(
            razao_social="BANCO BV S.A.", cnpj="01.858.774/0001-10"
        ),
        numero_contrato_ccb="CASO-BV-ANONIMIZADO",
        data_contratacao=date(2026, 7, 27),
        modalidade="veiculo_pf",
        sistema_amortizacao="price",
        valor_liquido_liberado=24002.00,
        valor_total_financiado=29691.22,
        prazo_meses=48,
        valor_parcela=1030.00,
        taxa_juros_mensal_pct=2.28,
        taxa_juros_anual_pct=31.02,
        seguros=[
            SeguroExtraido(nome_literal="Proteção financeira", valor_premio=2066.14),
            SeguroExtraido(
                nome_literal="Acidentes pessoais", categoria="acidentes_pessoais",
                valor_premio=509.35,
            ),
        ],
        tarifas_acessorias=[
            TarifaAcessoria(nome_literal="Cadastro", categoria_canonica="tarifa_cadastro", valor=1399),
            TarifaAcessoria(nome_literal="Avaliação", categoria_canonica="tarifa_avaliacao", valor=479),
            TarifaAcessoria(nome_literal="Registro", categoria_canonica="registro_contrato", valor=293.45),
        ],
        iof_total=942.28,
    )
    resultado = calcular(contrato, parcelas_pagas=5, taxa_bacen_mensal_pct=1.98)
    assert resultado.equacao_valida
    caminho = gerar_laudo_pdf(contrato, resultado, tmp_path / "bv_sem_pii.pdf")
    texto = "\n".join(p.extract_text() for p in PdfReader(caminho).pages)
    assert "R$ 4.746,94" in texto
    assert "R$ 5.689,22" in texto
    assert "CASO-BV-ANONIMIZADO" in texto


def test_laudo_sac_com_parcelas_variaveis(tmp_path: Path) -> None:
    contrato = contrato_sintetico()
    contrato.sistema_amortizacao = "sac"
    resultado = calcular(contrato, parcelas_pagas=5)
    caminho = gerar_laudo_pdf(contrato, resultado, tmp_path / "laudo_sac.pdf")
    texto = "\n".join(p.extract_text() for p in PdfReader(caminho).pages)
    tabela = gerar_tabela_sac(10000, 2.0, 48)
    assert tabela[0].parcela > tabela[-1].parcela
    assert moeda(tabela[0].parcela) in texto
    assert moeda(tabela[-1].parcela) in texto
    assert moeda(resultado.economia_vincendas_valor_causa) in texto


def test_bacen_detalhado_precisa_corresponder_a_ccb() -> None:
    contrato = contrato_sintetico()
    detalhe = TaxaBacen(
        modalidade="veiculo_pf", serie_mensal=25471,
        taxa_mensal_pct=1.5, competencia="06/2026",
        fonte_url=(
            "https://api.bcb.gov.br/dados/serie/bcdata.sgs.25471/dados?formato=json"
            "&dataInicial=01/06/2026&dataFinal=30/06/2026"
        ),
    )
    with pytest.raises(ValueError, match="Modalidade"):
        calcular(contrato, taxa_bacen_detalhada=detalhe.model_copy(update={"modalidade": "pronampe"}))
    with pytest.raises(ValueError, match="Série"):
        calcular(contrato, taxa_bacen_detalhada=detalhe.model_copy(update={"serie_mensal": 25444}))
    with pytest.raises(ValueError, match="Competência"):
        calcular(contrato, taxa_bacen_detalhada=detalhe.model_copy(update={"competencia": "01/2027"}))
    with pytest.raises(ValueError, match="Fonte BACEN"):
        calcular(contrato, taxa_bacen_detalhada=detalhe.model_copy(update={"fonte_url": "https://example.com"}))
    with pytest.raises(ValueError, match="não cobre"):
        calcular(contrato, taxa_bacen_detalhada=detalhe.model_copy(update={
            "fonte_url": (
                "https://api.bcb.gov.br/dados/serie/bcdata.sgs.25471/dados?formato=json"
                "&dataInicial=01/01/2026&dataFinal=31/01/2026"
            )
        }))


def test_laudo_explicita_hipotese_price_sem_sistema_na_ccb(tmp_path: Path) -> None:
    contrato = contrato_sintetico()
    contrato.sistema_amortizacao = "nao_informado"
    resultado = calcular(contrato)
    texto = "\n".join(
        pagina.extract_text()
        for pagina in PdfReader(gerar_laudo_pdf(contrato, resultado, tmp_path / "hipotese.pdf")).pages
    )
    assert "Price como hipótese de simulação" in re.sub(r"\s+", " ", texto)
