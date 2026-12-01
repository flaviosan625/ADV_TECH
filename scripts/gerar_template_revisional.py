"""Recria o template-base DOCX da petição revisional do Issue #16."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

DESTINO = Path(__file__).resolve().parents[1] / "templates" / "revisional_veiculo_v1.docx"


def criar_template() -> Path:
    documento = Document()
    secao = documento.sections[0]
    secao.top_margin = Cm(2.3)
    secao.bottom_margin = Cm(2.3)
    secao.left_margin = Cm(2.6)
    secao.right_margin = Cm(2.4)

    normal = documento.styles["Normal"]
    normal.font.name = "Arial"
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = RGBColor(0, 0, 0)
    normal.paragraph_format.space_after = Pt(7)
    normal.paragraph_format.line_spacing = 1.25
    for nome, tamanho in [("Title", 15), ("Heading 1", 11.5), ("Heading 2", 10.5)]:
        estilo = documento.styles[nome]
        estilo.font.name = "Arial"
        estilo.font.size = Pt(tamanho)
        estilo.font.bold = True
        estilo.font.color.rgb = RGBColor(0, 0, 0)
        estilo.paragraph_format.space_before = Pt(11)
        estilo.paragraph_format.space_after = Pt(5)
        estilo.paragraph_format.keep_with_next = True
    title_ppr = documento.styles["Title"]._element.get_or_add_pPr()
    title_border = title_ppr.find(qn("w:pBdr"))
    if title_border is not None:
        title_ppr.remove(title_border)

    def par(texto: str, estilo: str | None = None) -> None:
        p = documento.add_paragraph(style=estilo)
        p.add_run(texto)  # Jinja permanece inteiro em um único XML run.

    def tag(texto: str) -> None:
        p = documento.add_paragraph()
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.space_before = Pt(0)
        p.add_run(texto)

    def tabela(
        cabecalhos: list[str], iteravel: str, nome: str, campos: list[str],
        larguras_cm: list[float] | None = None,
    ) -> None:
        tab = documento.add_table(rows=1, cols=len(cabecalhos))
        tab.style = "Table Grid"
        tab.autofit = False
        larguras_cm = larguras_cm or [16.0 / len(cabecalhos)] * len(cabecalhos)
        for coluna, largura in zip(tab.columns, larguras_cm, strict=True):
            coluna.width = Cm(largura)
        cabecalho_trpr = tab.rows[0]._tr.get_or_add_trPr()
        cabecalho_trpr.append(OxmlElement("w:tblHeader"))
        for indice, (celula, titulo) in enumerate(zip(tab.rows[0].cells, cabecalhos, strict=True)):
            celula.width = Cm(larguras_cm[indice])
            celula.text = titulo
            celula.paragraphs[0].runs[0].bold = True
            sombra = OxmlElement("w:shd")
            sombra.set(qn("w:fill"), "E9EDF1")
            celula._tc.get_or_add_tcPr().append(sombra)
        inicio = tab.add_row()
        inicio.cells[0].text = "{%tr for " + nome + " in " + iteravel + " %}"
        dados = tab.add_row()
        for indice, (celula, campo) in enumerate(zip(dados.cells, campos, strict=True)):
            celula.text = campo
            celula.width = Cm(larguras_cm[indice])
            celula.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        fim = tab.add_row()
        fim.cells[0].text = "{%tr endfor %}"
        for linha in tab.rows:
            for celula in linha.cells:
                for p in celula.paragraphs:
                    p.paragraph_format.space_after = Pt(2)
                    p.paragraph_format.space_before = Pt(2)
                    for run in p.runs:
                        run.font.size = Pt(8.5)

    titulo = documento.add_paragraph(style="Title")
    titulo.alignment = WD_ALIGN_PARAGRAPH.CENTER
    titulo.add_run("PETIÇÃO INICIAL REVISIONAL DE CONTRATO BANCÁRIO")
    par("Excelentíssimo Juízo de Direito de uma das Varas Cíveis da Comarca de {{ foro.comarca }}/{{ foro.uf }}")
    par(
        '{{ autor.nome_completo }}, {{ autor.nacionalidade_base | genero(autor.genero) }}, '
        '{{ "inscrit" | genero(autor.genero) }} no CPF sob nº {{ autor.cpf }}, '
        'residente em {{ autor.endereco }}, {{ autor.cidade }}/{{ autor.uf }}, CEP {{ autor.cep }}, '
        'por sua representação processual, propõe AÇÃO REVISIONAL DE CONTRATO BANCÁRIO '
        'em face de {{ reu.razao_social }}, CNPJ {{ reu.cnpj }}, com endereço em '
        '{{ reu.endereco }}, pelos fatos e fundamentos a seguir.'
    )
    par(
        "O endereçamento considera o domicílio do consumidor e a regra do art. 101, I, "
        "do Código de Defesa do Consumidor."
    )
    tag("{%p if autor.estado_civil_base %}")
    par('Estado civil: {{ autor.estado_civil_base | genero(autor.genero) }}.')
    tag("{%p endif %}")
    tag("{%p if autor.profissao_flexionada %}")
    par('Profissão: {{ autor.profissao_flexionada }}.')
    tag("{%p endif %}")

    par("1. Contrato e dados objetivos", "Heading 1")
    par(
        'A CCB nº {{ contrato.numero_contrato_ccb }}{% if contrato.numero_cac %}, '
        'CAC nº {{ contrato.numero_cac }}{% endif %}, foi firmada em '
        '{{ contrato.data_contratacao | data_br }}. O valor total financiado informado é '
        '{{ contrato.valor_total_financiado | moeda }}, em {{ contrato.prazo_meses }} parcelas. '
        'A prestação indicada na CCB é {{ contrato.valor_parcela | moeda }}, com taxa mensal '
        'de {{ contrato.taxa_juros_mensal_pct | percentual }}. '
        '{{ resultado.parcelas_pagas }} parcelas foram consideradas pagas no recálculo.'
    )
    tag("{%p if bem_informado %}")
    par("Dados do bem/operação: {{ descricao_bem }}.")
    tag("{%p endif %}")
    tag("{%p if seguros %}")
    par("Seguros identificados", "Heading 2")
    tabela(
        ["Seguro", "Categoria", "Seguradora", "Prêmio"], "seguros", "seguro",
        [
            "{{ seguro.nome_literal }}", "{{ seguro.categoria }}",
            "{{ seguro.seguradora }}", "{{ seguro.valor_premio | moeda }}",
        ],
    )
    tag("{%p endif %}")
    tag("{%p if tarifas %}")
    par("Tarifas e despesas identificadas", "Heading 2")
    tabela(
        ["Rubrica", "Categoria", "Valor"], "tarifas", "tarifa",
        [
            "{{ tarifa.nome_literal }}", "{{ tarifa.categoria_canonica }}",
            "{{ tarifa.valor | moeda }}",
        ],
    )
    tag("{%p endif %}")

    par("2. Pontos para revisão contratual", "Heading 1")
    tag("{%p if seguro_prestamista %}")
    par(
        "Seguro prestamista ou proteção financeira: a contratação consta da CCB. "
        "Requer-se examinar a informação e a liberdade de escolha da seguradora à luz do "
        "Tema 972 do STJ. {{ '' | genero(autor.genero, 'O Autor', 'A Autora') }} não pode "
        "ser {{ 'obrigad' | genero(autor.genero) }} a contratar seguro com seguradora "
        "indicada pela ré."
    )
    tag("{%p endif %}")
    tag("{%p if seguro_incompativel_profissao %}")
    par(
        "A auditoria sinalizou possível incompatibilidade entre a cobertura do seguro e a "
        "atividade profissional declarada. Requer-se conferência das condições da apólice."
    )
    tag("{%p endif %}")
    tag("{%p if oferta_combo %}")
    par(
        "A documentação contém indício de oferta conjunta da operação e de produtos acessórios. "
        "Pede-se a análise dos registros de contratação e da possibilidade efetiva de recusa."
    )
    tag("{%p endif %}")
    tag("{%p if contradicao_cobranca %}")
    par(
        "Há divergência sinalizada entre a informação contratual e a cobrança observada. "
        "Requer-se cotejo entre a CCB, os comprovantes e o demonstrativo de evolução."
    )
    tag("{%p endif %}")
    tag("{%p if tarifa_cadastro %}")
    par(
        "Tarifa de cadastro: verificar a ocorrência de cobrança no início do relacionamento "
        "e os documentos de suporte, conforme a Súmula 566 do STJ."
    )
    tag("{%p endif %}")
    tag("{%p if tarifa_avaliacao %}")
    par(
        "Tarifa de avaliação: verificar a efetiva prestação do serviço e a adequação do valor "
        "ao caso concreto, nos parâmetros do Tema 958 do STJ."
    )
    tag("{%p endif %}")
    tag("{%p if registro_contrato %}")
    par(
        "Despesa de registro do contrato: verificar o serviço e o respectivo custo comprovado, "
        "nos parâmetros do Tema 958 do STJ."
    )
    tag("{%p endif %}")
    tag("{%p if servicos_terceiros %}")
    par(
        "Serviços de terceiros: requer-se individualização do serviço e prova de sua efetiva "
        "prestação para análise da cobrança, nos parâmetros do Tema 958 do STJ."
    )
    tag("{%p endif %}")
    tag("{%p if juros_acima_bacen %}")
    par(
        "A taxa mensal contratada ({{ contrato.taxa_juros_mensal_pct | percentual }}) "
        "supera o parâmetro de alerta do comparativo com a "
        "{{ rotulo_taxa_referencia }} "
        "({{ resultado.taxa_media_bacen | percentual }}). A revisão exige demonstração concreta "
        "conforme os Temas 24 a 27 do STJ; {{ resultado.ressalva_tema_1378_stj }}"
    )
    tag("{%p endif %}")

    par("3. Memória de cálculo e pedidos", "Heading 1")
    par(
        "A equação da CCB apresenta diferença de {{ resultado.diferenca_equacao | moeda }}. "
        "Os encargos acessórios somam {{ resultado.encargos_acessorios_sem_iof | moeda }} "
        "sem IOF e {{ resultado.encargos_acessorios_com_iof | moeda }} com IOF. "
        "A memória técnica anexa discrimina os cenários de recálculo."
    )
    par(
        "Os prêmios de seguros identificados somam {{ resultado.total_premios_seguro | moeda }} "
        "e as tarifas questionadas identificadas somam {{ resultado.total_tarifas_impugnadas | moeda }}. "
        "O IOF proporcional expurgado foi {{ resultado.iof_proporcional_seguro | moeda }} "
        "no cenário A e {{ resultado.iof_proporcional_seguro_tarifas | moeda }} no cenário B."
    )
    par("Esses valores são encargos de origem, não restituições adicionais à diferença das parcelas.")
    tag("{%p if resultado.dobro_cdc_aplicado %}")
    par("A hipótese de repetição em dobro foi aplicada apenas às diferenças das parcelas pagas e ao seguro pago diretamente.")
    tag("{%p endif %}")
    tag("{%p if resultado.pro_rata is not none %}")
    par("Restituição proporcional estimada do seguro: {{ resultado.pro_rata | moeda }}.")
    tag("{%p endif %}")
    tabela(
        ["Cenário e taxa", "Principal", "Parcela e economia", "Vencidas e vincendas"],
        "cenarios", "cenario",
        [
            "{{ cenario.codigo }} — {{ cenario.descricao }}\nTaxa: {{ cenario.taxa_juros_mensal_pct | percentual }}",
            "{{ cenario.valor_financiado_recalculado | moeda }}",
            "Parcela: {{ cenario.parcela_recalculada | moeda }}\nEconomia/mês: {{ cenario.economia_mensal | moeda }}",
            "Vencidas: {{ cenario.restituicao_vencidas | moeda }}\nVincendas: {{ cenario.economia_vincendas | moeda }}",
        ],
        [5.5, 2.6, 3.9, 4.0],
    )
    par(
        "A parcela incontroversa apurada é {{ resultado.valor_incontroverso | moeda }} "
        "(art. 330, § 2º, CPC). O valor da causa, calculado nos termos do art. 292 do CPC, "
        "é {{ resultado.valor_causa | moeda }}."
    )
    tag("{%p if tutela_busca_apreensao %}")
    par("Tutela de urgência: {{ fundamento_tutela }}")
    tag("{%p endif %}")
    tag("{%p if justica_gratuita %}")
    par("Justiça gratuita: {{ fundamento_gratuidade }}")
    tag("{%p endif %}")
    par(
        "Diante do exposto, requer-se a citação da ré, a apresentação dos documentos "
        "contratuais pertinentes e o exame dos encargos individualizados acima, com os "
        "ajustes e restituições que forem comprovados no processo."
    )
    par("{{ autor.cidade }}/{{ autor.uf }}, {{ data_geracao | data_br }}.")
    par("{{ patrono.nome }} - OAB/{{ patrono.oab_uf }} {{ patrono.oab_numero }}")

    DESTINO.parent.mkdir(parents=True, exist_ok=True)
    documento.save(DESTINO)
    return DESTINO


if __name__ == "__main__":
    print(criar_template())
