"""Laudo técnico de cálculo em PDF com cenários Price/SAC (Issue #16)."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

import reportlab
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from adv_tech.calculo.amortizacao import gerar_tabela_price, gerar_tabela_sac
from adv_tech.calculo.bacen import TaxaBacen
from adv_tech.calculo.motor import (
    CenarioCalculo,
    ResultadoCalculo,
    validar_taxa_bacen,
    validar_vinculo_calculo,
)
from adv_tech.extrator_ccb.schemas import ContratoExtraido
from adv_tech.gerador.formatacao import data_br, moeda, percentual


def _fontes() -> None:
    pasta = Path(reportlab.__file__).parent / "fonts"
    if "AdvVera" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("AdvVera", str(pasta / "Vera.ttf")))
        pdfmetrics.registerFont(TTFont("AdvVeraBold", str(pasta / "VeraBd.ttf")))
        pdfmetrics.registerFontFamily("AdvVera", normal="AdvVera", bold="AdvVeraBold")


def _estilos() -> dict[str, ParagraphStyle]:
    azul = colors.HexColor("#183153")
    cinza = colors.HexColor("#404850")
    return {
        "titulo": ParagraphStyle(
            "TituloLaudo", fontName="AdvVeraBold", fontSize=15, leading=20, textColor=azul,
            spaceAfter=7 * mm,
        ),
        "subtitulo": ParagraphStyle(
            "SubtituloLaudo", fontName="AdvVera", fontSize=8.5, leading=12,
            textColor=cinza, spaceAfter=5 * mm,
        ),
        "secao": ParagraphStyle(
            "SecaoLaudo", fontName="AdvVeraBold", fontSize=10.5, leading=14,
            textColor=azul, spaceBefore=5 * mm, spaceAfter=2.5 * mm,
            keepWithNext=True,
        ),
        "corpo": ParagraphStyle(
            "CorpoLaudo", fontName="AdvVera", fontSize=8.4, leading=12,
            textColor=cinza, spaceAfter=2.5 * mm,
        ),
        "tabela": ParagraphStyle(
            "TabelaLaudo", fontName="AdvVera", fontSize=7.5, leading=10,
            textColor=cinza,
        ),
        "cabecalho": ParagraphStyle(
            "CabecalhoLaudo", fontName="AdvVeraBold", fontSize=7.5, leading=10,
            textColor=colors.white,
        ),
        "numero": ParagraphStyle(
            "NumeroLaudo", fontName="AdvVera", fontSize=7.5, leading=10,
            alignment=TA_RIGHT, textColor=cinza,
        ),
        "centro": ParagraphStyle(
            "CentroLaudo", fontName="AdvVera", fontSize=7.5, leading=10,
            alignment=TA_CENTER, textColor=cinza,
        ),
    }


def _par(texto: object, estilo: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(str(texto)), estilo)


def _tabela(
    linhas: list[list[object]],
    larguras: list[float],
    estilos: dict[str, ParagraphStyle],
    *,
    numericas: set[int] | None = None,
) -> Table:
    numericas = numericas or set()
    formatadas: list[list[Paragraph]] = []
    for indice, linha in enumerate(linhas):
        formatadas.append(
            [
                _par(
                    valor,
                    estilos["cabecalho"] if indice == 0 else estilos["numero" if col in numericas else "tabela"],
                )
                for col, valor in enumerate(linha)
            ]
        )
    tabela = Table(formatadas, colWidths=larguras, repeatRows=1, hAlign="LEFT")
    tabela.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#183153")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.HexColor("#183153")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F5F8")]),
                ("LINEBELOW", (0, 1), (-1, -1), 0.2, colors.HexColor("#D5DDE5")),
            ]
        )
    )
    return tabela


def _parcelas(
    contrato: ContratoExtraido, resultado: ResultadoCalculo
) -> tuple[list[float], dict[str, list[float]]]:
    if contrato.prazo_meses <= 0 or contrato.valor_total_financiado <= 0:
        raise ValueError("Prazo e valor total financiado devem ser positivos para o laudo")
    gerar = gerar_tabela_sac if contrato.sistema_amortizacao == "sac" else gerar_tabela_price
    originais = gerar(
        contrato.valor_total_financiado, contrato.taxa_juros_mensal_pct, contrato.prazo_meses
    )
    cenarios: dict[str, list[float]] = {}
    for cenario in resultado.cenarios:
        taxa = cenario.taxa_juros_mensal_pct
        if taxa is None:
            taxa = (
                resultado.taxa_media_bacen
                if cenario.codigo == "C"
                else contrato.taxa_juros_mensal_pct
            )
        if taxa is None:
            raise ValueError(f"Taxa mensal ausente no cenário {cenario.codigo}")
        cenarios[cenario.codigo] = [
            item.parcela
            for item in gerar(
                cenario.valor_financiado_recalculado, taxa, contrato.prazo_meses
            )
        ]
    return [item.parcela for item in originais], cenarios


def _rodape(canvas, doc) -> None:
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#CBD4DD"))
    canvas.line(18 * mm, 17 * mm, 192 * mm, 17 * mm)
    canvas.setFont("AdvVera", 7)
    canvas.setFillColor(colors.HexColor("#596572"))
    canvas.drawString(18 * mm, 12 * mm, "ADV_TECH | Memória técnica de cálculo")
    canvas.drawRightString(192 * mm, 12 * mm, f"Página {doc.page}")
    canvas.restoreState()


def _cenario_base(resultado: ResultadoCalculo) -> CenarioCalculo:
    cenario = next(
        (c for c in resultado.cenarios if c.codigo == resultado.cenario_base_valor_causa),
        None,
    )
    if cenario is None:
        raise ValueError("Cenário base do valor da causa não consta no resultado")
    return cenario


def gerar_laudo_pdf(
    contrato: ContratoExtraido,
    resultado: ResultadoCalculo,
    saida: str | Path,
    *,
    taxa_bacen: TaxaBacen | None = None,
    data_emissao: date | None = None,
) -> Path:
    """Gera laudo PDF rastreável, sem presumir série BACEN nem conclusão jurídica."""
    if not resultado.cenarios:
        raise ValueError("ResultadoCalculo deve conter ao menos um cenário")
    validar_vinculo_calculo(contrato, resultado)
    base = _cenario_base(resultado)
    fator = 2 if resultado.dobro_cdc_aplicado else 1
    vencidas = round(base.restituicao_vencidas * fator, 2)
    vincendas = resultado.economia_vincendas_valor_causa
    if abs(base.parcela_recalculada - resultado.valor_incontroverso) > 0.05:
        raise ValueError("Valor incontroverso diverge do cenário base")
    if abs(round(vencidas + vincendas + resultado.restituicao_direta_seguro, 2) - resultado.valor_causa) > 0.05:
        raise ValueError("Memória do valor da causa não reconcilia com o resultado")
    tarifas_fin_laudo = sum(t.valor for t in contrato.tarifas_acessorias if t.financiado_junto)
    seguros_fin_laudo = sum(s.valor_premio for s in contrato.seguros if s.financiado_junto)
    liquido_laudo = contrato.valor_liquido_liberado
    if liquido_laudo <= 0 and contrato.valor_total_financiado > 0:
        liquido_laudo = round(
            contrato.valor_total_financiado - tarifas_fin_laudo - seguros_fin_laudo - contrato.iof_total,
            2,
        )
        liquido_laudo = max(0.0, liquido_laudo)
    soma_equacao = liquido_laudo + tarifas_fin_laudo + seguros_fin_laudo + contrato.iof_total
    if abs(round(contrato.valor_total_financiado - soma_equacao, 2) - resultado.diferenca_equacao) > 0.05:
        raise ValueError("Equação da CCB diverge do resultado informado")
    taxa_bacen = taxa_bacen or resultado.taxa_bacen_detalhada
    if taxa_bacen:
        validar_taxa_bacen(contrato, taxa_bacen)
    if (
        taxa_bacen and resultado.taxa_bacen_detalhada
        and taxa_bacen != resultado.taxa_bacen_detalhada
    ):
        raise ValueError("TaxaBacen detalhada diverge da fonte usada no cálculo")
    if taxa_bacen and (
        resultado.taxa_media_bacen is None
        or abs(taxa_bacen.taxa_mensal_pct - resultado.taxa_media_bacen) > 0.0001
    ):
        raise ValueError("TaxaBacen detalhada diverge do ResultadoCalculo")
    originais, parcelas_cenarios = _parcelas(contrato, resultado)
    _fontes()
    estilos = _estilos()
    destino = Path(saida)
    destino.parent.mkdir(parents=True, exist_ok=True)
    documento = SimpleDocTemplate(
        str(destino), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=18 * mm, bottomMargin=23 * mm,
        title="Laudo Técnico de Cálculo", author="ADV_TECH",
    )
    largura = A4[0] - 36 * mm
    elementos: list = []
    adicionar = elementos.append

    adicionar(_par("LAUDO TÉCNICO DE CÁLCULO", estilos["titulo"]))
    adicionar(_par(
        "Memória automatizada da CCB, cenários de recálculo e bases numéricas da peça. "
        "Os achados dependem da conferência dos dados extraídos e dos documentos contratuais.",
        estilos["subtitulo"],
    ))
    adicionar(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#CBD4DD")))

    adicionar(_par("1. Identificação e resumo executivo", estilos["secao"]))
    instituicao = contrato.instituicao_financeira
    dados = [
        ["Campo", "Valor"],
        ["Instituição", instituicao.razao_social or instituicao.nome_curto or "Não informada"],
        ["CCB / CAC", f"{contrato.numero_contrato_ccb or 'Não informado'} / {contrato.numero_cac or 'Não informado'}"],
        ["Contratação", data_br(contrato.data_contratacao)],
        ["Modalidade / amortização", f"{contrato.modalidade} / {contrato.sistema_amortizacao.upper()}"],
        ["Prazo", f"{contrato.prazo_meses} meses"],
        ["Valor financiado", moeda(contrato.valor_total_financiado)],
        ["Parcela informada na CCB", moeda(contrato.valor_parcela) if contrato.valor_parcela else "Não informada"],
        ["Valor incontroverso", moeda(resultado.valor_incontroverso)],
        ["Valor da causa", moeda(resultado.valor_causa)],
    ]
    adicionar(_tabela(dados, [47 * mm, largura - 47 * mm], estilos))
    if contrato.sistema_amortizacao == "nao_informado":
        adicionar(_par(
            "Sistema de amortização não informado na CCB. As tabelas deste laudo adotam "
            "Price como hipótese de simulação, sujeita à confirmação documental.",
            estilos["corpo"],
        ))

    adicionar(_par("2. Equação de fechamento da CCB", estilos["secao"]))
    tarifas_fin = sum(t.valor for t in contrato.tarifas_acessorias if t.financiado_junto)
    seguros_fin = sum(s.valor_premio for s in contrato.seguros if s.financiado_junto)
    liquido_eq = contrato.valor_liquido_liberado
    if liquido_eq <= 0 and contrato.valor_total_financiado > 0:
        liquido_eq = round(max(0.0, contrato.valor_total_financiado - tarifas_fin - seguros_fin - contrato.iof_total), 2)
    soma = liquido_eq + tarifas_fin + seguros_fin + contrato.iof_total
    rotulo_liquido = "Líquido liberado"
    if contrato.valor_liquido_liberado <= 0:
        rotulo_liquido = "Líquido liberado (deduzido)"
    equacao = [
        ["Componente", "Valor"],
        [rotulo_liquido, moeda(liquido_eq)],
        ["Tarifas financiadas", moeda(tarifas_fin)],
        ["Seguros financiados", moeda(seguros_fin)],
        ["IOF", moeda(contrato.iof_total)],
        ["Soma apurada", moeda(soma)],
        ["Total financiado na CCB", moeda(contrato.valor_total_financiado)],
        ["Diferença (total - soma)", moeda(resultado.diferenca_equacao)],
    ]
    adicionar(_tabela(equacao, [largura * 0.72, largura * 0.28], estilos, numericas={1}))
    adicionar(_par(
        "Equação " + ("consistente" if resultado.equacao_valida else "divergente")
        + " segundo a tolerância aplicada pelo motor de cálculo.", estilos["corpo"],
    ))

    titulo_taxa = (
        "3. Encargos e comparação BACEN"
        if taxa_bacen else "3. Encargos e taxa de referência"
    )
    adicionar(_par(titulo_taxa, estilos["secao"]))
    adicionar(_par(
        f"Encargos acessórios sem IOF: {moeda(resultado.encargos_acessorios_sem_iof)}. "
        f"Com IOF: {moeda(resultado.encargos_acessorios_com_iof)}. "
        f"IOF proporcional expurgado: cenário A {moeda(resultado.iof_proporcional_seguro)}; "
        f"cenário B {moeda(resultado.iof_proporcional_seguro_tarifas)}.", estilos["corpo"],
    ))
    adicionar(_par(
        f"Prêmios de seguros identificados: {moeda(resultado.total_premios_seguro)}. "
        f"Tarifas questionadas identificadas: {moeda(resultado.total_tarifas_impugnadas)}. "
        "Esses totais podem considerar repetição em dobro, conforme os parâmetros do cálculo.",
        estilos["corpo"],
    ))
    if resultado.taxa_media_bacen is not None:
        comparativo = [
            ["Indicador", "Valor"],
            ["Taxa contratada mensal", percentual(contrato.taxa_juros_mensal_pct)],
            ["Média BACEN mensal" if taxa_bacen else "Taxa informada mensal", percentual(resultado.taxa_media_bacen)],
            ["Razão contratada / BACEN", f"{resultado.razao_juros:.4f}" if resultado.razao_juros is not None else "Não calculada"],
            ["Série SGS", str(taxa_bacen.serie_mensal) if taxa_bacen else "Não informada"],
            ["Competência", taxa_bacen.competencia if taxa_bacen else "Não informada"],
        ]
        adicionar(_tabela(comparativo, [largura * 0.68, largura * 0.32], estilos))
        if taxa_bacen:
            adicionar(_par(f"Fonte BACEN SGS: {taxa_bacen.fonte_url}", estilos["corpo"]))
        else:
            adicionar(_par(
                "Taxa de referência fornecida manualmente, sem série SGS comprovada. "
                "Confirmar sua origem antes de usar o comparativo em peça processual.",
                estilos["corpo"],
            ))
        if resultado.ressalva_tema_1378_stj:
            adicionar(_par(resultado.ressalva_tema_1378_stj, estilos["corpo"]))
    else:
        adicionar(_par("Taxa média BACEN não fornecida ao cálculo; não há comparação SGS.", estilos["corpo"]))

    adicionar(_par("4. Cenários de recálculo", estilos["secao"]))
    resumo = [["Cenário", "Principal", "Parcela inicial", "Economia mensal", "Vencidas", "Vincendas"]]
    for cenario in resultado.cenarios:
        resumo.append([
            f"{cenario.codigo} - {cenario.descricao}",
            moeda(cenario.valor_financiado_recalculado),
            moeda(cenario.parcela_recalculada),
            moeda(cenario.economia_mensal),
            moeda(cenario.restituicao_vencidas),
            moeda(cenario.economia_vincendas),
        ])
    adicionar(_tabela(
        resumo,
        [largura * x for x in (0.28, 0.15, 0.15, 0.14, 0.14, 0.14)],
        estilos, numericas={1, 2, 3, 4, 5},
    ))

    adicionar(_par("5. Memória do valor incontroverso e da causa", estilos["secao"]))
    memoria = [
        ["Parcela do cálculo", "Valor"],
        [f"Incontroverso - primeira parcela do cenário {base.codigo} (art. 330, § 2º, CPC)", moeda(resultado.valor_incontroverso)],
        [f"Diferença das {resultado.parcelas_pagas} vencidas - cenário {base.codigo}" + (" em dobro" if fator == 2 else ""), moeda(vencidas)],
        [f"Economia de {resultado.meses_vincendas_valor_causa} vincendas (limite de 12)", moeda(vincendas)],
        ["Restituição direta de seguro não financiado", moeda(resultado.restituicao_direta_seguro)],
        ["Valor da causa (art. 292, §§ 1º e 2º, CPC)", moeda(resultado.valor_causa)],
    ]
    adicionar(_tabela(memoria, [largura * 0.75, largura * 0.25], estilos, numericas={1}))
    if resultado.pro_rata is not None:
        adicionar(_par(f"Restituição proporcional estimada do seguro: {moeda(resultado.pro_rata)}.", estilos["corpo"]))

    adicionar(_par("6. Evolução parcela a parcela", estilos["secao"]))
    origem_sistema = (
        "sistema de amortização informado"
        if contrato.sistema_amortizacao != "nao_informado"
        else "sistema Price adotado como hipótese"
    )
    adicionar(_par(
        f"Parcelas reconstruídas pelo {origem_sistema}, com o principal e a taxa mensal "
        "de cada cenário. A última parcela pode variar por ajuste de arredondamento. "
        "A coluna contratada é uma simulação matemática e pode diferir da prestação declarada "
        "na CCB. A economia mensal Price usa a prestação declarada quando disponível; "
        "a economia mensal SAC compara as primeiras parcelas simuladas. No SAC, as vincendas "
        "do valor da causa somam as diferenças das parcelas efetivas. Conferir o cronograma da CCB.",
        estilos["corpo"],
    ))
    codigos = [cenario.codigo for cenario in resultado.cenarios]
    evolucao = [["Nº", "Contratado", *[f"Cenário {codigo}" for codigo in codigos]]]
    for indice, original in enumerate(originais):
        evolucao.append([
            str(indice + 1), moeda(original),
            *[moeda(parcelas_cenarios[codigo][indice]) for codigo in codigos],
        ])
    colunas = len(evolucao[0])
    largura_numero = 18 * mm
    adicionar(_tabela(
        evolucao,
        [largura_numero] + [(largura - largura_numero) / (colunas - 1)] * (colunas - 1),
        estilos, numericas=set(range(1, colunas)),
    ))
    adicionar(Spacer(1, 4 * mm))
    adicionar(KeepTogether([
        _par(
            "Emissão: " + data_br(data_emissao or date.today()) + ". "
            "Documento de apoio técnico sujeito à conferência profissional.",
            estilos["corpo"],
        )
    ]))
    documento.build(elementos, onFirstPage=_rodape, onLaterPages=_rodape)
    return destino
