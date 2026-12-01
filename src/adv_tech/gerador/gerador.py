"""Contexto e renderização da petição inicial parametrizada (Issue #16)."""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from pathlib import Path
from typing import Literal

from docxtpl import DocxTemplate
from jinja2 import Environment, StrictUndefined
from pydantic import BaseModel

from adv_tech.calculo.motor import ResultadoCalculo, validar_vinculo_calculo
from adv_tech.config import load_yaml_catalog
from adv_tech.extrator_ccb.schemas import ContratoExtraido
from adv_tech.gerador.formatacao import data_br, moeda, percentual
from adv_tech.gerador.foro import ForoResolvido, resolver_comarca


class DadosAutor(BaseModel):
    """Dados do cliente para qualificação e flexão de gênero."""

    nome_completo: str
    genero: Literal["M", "F"]
    nacionalidade_base: str = "brasileir"
    estado_civil_base: str = ""
    profissao: str = ""
    profissao_base: str = ""
    cpf: str = ""
    endereco: str = ""
    cep: str = ""
    cidade: str = ""
    uf: str = ""


class DadosBem(BaseModel):
    """Dados opcionais do bem, fornecidos pela CCB ou pelo operador."""

    marca: str = ""
    modelo: str = ""
    ano: str = ""
    placa: str = ""
    chassi: str = ""
    renavam: str = ""

    @property
    def informado(self) -> bool:
        return any(value for value in self.model_dump().values())


class DadosPatrono(BaseModel):
    nome: str
    oab_uf: str
    oab_numero: str


def flexionar_genero(
    radical: str, genero: Literal["M", "F"], masc: str = "o", fem: str = "a"
) -> str:
    """Flexiona termo conforme gênero do autor (ex.: brasileir + o/a)."""
    return f"{radical}{masc if genero == 'M' else fem}"


def _normalizar(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto)
    return " ".join(
        "".join(c for c in decomposto if not unicodedata.combining(c)).casefold().split()
    )


def _somente_digitos(texto: str) -> str:
    return re.sub(r"\D", "", texto)


def _dados_reu(contrato: ContratoExtraido, endereco_reu: str) -> dict[str, str]:
    extraido = contrato.instituicao_financeira
    catalogo = load_yaml_catalog("instituicoes.yaml").get("instituicoes_financeiras", {})
    correspondente: dict = {}
    cnpj_extraido = _somente_digitos(extraido.cnpj)
    if cnpj_extraido:
        correspondente = next(
            (
                dados
                for dados in catalogo.values()
                if _somente_digitos(dados.get("cnpj", "")) == cnpj_extraido
            ),
            {},
        )
    if not correspondente and not cnpj_extraido:
        nomes = {_normalizar(extraido.nome_curto), _normalizar(extraido.razao_social)} - {""}
        correspondente = next(
            (
                dados
                for dados in catalogo.values()
                if nomes
                & {
                    _normalizar(nome)
                    for nome in [
                        dados.get("nome_curto", ""),
                        dados.get("razao_social", ""),
                        *dados.get("aliases", []),
                    ]
                }
            ),
            {},
        )
    razao = correspondente.get("razao_social", "") or extraido.razao_social
    cnpj = extraido.cnpj or correspondente.get("cnpj", "")
    endereco = endereco_reu.strip() or extraido.endereco.strip() or correspondente.get("endereco", "")
    if not razao or not cnpj or not endereco:
        raise ValueError("Razão social, CNPJ e endereço da ré são obrigatórios para a petição")
    return {
        "razao_social": razao,
        "cnpj": cnpj,
        "endereco": endereco,
        "nome_curto": extraido.nome_curto or correspondente.get("nome_curto", razao),
    }


