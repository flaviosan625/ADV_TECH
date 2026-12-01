"""Gerador de peças DOCX e laudos PDF (Issue #16)."""

from adv_tech.gerador.documentos_cliente import (
    gerar_contrato_prestacao,
    gerar_procuracao,
)
from adv_tech.gerador.foro import ForoResolvido, resolver_comarca
from adv_tech.gerador.gerador import (
    DadosAutor,
    DadosBem,
    DadosPatrono,
    flexionar_genero,
    gerar_peticao,
    preparar_contexto_peticao,
)
from adv_tech.gerador.laudo import gerar_laudo_pdf

__all__ = [
    "DadosAutor",
    "DadosBem",
    "DadosPatrono",
    "ForoResolvido",
    "flexionar_genero",
    "gerar_contrato_prestacao",
    "gerar_laudo_pdf",
    "gerar_peticao",
    "gerar_procuracao",
    "preparar_contexto_peticao",
    "resolver_comarca",
]
