"""Motor PDF híbrido sem MuPDF (Issue #13)."""

from adv_tech.motor_pdf.escritor import PdfWriter
from adv_tech.motor_pdf.leitor import ResultadoPagina, ResultadoPDF, foto_para_pdf, ler_pdf

__all__ = ["PdfWriter", "ResultadoPDF", "ResultadoPagina", "foto_para_pdf", "ler_pdf"]