def preparar_contexto_peticao(
    autor: DadosAutor,
    patrono: DadosPatrono,
    contrato: ContratoExtraido,
    resultado: ResultadoCalculo,
    *,
    endereco_reu: str = "",
    dados_bem: DadosBem | None = None,
    tutela_busca_apreensao: bool = False,
    fundamento_tutela: str = "",
    justica_gratuita: bool = False,
    fundamento_gratuidade: str = "",
    foro_confirmado_manualmente: bool = False,
    data_geracao: date | None = None,
) -> dict:
    """Monta contexto com valores do cálculo e flags da auditoria, sem totais manuais."""
    obrigatorios = {
        "nome do autor": autor.nome_completo,
        "CPF do autor": autor.cpf,
        "endereço do autor": autor.endereco,
        "CEP do autor": autor.cep,
        "cidade do autor": autor.cidade,
        "UF do autor": autor.uf,
        "nome do patrono": patrono.nome,
        "UF da OAB": patrono.oab_uf,
        "número da OAB": patrono.oab_numero,
    }
    faltantes = [nome for nome, valor in obrigatorios.items() if not valor.strip()]
    if faltantes:
        raise ValueError("Dados obrigatórios ausentes: " + ", ".join(faltantes))
    if (
        not contrato.numero_contrato_ccb
        or contrato.data_contratacao is None
        or contrato.valor_total_financiado <= 0
        or contrato.valor_parcela <= 0
        or contrato.prazo_meses <= 0
    ):
        raise ValueError("Número, data, total financiado, parcela e prazo da CCB são obrigatórios")
    if tutela_busca_apreensao and not fundamento_tutela.strip():
        raise ValueError("Fundamento da tutela é obrigatório quando solicitada")
    if justica_gratuita and not fundamento_gratuidade.strip():
        raise ValueError("Fundamento da gratuidade é obrigatório quando solicitada")
    if not resultado.cenarios:
        raise ValueError("ResultadoCalculo deve conter ao menos um cenário")
    if autor.profissao and autor.profissao_base:
        raise ValueError("Informe profissão pronta ou profissão-base, não ambas")
    validar_vinculo_calculo(contrato, resultado)

    foro: ForoResolvido = resolver_comarca(autor.cep, autor.cidade, autor.uf)
    if not foro.cep_confirmado and not foro_confirmado_manualmente:
        raise ValueError(
            "CEP fora da faixa catalogada; confira a comarca e o sistema e marque "
            "foro_confirmado_manualmente=True"
        )
    reu = _dados_reu(contrato, endereco_reu)
    categorias_seguro = {seguro.categoria for seguro in contrato.seguros}
    categorias_tarifa = {tarifa.categoria_canonica for tarifa in contrato.tarifas_acessorias}
    alertas = {alerta.tipo for alerta in contrato.alertas_auditoria}
    bem = dados_bem or DadosBem.model_validate(contrato.bem.model_dump())
    descricao_bem = ", ".join(
        f"{rotulo}: {valor}"
        for rotulo, valor in [
            ("marca", bem.marca), ("modelo", bem.modelo), ("ano", bem.ano),
            ("placa", bem.placa), ("chassi", bem.chassi), ("Renavam", bem.renavam),
        ]
        if valor
    )
    dados_autor = autor.model_dump()
    dados_autor["profissao_flexionada"] = (
        flexionar_genero(autor.profissao_base, autor.genero)
        if autor.profissao_base else autor.profissao
    )
    return {
        "autor": dados_autor,
        "patrono": patrono.model_dump(),
        "reu": reu,
        "foro": foro.model_dump(),
        "foro_confirmado_manualmente": foro_confirmado_manualmente,
        "sistema_e_cidade": foro.sistema_e_cidade,
        "contrato": contrato.model_dump(),
        "resultado": resultado.model_dump(),
        "dados_bem": bem.model_dump(),
        "bem_informado": bem.informado,
        "descricao_bem": descricao_bem,
        "seguros": [seguro.model_dump() for seguro in contrato.seguros],
        "tarifas": [tarifa.model_dump() for tarifa in contrato.tarifas_acessorias],
        "cenarios": [cenario.model_dump() for cenario in resultado.cenarios],
        "seguro_prestamista": bool(
            categorias_seguro & {"prestamista", "protecao_financeira"}
        ),
        "seguro_incompativel_profissao": "seguro_incompativel_profissao" in alertas,
        "oferta_combo": "oferta_combo" in alertas,
        "contradicao_cobranca": "contradicao_cobranca" in alertas,
        "tarifa_cadastro": "tarifa_cadastro" in categorias_tarifa,
        "tarifa_avaliacao": "tarifa_avaliacao" in categorias_tarifa,
        "registro_contrato": "registro_contrato" in categorias_tarifa,
        "servicos_terceiros": "servicos_terceiros" in categorias_tarifa,
        "juros_acima_bacen": resultado.alerta_abusividade_bacen,
        "rotulo_taxa_referencia": (
            "média BACEN com série SGS documentada"
            if resultado.taxa_bacen_detalhada
            else "taxa de referência informada sem série SGS comprovada"
        ),
        "tutela_busca_apreensao": tutela_busca_apreensao,
        "fundamento_tutela": fundamento_tutela.strip(),
        "justica_gratuita": justica_gratuita,
        "fundamento_gratuidade": fundamento_gratuidade.strip(),
        "data_geracao": data_geracao or date.today(),
    }


def gerar_peticao(template_path: str | Path, contexto: dict, saida: str | Path) -> Path:
    """Renderiza um DOCX docxtpl com filtros PT-BR e falha em variáveis ausentes."""
    origem = Path(template_path)
    destino = Path(saida)
    if not origem.is_file():
        raise FileNotFoundError(f"Template não encontrado: {origem}")
    if origem.resolve() == destino.resolve():
        raise ValueError("A saída não pode sobrescrever o template")
    destino.parent.mkdir(parents=True, exist_ok=True)
    ambiente = Environment(undefined=StrictUndefined)
    ambiente.filters["genero"] = flexionar_genero
    ambiente.filters["moeda"] = moeda
    ambiente.filters["percentual"] = percentual
    ambiente.filters["data_br"] = data_br
    doc = DocxTemplate(origem)
    doc.render(contexto, jinja_env=ambiente, autoescape=True)
    doc.save(destino)
    return destino
