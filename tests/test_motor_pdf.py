"""Testes unitários e de integração do Motor PDF sem MuPDF (Issue #13)."""

from __future__ import annotations

from pathlib import Path

import pypdf
import pytest
from PIL import Image
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle

from adv_tech.motor_pdf import ResultadoPagina, ResultadoPDF, foto_para_pdf, ler_pdf


def _criar_pdf_digital_com_tabela(destino: Path) -> None:
    doc = SimpleDocTemplate(str(destino), pagesize=A4)
    dados = [
        ["Cédula de Crédito Bancário (CCB)", "Valor (R$)"],
        ["Valor Líquido Liberado — Financiamento Veículo", "24.002,00"],
        ["Seguro Proteção Financeira Total (Cardif)", "2.066,14"],
        ["Tarifa de Cadastro e Avaliação (TC + TAB)", "1.878,00"],
    ]
    tabela = Table(dados)
    tabela.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
            ]
        )
    )
    doc.build([tabela])


def test_motor_pdf_models() -> None:
    pagina = ResultadoPagina(numero=1, texto="Quadro Resumo", tem_texto=True)
    doc = ResultadoPDF(total_paginas=1, tipo="digital", paginas=[pagina])
    assert doc.total_paginas == 1
    assert doc.paginas[0].tem_texto is True


def test_ler_pdf_digital_com_acentos_e_tabela(tmp_path: Path) -> None:
    pdf_path = tmp_path / "ccb_digital.pdf"
    _criar_pdf_digital_com_tabela(pdf_path)

    res = ler_pdf(pdf_path, output_dir=tmp_path / "ocr")
    assert res.total_paginas == 1
    assert res.tipo == "digital"
    assert res.criptografado is False
    pag = res.paginas[0]
    assert pag.tem_texto is True
    assert pag.imagem_path is None
    assert "Cédula de Crédito Bancário" in pag.texto
    assert len(pag.tabelas) >= 1
    assert any("24.002,00" in str(linha) for linha in pag.tabelas[0])


def test_foto_para_pdf_exif_rgba_e_ler_escaneado(tmp_path: Path) -> None:
    # 1) PNG com canal alfa (RGBA)
    png_path = tmp_path / "rg_frente.png"
    img_rgba = Image.new("RGBA", (400, 200), (20, 80, 160, 128))
    img_rgba.save(png_path)

    # 2) JPEG com tag EXIF Orientation = 6 (90 graus)
    jpg_path = tmp_path / "ccb_foto.jpg"
    img_jpg = Image.new("RGB", (600, 300), (240, 240, 240))
    exif = img_jpg.getexif()
    exif[274] = 6  # Rotate 270 CW / 90 CCW no raw -> vira retrato após exif_transpose
    img_jpg.save(jpg_path, format="JPEG", exif=exif)

    pdf_fotos = tmp_path / "kit_fotos.pdf"
    gerado = foto_para_pdf([png_path, jpg_path], pdf_fotos)
    assert gerado.exists()

    res = ler_pdf(gerado, dpi=100, output_dir=tmp_path / "ocr_fotos")
    assert res.total_paginas == 2
    assert res.tipo == "escaneado"
    for pag in res.paginas:
        assert pag.tem_texto is False
        assert pag.imagem_path is not None
        assert Path(pag.imagem_path).exists()


def test_ler_pdf_misto(tmp_path: Path) -> None:
    digital_pdf = tmp_path / "digital.pdf"
    _criar_pdf_digital_com_tabela(digital_pdf)

    foto = tmp_path / "scan.png"
    Image.new("RGB", (300, 300), (255, 255, 255)).save(foto)
    scan_pdf = tmp_path / "scan.pdf"
    foto_para_pdf([foto], scan_pdf)

    misto_pdf = tmp_path / "misto.pdf"
    writer = pypdf.PdfWriter()
    for p in pypdf.PdfReader(str(digital_pdf)).pages:
        writer.add_page(p)
    for p in pypdf.PdfReader(str(scan_pdf)).pages:
        writer.add_page(p)
    with misto_pdf.open("wb") as fh:
        writer.write(fh)

    res = ler_pdf(misto_pdf, dpi=100, output_dir=tmp_path / "ocr_misto")
    assert res.total_paginas == 2
    assert res.tipo == "misto"
    assert res.paginas[0].tem_texto is True
    assert res.paginas[0].imagem_path is None
    assert res.paginas[1].tem_texto is False
    assert res.paginas[1].imagem_path is not None


def test_ler_pdf_protegido_com_e_sem_senha(tmp_path: Path) -> None:
    base_pdf = tmp_path / "base.pdf"
    _criar_pdf_digital_com_tabela(base_pdf)

    prot_pdf = tmp_path / "protegido.pdf"
    writer = pypdf.PdfWriter()
    for p in pypdf.PdfReader(str(base_pdf)).pages:
        writer.add_page(p)
    writer.encrypt("123456")
    with prot_pdf.open("wb") as fh:
        writer.write(fh)

    with pytest.raises(PermissionError):
        ler_pdf(prot_pdf, output_dir=tmp_path / "ocr_fail")

    res = ler_pdf(prot_pdf, senha="123456", output_dir=tmp_path / "ocr_ok")
    assert res.criptografado is True
    assert res.tipo == "digital"
    assert "2.066,14" in res.paginas[0].texto
