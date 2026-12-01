"""Geração de Contrato de Prestação de Serviços e Procuração Particular."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt

from adv_tech.extrator_ccb.schemas import ContratoExtraido
from adv_tech.gerador.gerador import DadosAutor, DadosPatrono


def _add_paragraph(doc: Document, text: str, bold: bool = False, align=None) -> None:
    p = doc.add_paragraph()
    if align:
        p.alignment = align
    run = p.add_run(text)
    run.bold = bold
    run.font.size = Pt(11)
    run.font.name = "Arial"


def _add_mixed(doc: Document, parts: list[tuple[str, bool]], align=None) -> None:
    p = doc.add_paragraph()
    if align:
        p.alignment = align
    for text, bold in parts:
        run = p.add_run(text)
        run.bold = bold
        run.font.size = Pt(11)
        run.font.name = "Arial"


def _genero(autor: DadosAutor) -> dict[str, str]:
    if autor.genero == "F":
        return {
            "o_a": "a", "do_da": "da", "inscrito_a": "inscrita",
            "portador_a": "portadora", "residente": "residente",
            "domiciliado_a": "domiciliada", "outorgante": "OUTORGANTE",
            "contratante": "CONTRATANTE", "proprio_a": "própria",
        }
    return {
        "o_a": "o", "do_da": "do", "inscrito_a": "inscrito",
        "portador_a": "portador", "residente": "residente",
        "domiciliado_a": "domiciliado", "outorgante": "OUTORGANTE",
        "contratante": "CONTRATANTE", "proprio_a": "próprio",
    }


def _data_extenso(dt: date | None = None) -> str:
    dt = dt or date.today()
    meses = [
        "", "janeiro", "fevereiro", "março", "abril", "maio", "junho",
        "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
    ]
    return f"{dt.day} de {meses[dt.month]} de {dt.year}"


def gerar_contrato_prestacao(
    autor: DadosAutor,
    patrono: DadosPatrono,
    contrato: ContratoExtraido,
    saida: str | Path,
    *,
    chave_pix: str = "",
    data_geracao: date | None = None,
) -> Path:
    """Gera o Contrato de Prestação de Serviços de Assessoria Administrativa."""
    destino = Path(saida)
    destino.parent.mkdir(parents=True, exist_ok=True)
    g = _genero(autor)
    dt = data_geracao or date.today()

    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Arial"
    style.font.size = Pt(11)

    _add_paragraph(
        doc,
        "CONTRATO DE PRESTAÇÃO DE SERVIÇOS DE ASSESSORIA ADMINISTRATIVA",
        bold=True,
        align=WD_ALIGN_PARAGRAPH.CENTER,
    )

    doc.add_paragraph()

    banco = contrato.instituicao_financeira.nome_curto or contrato.instituicao_financeira.razao_social
    seguradora = ""
    if contrato.seguros:
        seguradora = contrato.seguros[0].seguradora or ""

    _add_mixed(doc, [
        ("CONTRATANTE: ", True),
        ((f"{autor.nome_completo}, brasileir{g['o_a']}, "
         f"{g['inscrito_a']} no CPF sob o nº {autor.cpf}, "
         f"{g['residente']} e {g['domiciliado_a']} "
         f"na {autor.endereco}, CEP {autor.cep}, {autor.cidade}/{autor.uf}."), False),
    ])

    _add_mixed(doc, [
        ("CONTRATADO(A): ", True),
        (f"{patrono.nome}, inscrit{g['o_a']} na OAB/{patrono.oab_uf} sob o nº {patrono.oab_numero}.", False),
    ])

    _add_paragraph(
        doc,
        "As partes acima identificadas têm, entre si, justo e acertado o presente "
        "Contrato de Prestação de Serviços, que se regerá pelas cláusulas seguintes:",
    )

    _add_mixed(doc, [
        ("CLÁUSULA 1ª – DO OBJETO ", True),
        ("O presente contrato tem por objeto a prestação de serviços de assessoria "
         "e intermediação administrativa/extrajudicial pel{g} CONTRATADO(A) em favor "
         f"d{g['o_a']} CONTRATANTE, visando o requerimento de cancelamento do "
         .format(g="o(a)"), False),
        ("Seguro Prestamista ", True),
        ("vinculado ao contrato de financiamento nº ", False),
        (f"{contrato.numero_contrato_ccb}", True),
        (", firmado junto à instituição financeira ", False),
        (f"{banco}", True),
        ((f"{' e seguradora ' + seguradora if seguradora else ''}"
         ", bem como o pedido de restituição/estorno dos valores pagos "
         "indevidamente ou proporcionais ao período não utilizado."), False),
    ])

    _add_mixed(doc, [
        ("CLÁUSULA 2ª – DAS OBRIGAÇÕES DAS PARTES", True),
    ])
    _add_paragraph(
        doc,
        "2.1. O(A) CONTRATADO(A) compromete-se a elaborar, protocolar e acompanhar "
        "os requerimentos administrativos junto à instituição financeira, seguradora, "
        "SAC, Ouvidoria, Banco Central (BACEN), Procon ou plataforma Consumidor.gov.br "
        "até a efetiva conclusão do pedido.",
    )
    _add_paragraph(
        doc,
        "2.2. O(A) CONTRATANTE compromete-se a fornecer todos os documentos "
        "solicitados (cópia do contrato, documento de identificação, comprovante "
        "de residência e dados bancários) e a assinar a procuração específica anexa "
        "antes do início das tratativas, abstendo-se de negociar diretamente com o "
        "banco sem comunicar o(a) CONTRATADO(A).",
    )

    _add_mixed(doc, [
        ("CLÁUSULA 3ª – DOS HONORÁRIOS E FORMA DE PAGAMENTO (ÊXITO)", True),
    ])
    _add_paragraph(
        doc,
        "3.1. Pelos serviços prestados, o(a) CONTRATANTE pagará ao(à) CONTRATADO(A), "
        "a título de remuneração pelo êxito (ad exitum), o percentual de 30% (trinta "
        "por cento) sobre o benefício econômico total obtido.",
    )
    _add_paragraph(doc, "3.2. Considera-se benefício econômico total:")
    _add_paragraph(
        doc,
        "a) Restituição em dinheiro: O valor bruto depositado ou estornado pela "
        "instituição financeira/seguradora na conta bancária d{o_a} CONTRATANTE; ou"
        .format(o_a=g["o_a"]),
    )
    _add_paragraph(
        doc,
        "b) Abatimento no saldo devedor: O valor descontado ou amortizado "
        "diretamente nas parcelas ou no saldo devedor do contrato de financiamento.",
    )

    pix_texto = f" via PIX para a chave {chave_pix}" if chave_pix else ""
    _add_paragraph(
        doc,
        f"3.3. O pagamento dos 30% deverá ser realizado pelo(a) CONTRATANTE em até "
        f"2 (dois) dias úteis após a confirmação do crédito em sua conta ou da "
        f"emissão do boleto/extrato comprovando o abatimento no financiamento, "
        f"mediante transferência{pix_texto} em nome de {patrono.nome}.",
    )

    _add_mixed(doc, [
        ("CLÁUSULA 4ª – DA PROTEÇÃO AO RECEBIMENTO E INADIMPLÊNCIA", True),
    ])
    _add_paragraph(
        doc,
        "4.1. Caso o(a) CONTRATANTE revogue a procuração, desista do pedido após o "
        "protocolo realizado pelo(a) CONTRATADO(A), ou realize acordo direto com a "
        "instituição financeira aproveitando-se do trabalho já iniciado, permanecerá "
        "integralmente devido o percentual de 30% sobre o valor obtido.",
    )
    _add_paragraph(
        doc,
        "4.2. O atraso no pagamento dos honorários após o prazo estipulado na "
        "Cláusula 3.3 sujeitará o(a) CONTRATANTE ao pagamento de multa moratória "
        "de 10% (dez por cento) sobre o valor devido, acrescida de juros de mora "
        "de 1% (um por cento) ao mês e correção monetária pelo IPCA, além de "
        "honorários de cobrança e custas em caso de execução judicial, valendo o "
        "presente instrumento como Título Executivo Extrajudicial nos termos do "
        "art. 784, inciso III, do Código de Processo Civil.",
    )

    _add_mixed(doc, [
        ("CLÁUSULA 5ª – DO PRAZO E RESCISÃO ", True),
        (("O presente contrato vigorará até a conclusão do pedido administrativo "
         "e a consequente quitação dos honorários previstos na Cláusula 3ª. Não "
         "havendo êxito no cancelamento ou na restituição de valores, nenhum valor "
         "será devido pelo(a) CONTRATANTE ao(à) CONTRATADO(A)."), False),
    ])

    _add_mixed(doc, [
        ("CLÁUSULA 6ª – DO FORO ", True),
        ((f"Para dirimir quaisquer controvérsias oriundas deste contrato, as partes "
         f"elegem o foro da Comarca de {autor.cidade}/{autor.uf}, renunciando a "
         "qualquer outro, por mais privilegiado que seja."), False),
    ])

    doc.add_paragraph()
    _add_paragraph(
        doc,
        "E, por estarem assim justos e contratados, assinam o presente instrumento "
        "em 2 (duas) vias de igual teor.",
    )

    doc.add_paragraph()
    _add_paragraph(
        doc,
        f"{autor.cidade}/{autor.uf}, {_data_extenso(dt)}.",
        align=WD_ALIGN_PARAGRAPH.CENTER,
    )

    doc.add_paragraph()
    doc.add_paragraph()

    _add_paragraph(doc, "_______________________________________________", align=WD_ALIGN_PARAGRAPH.CENTER)
    _add_paragraph(
        doc,
        f"CONTRATANTE: {autor.nome_completo}\nCPF: {autor.cpf}",
        align=WD_ALIGN_PARAGRAPH.CENTER,
    )

    doc.add_paragraph()

    _add_paragraph(doc, "_______________________________________________", align=WD_ALIGN_PARAGRAPH.CENTER)
    _add_paragraph(
        doc,
        f"CONTRATADO(A): {patrono.nome}\nOAB/{patrono.oab_uf} nº {patrono.oab_numero}",
        align=WD_ALIGN_PARAGRAPH.CENTER,
    )

    doc.add_paragraph()
    _add_paragraph(doc, "Testemunhas:", bold=True)
    _add_paragraph(doc, "1. Nome: ___________________________ CPF: ___________________")
    _add_paragraph(doc, "2. Nome: ___________________________ CPF: ___________________")

    doc.save(destino)
    return destino


def gerar_procuracao(
    autor: DadosAutor,
    patrono: DadosPatrono,
    contrato: ContratoExtraido,
    saida: str | Path,
    *,
    banco_autor: str = "",
    agencia_autor: str = "",
    conta_autor: str = "",
    data_geracao: date | None = None,
) -> Path:
    """Gera a Procuração Particular para cancelamento de seguro prestamista."""
    destino = Path(saida)
    destino.parent.mkdir(parents=True, exist_ok=True)
    g = _genero(autor)
    dt = data_geracao or date.today()

    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Arial"
    style.font.size = Pt(11)

    _add_paragraph(
        doc,
        "PROCURAÇÃO PARTICULAR",
        bold=True,
        align=WD_ALIGN_PARAGRAPH.CENTER,
    )

    doc.add_paragraph()

    banco = contrato.instituicao_financeira.nome_curto or contrato.instituicao_financeira.razao_social
    seguradora = ""
    if contrato.seguros:
        seguradora = contrato.seguros[0].seguradora or ""

    _add_mixed(doc, [
        ("OUTORGANTE: ", True),
        ((f"{autor.nome_completo}, brasileir{g['o_a']}, "
         f"{g['inscrito_a']} no CPF sob o nº {autor.cpf}, "
         f"{g['residente']} e {g['domiciliado_a']} "
         f"na {autor.endereco}, CEP {autor.cep}, {autor.cidade}/{autor.uf}."), False),
    ])

    _add_mixed(doc, [
        ("OUTORGADO(A): ", True),
        ((f"{patrono.nome}, inscrit{g['o_a']} na OAB/{patrono.oab_uf} "
         f"sob o nº {patrono.oab_numero}."), False),
    ])

    _add_mixed(doc, [
        ("PODERES: ", True),
        (("Pelo presente instrumento particular de procuração, o(a) OUTORGANTE "
         "nomeia e constitui seu(sua) bastante procurador(a) o(a) OUTORGADO(A) "
         "acima qualificado(a), conferindo-lhe poderes específicos e especiais "
         "para representá-lo(a) perante o(a) "), False),
        (f"{banco}", True),
        ((f"{', a ' + seguradora if seguradora else ''}"
         ", bem como perante órgãos de defesa do consumidor e fiscalização "
         "(Procon, Banco Central do Brasil, SUSEP e plataforma Consumidor.gov.br), "
         "com a finalidade exclusiva de:"), False),
    ])

    _add_paragraph(
        doc,
        f"1. Requerer cópia integral do contrato de financiamento nº "
        f"{contrato.numero_contrato_ccb}, apólice/certificado do Seguro "
        "Prestamista, demonstrativo de evolução de dívida e boletos;",
    )
    _add_mixed(doc, [
        ("2. Solicitar o ", False),
        ("cancelamento imediato do Seguro Prestamista ", True),
        ("vinculado ao referido contrato;", False),
    ])
    _add_paragraph(
        doc,
        "3. Requerer a restituição, devolução ou estorno proporcional/integral dos "
        "valores cobrados a título de seguro prestamista, podendo acompanhar "
        "protocolos, apresentar manifestações, firmar termos de cancelamento e dar "
        "quitação administrativa exclusivamente quanto ao cancelamento do seguro;",
    )

    dados_bancarios = ""
    if banco_autor and agencia_autor and conta_autor:
        dados_bancarios = f" (Banco {banco_autor}, Agência {agencia_autor}, Conta {conta_autor})"

    _add_mixed(doc, [
        (("4. Indicar que eventuais valores a serem restituídos em espécie deverão "
         "ser creditados "), False),
        ((f"exclusivamente em conta bancária de titularidade d{g['o_a']} "
         f"{g['proprio_a']} OUTORGANTE"), True),
        (f"{dados_bancarios}, vedado o recebimento em conta de terceiros.", False),
    ])

    doc.add_paragraph()
    _add_paragraph(
        doc,
        "Os presentes poderes são estritamente administrativos e extrajudiciais, "
        "vedado o substabelecimento sem prévia autorização d{o_a} OUTORGANTE."
        .format(o_a=g["o_a"]),
    )

    doc.add_paragraph()
    _add_paragraph(
        doc,
        f"{autor.cidade}/{autor.uf}, {_data_extenso(dt)}.",
        align=WD_ALIGN_PARAGRAPH.CENTER,
    )

    doc.add_paragraph()
    doc.add_paragraph()

    _add_paragraph(doc, "_______________________________________________", align=WD_ALIGN_PARAGRAPH.CENTER)
    _add_paragraph(
        doc,
        f"OUTORGANTE: {autor.nome_completo}\nCPF: {autor.cpf}",
        align=WD_ALIGN_PARAGRAPH.CENTER,
    )

    doc.save(destino)
    return destino
