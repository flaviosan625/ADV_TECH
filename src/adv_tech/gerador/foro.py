"""Resolução explícita de comarca e sistema para ações cíveis novas."""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from typing import Literal

from pydantic import BaseModel

from adv_tech.config import load_yaml_catalog

SistemaJudicial = Literal["eproc", "PJe", "e-SAJ"]


class ForoResolvido(BaseModel):
    cidade: str
    uf: str
    comarca: str
    sistema: SistemaJudicial
    fonte_cep: str
    fonte_sistema: str
    revisado_em: date
    cep_confirmado: bool

    @property
    def sistema_e_cidade(self) -> str:
        return f"{self.sistema} - {self.cidade}/{self.uf}"


def _normalizar(texto: str) -> str:
    sem_acentos = unicodedata.normalize("NFKD", texto)
    return " ".join(
        "".join(c for c in sem_acentos if not unicodedata.combining(c)).casefold().split()
    )


def resolver_comarca(cep: str = "", cidade: str = "", uf: str = "") -> ForoResolvido:
    """Consulta entradas verificadas por CEP ou cidade/UF; nunca presume sistema pela UF."""
    if cep and not re.fullmatch(r"\d{5}-?\d{3}", cep.strip()):
        raise ValueError("CEP deve conter 8 dígitos")
    cep_limpo = re.sub(r"\D", "", cep)
    uf_limpa = uf.strip().upper()
    if uf and not re.fullmatch(r"[A-Z]{2}", uf_limpa):
        raise ValueError("UF deve conter 2 letras")

    entradas = load_yaml_catalog("comarcas.yaml").get("comarcas", [])
    candidatos_cep: list[dict] = []
    if cep_limpo:
        numero = int(cep_limpo)
        for entrada in entradas:
            for inicio, fim in entrada.get("faixas_cep", []):
                if int(inicio) <= numero <= int(fim):
                    candidatos_cep.append(entrada)
                    break
    if len(candidatos_cep) > 1:
        raise ValueError("CEP ambíguo no catálogo de comarcas")

    entrada: dict | None = candidatos_cep[0] if candidatos_cep else None
    if entrada:
        if uf_limpa and uf_limpa != entrada["uf"]:
            raise ValueError("UF informada diverge do CEP catalogado")
        if cidade and _normalizar(cidade) != _normalizar(entrada["cidade"]):
            raise ValueError("Cidade informada diverge do CEP catalogado")
    elif cidade and uf_limpa:
        candidatos_cidade = [
            item
            for item in entradas
            if item["uf"] == uf_limpa and _normalizar(item["cidade"]) == _normalizar(cidade)
        ]
        if len(candidatos_cidade) > 1:
            raise ValueError("Cidade ambígua no catálogo de comarcas")
        entrada = candidatos_cidade[0] if candidatos_cidade else None
    if entrada is None:
        raise LookupError("Comarca/sistema não catalogados para o CEP ou cidade/UF informados")
    return ForoResolvido(
        cidade=entrada["cidade"],
        uf=entrada["uf"],
        comarca=entrada["comarca"],
        sistema=entrada["sistema"],
        fonte_cep=entrada.get("fonte_cep", "") if candidatos_cep else "",
        fonte_sistema=entrada["fonte_sistema"],
        revisado_em=entrada["revisado_em"],
        cep_confirmado=bool(candidatos_cep),
    )
