"""Motor PDF híbrido sem MuPDF: leitura, tabelas, rasterização e foto->PDF (Issue #13)."""

from __future__ import annotations

import re
import tempfile
import uuid
from pathlib import Path
from typing import Literal

import pdfplumber
import pypdf
import pypdfium2 as pdfium
from pydantic import BaseModel, Field

from adv_tech.config import Settings
from adv_tech.motor_pdf.escritor import A4_ALTURA_PT, A4_LARGURA_PT, PdfName, PdfWriter

MIN_CHARS_PAGINA_DIGITAL = 50


class ResultadoPagina(BaseModel):
    """Representação extraída de uma página de PDF."""

    numero: int
    texto: str
    tabelas: list[list[list[str | None]]] = Field(default_factory=list)
    tem_texto: bool
    imagem_path: str | None = None


class ResultadoPDF(BaseModel):
    """Resultado consolidado da leitura de um PDF."""

    total_paginas: int
    tamanho_bytes: int = 0
    tipo: Literal["digital", "escaneado", "misto"]
    criptografado: bool = False
    paginas: list[ResultadoPagina] = Field(default_factory=list)


def _preparar_pdf_legivel(caminho: Path, senha: str | None) -> tuple[Path, bool, Path | None]:
    """Verifica criptografia via pypdf e retorna caminho legível (ou temporário descriptografado)."""
    reader = pypdf.PdfReader(str(caminho))
    if not reader.is_encrypted:
        return caminho, False, None

    candidatos = [senha] if senha is not None else ["", ]
    if senha is not None and senha != "":
        candidatos.append("")

    descriptografado = False
    for tentativa in candidatos:
        if reader.decrypt(tentativa) != 0:
            descriptografado = True
            break
    if not descriptografado:
        raise PermissionError("PDF protegido por senha; senha válida não fornecida.")

    writer = pypdf.PdfWriter()
    for page in reader.pages:
        writer.add_page(page)

    temp_dir = Path(Settings().adv_tech_temp_dir)
    temp_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        prefix="dec_",
        suffix=".pdf",
        dir=temp_dir,
        delete=False,
    ) as tmp:
        tmp_path = Path(tmp.name)
        writer.write(tmp)
    return tmp_path, True, tmp_path


def _rasterizar_pagina(
    pdf_doc: pdfium.PdfDocument,
    indice_zero: int,
    dpi: int,
    pasta_saida: Path,
) -> str:
    """Renderiza uma página escaneada com pypdfium2 (zero MuPDF e zero Poppler)."""
    pasta_saida.mkdir(parents=True, exist_ok=True)
    page = pdf_doc[indice_zero]
    try:
        bitmap = page.render(scale=dpi / 72.0)
        try:
            pil_img = bitmap.to_pil()
            destino = pasta_saida / f"pagina_{indice_zero + 1:03d}.png"
            pil_img.save(destino, format="PNG")
            return str(destino)
        finally:
            bitmap.close()
    finally:
        page.close()


def ler_pdf(
    caminho: str | Path,
    senha: str | None = None,
    dpi: int = 200,
    output_dir: str | Path | None = None,
) -> ResultadoPDF:
    """Lê texto/tabelas nativos e rasteriza páginas escaneadas para OCR/Vision."""
    src_path = Path(caminho)
    if not src_path.exists():
        raise FileNotFoundError(f"Arquivo PDF não encontrado: {src_path}")

    tamanho_bytes = src_path.stat().st_size
    pdf_legivel, criptografado, tmp_dec = _preparar_pdf_legivel(src_path, senha)

    pasta_ocr = (
        Path(output_dir)
        if output_dir is not None
        else Path(Settings().adv_tech_temp_dir) / f"ocr_{uuid.uuid4().hex[:12]}"
    )

    paginas: list[ResultadoPagina] = []
    pdf_doc: pdfium.PdfDocument | None = None

    try:
        with pdfplumber.open(str(pdf_legivel)) as plumber_doc:
            total_paginas = len(plumber_doc.pages)
            for idx, page in enumerate(plumber_doc.pages):
                texto = page.extract_text() or ""
                tabelas = page.extract_tables() or []
                texto_util = re.sub(r"\s+", "", texto)
                tem_texto = len(texto_util) >= MIN_CHARS_PAGINA_DIGITAL

                imagem_path: str | None = None
                if not tem_texto:
                    if pdf_doc is None:
                        pdf_doc = pdfium.PdfDocument(str(pdf_legivel))
                    imagem_path = _rasterizar_pagina(pdf_doc, idx, dpi, pasta_ocr)

                paginas.append(
                    ResultadoPagina(
                        numero=idx + 1,
                        texto=texto,
                        tabelas=tabelas,
                        tem_texto=tem_texto,
                        imagem_path=imagem_path,
                    )
                )
    finally:
        if pdf_doc is not None:
            pdf_doc.close()
        if tmp_dec is not None and tmp_dec.exists():
            tmp_dec.unlink(missing_ok=True)

    qtd_digitais = sum(1 for p in paginas if p.tem_texto)
    if total_paginas == 0 or qtd_digitais == total_paginas:
        tipo: Literal["digital", "escaneado", "misto"] = "digital"
    elif qtd_digitais == 0:
        tipo = "escaneado"
    else:
        tipo = "misto"

    return ResultadoPDF(
        total_paginas=total_paginas,
        tamanho_bytes=tamanho_bytes,
        tipo=tipo,
        criptografado=criptografado,
        paginas=paginas,
    )


def foto_para_pdf(
    caminhos_fotos: list[str | Path],
    saida: str | Path,
    margem_pt: float = 20.0,
) -> Path:
    """Converte lista de fotos JPG/PNG em PDF A4 legível sem MuPDF."""
    if not caminhos_fotos:
        raise ValueError("É necessário informar ao menos uma imagem para gerar o PDF.")

    writer = PdfWriter()
    area_w = A4_LARGURA_PT - (2 * margem_pt)
    area_h = A4_ALTURA_PT - (2 * margem_pt)

    for caminho in caminhos_fotos:
        img_path = Path(caminho)
        if not img_path.exists():
            raise FileNotFoundError(f"Imagem não encontrada: {img_path}")
        img_ref, w_px, h_px = writer.adicionar_imagem(img_path)
        escala = min(area_w / w_px, area_h / h_px)
        w_pt = w_px * escala
        h_pt = h_px * escala
        x_pt = (A4_LARGURA_PT - w_pt) / 2.0
        y_pt = (A4_ALTURA_PT - h_pt) / 2.0

        conteudo = f"q {w_pt:.4f} 0 0 {h_pt:.4f} {x_pt:.4f} {y_pt:.4f} cm /Im1 Do Q\n".encode(
            "ascii"
        )
        recursos = {PdfName("/XObject"): {PdfName("/Im1"): img_ref}}
        writer.adicionar_pagina(A4_LARGURA_PT, A4_ALTURA_PT, recursos, conteudo)

    destino = Path(saida)
    destino.parent.mkdir(parents=True, exist_ok=True)
    writer.salvar(destino)
    return destino
