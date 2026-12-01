"""Normalização multi-financeiras via catálogos YAML e sanitização LGPD (Issue #14)."""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

from adv_tech.config import load_yaml_catalog
from adv_tech.extrator_ccb.schemas import ContratoExtraido, InstituicaoFinanceira

CategoriaTarifa = Literal[
    "tarifa_cadastro",
    "tarifa_avaliacao",
    "registro_contrato",
    "servicos_terceiros",
    "correspondente_bancario",
    "outro",
]

CategoriaSeguro = Literal[
    "prestamista",
    "protecao_financeira",
    "acidentes_pessoais",
    "assistencia",
    "outro",
]

_CNPJ_RE = re.compile(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b")
_CPF_RE = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_TELEFONE_RE = re.compile(r"(?<!\d)(?:\(?\d{2}\)?\s*)?(?:9\d{4}|\d{4})-\d{4}(?!\d)")
_CEP_RE = re.compile(r"\b\d{5}-\d{3}\b")


def _normalizar_texto(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texto or "")
    sem_acentos = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", sem_acentos).strip().lower()


def _apenas_digitos(valor: str) -> str:
    return re.sub(r"\D", "", valor or "")


def sanitizar_pii_para_ia(texto: str) -> str:
    """Mascara PII do consumidor (CPF, e-mail, telefone, CEP) preservando CNPJs e valores."""
    resultado = _CPF_RE.sub("[CPF_OCULTO]", texto)
    resultado = _EMAIL_RE.sub("[EMAIL_OCULTO]", resultado)
    resultado = _TELEFONE_RE.sub("[TELEFONE_OCULTO]", resultado)
    resultado = _CEP_RE.sub("[CEP_OCULTO]", resultado)
    return resultado


def identificar_instituicao(
    texto: str = "",
    cnpj: str = "",
    nome: str = "",
) -> InstituicaoFinanceira:
    """Identifica instituição financeira pelo catálogo YAML ou por fallback do contrato."""
    catalogo = load_yaml_catalog("instituicoes.yaml").get("instituicoes_financeiras", {})
    cnpj_digits = _apenas_digitos(cnpj)
    texto_norm = _normalizar_texto(f"{nome} {texto}")

    # 1. Busca exata por CNPJ no catálogo
    if cnpj_digits:
        for item in catalogo.values():
            if _apenas_digitos(item.get("cnpj", "")) == cnpj_digits:
                return InstituicaoFinanceira(
                    nome_curto=item.get("nome_curto", nome),
                    razao_social=item.get("razao_social", ""),
                    cnpj=item.get("cnpj", cnpj),
                )
        # Um CNPJ não catalogado não pode herdar razão social de um match nominal.
        return InstituicaoFinanceira(
            nome_curto=nome.strip(),
            razao_social="",
            cnpj=cnpj,
        )

    # 2. Busca por nome/aliases no catálogo (mais específico primeiro)
    candidatos: list[tuple[int, dict]] = []
    for item in catalogo.values():
        termos = [item.get("razao_social", ""), item.get("nome_curto", ""), *item.get("aliases", [])]
        for termo in termos:
            termo_norm = _normalizar_texto(termo)
            if len(termo_norm) >= 3 and re.search(rf"\b{re.escape(termo_norm)}\b", texto_norm):
                candidatos.append((len(termo_norm), item))
    if candidatos:
        candidatos.sort(key=lambda par: par[0], reverse=True)
        melhor = candidatos[0][1]
        return InstituicaoFinanceira(
            nome_curto=melhor.get("nome_curto", nome),
            razao_social=melhor.get("razao_social", ""),
            cnpj=cnpj or melhor.get("cnpj", ""),
        )

    # 3. Fallback dinâmico para qualquer outra financeira do mercado
    cnpj_extraido = cnpj
    if not cnpj_extraido and texto:
        match = _CNPJ_RE.search(texto)
        if match:
            cnpj_extraido = match.group(0)
    return InstituicaoFinanceira(
        nome_curto=nome.strip(),
        razao_social=nome.strip().upper() if nome.strip() else "",
        cnpj=cnpj_extraido,
    )


def _match_por_sinonimos(nome_literal: str, mapa_categorias: dict[str, dict]) -> str | None:
    nome_norm = _normalizar_texto(nome_literal)
    if not nome_norm:
        return None
    pares: list[tuple[int, str]] = []
    for categoria, dados in mapa_categorias.items():
        for sinonimo in dados.get("sinonimos", []):
            sin_norm = _normalizar_texto(sinonimo)
            if not sin_norm:
                continue
            if sin_norm == nome_norm or re.search(rf"\b{re.escape(sin_norm)}\b", nome_norm):
                pares.append((len(sin_norm), categoria))
    if not pares:
        return None
    pares.sort(key=lambda par: par[0], reverse=True)
    return pares[0][1]


def categorizar_tarifa(nome_literal: str) -> CategoriaTarifa:
    """Mapeia o nome literal da tarifa na CCB para a categoria canônica via YAML."""
    tarifas = load_yaml_catalog("sinonimos_encargos.yaml").get("tarifas", {})
    encontrada = _match_por_sinonimos(nome_literal, tarifas)
    if encontrada in {
        "tarifa_cadastro",
        "tarifa_avaliacao",
        "registro_contrato",
        "servicos_terceiros",
        "correspondente_bancario",
    }:
        return encontrada  # type: ignore[return-value]
    return "outro"


def categorizar_seguro(nome_literal: str) -> CategoriaSeguro:
    """Mapeia o nome literal do seguro na CCB para a categoria canônica via YAML."""
    seguros = load_yaml_catalog("sinonimos_encargos.yaml").get("seguros", {})
    encontrada = _match_por_sinonimos(nome_literal, seguros)
    if encontrada == "prestamista":
        nome_norm = _normalizar_texto(nome_literal)
        if "protecao financeira" in nome_norm:
            return "protecao_financeira"
        return "prestamista"
    if encontrada in {"acidentes_pessoais", "assistencia"}:
        return encontrada  # type: ignore[return-value]
    return "outro"


def normalizar_contrato_extraido(
    contrato: ContratoExtraido,
    texto_referencia: str = "",
) -> ContratoExtraido:
    """Normaliza instituição, tarifas e seguros de um ContratoExtraido."""
    inst = identificar_instituicao(
        texto=texto_referencia,
        cnpj=contrato.instituicao_financeira.cnpj,
        nome=contrato.instituicao_financeira.nome_curto or contrato.instituicao_financeira.razao_social,
    )
    inst = inst.model_copy(
        update={
            "razao_social": contrato.instituicao_financeira.razao_social or inst.razao_social,
            "endereco": contrato.instituicao_financeira.endereco,
        }
    )
    tarifas_norm = [
        t.model_copy(
            update={
                "categoria_canonica": (
                    t.categoria_canonica
                    if t.categoria_canonica != "outro"
                    else categorizar_tarifa(t.nome_literal)
                )
            }
        )
        for t in contrato.tarifas_acessorias
    ]
    seguros_norm = [
        s.model_copy(
            update={
                "categoria": (
                    s.categoria if s.categoria != "outro" else categorizar_seguro(s.nome_literal)
                )
            }
        )
        for s in contrato.seguros
    ]
    return contrato.model_copy(
        update={
            "instituicao_financeira": inst,
            "tarifas_acessorias": tarifas_norm,
            "seguros": seguros_norm,
        }
    )
