"""Schemas canônicos multi-financeiras para extração de CCBs (Issue #14)."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

ModalidadeCCB = Literal[
    "veiculo_pf",
    "veiculo_pj",
    "capital_giro_pj",
    "capital_giro_pj_ate_365d",
    "capital_giro_pj_acima_365d",
    "capital_giro_pj_rotativo",
    "pronampe",
    "consignado_inss",
    "consignado_publico",
    "consignado_privado",
    "consignado_total",
    "pessoal_nao_consignado",
    "pessoal_composicao_dividas",
    "cheque_especial_pf",
    "cheque_especial_pj",
    "conta_garantida_pj",
    "outro",
]


class InstituicaoFinanceira(BaseModel):
    """Dados da instituição credora extraídos da CCB."""

    nome_curto: str = ""
    razao_social: str = ""
    cnpj: str = ""
    endereco: str = ""


class CoberturaSeguro(BaseModel):
    """Cobertura individual vinculada a seguro embutido."""

    tipo: str
    valor: float = 0.0
    elegibilidade: str = ""


class SeguroExtraido(BaseModel):
    """Seguro vinculado ao contrato (prestamista, AP, assistência)."""

    nome_literal: str
    categoria: Literal[
        "prestamista",
        "protecao_financeira",
        "acidentes_pessoais",
        "assistencia",
        "outro",
    ] = "prestamista"
    seguradora: str = ""
    valor_premio: float = 0.0
    financiado_junto: bool = True
    forma_custeio_declarada: str = ""
    termo_apartado: bool = False
    opcao_recusa_explicita: bool = False
    liberdade_escolha_seguradora: bool = False
    coberturas: list[CoberturaSeguro] = Field(default_factory=list)
    trecho_literal: str = ""
    pagina: int = 0


class TarifaAcessoria(BaseModel):
    """Tarifa ou despesa acessória normalizada para categoria canônica."""

    nome_literal: str
    categoria_canonica: Literal[
        "tarifa_cadastro",
        "tarifa_avaliacao",
        "registro_contrato",
        "servicos_terceiros",
        "correspondente_bancario",
        "outro",
    ] = "outro"
    valor: float = 0.0
    financiado_junto: bool = True
    trecho_literal: str = ""
    pagina: int = 0


class AlertaAuditoria(BaseModel):
    """Red flag jurídico/financeiro detectado automaticamente."""

    tipo: Literal[
        "seguro_incompativel_profissao",
        "oferta_combo",
        "contradicao_cobranca",
        "venda_casada",
        "divergencia_matematica",
        "foro_desfavoravel",
    ]
    descricao: str
    trecho_literal: str = ""
    pagina: int = 0


class BemOperacao(BaseModel):
    """Identificação opcional do veículo ou bem vinculado à CCB."""

    marca: str = ""
    modelo: str = ""
    ano: str = ""
    placa: str = ""
    chassi: str = ""
    renavam: str = ""


class DadosCliente(BaseModel):
    """Dados pessoais do cliente/devedor extraídos da CCB."""

    nome: str = ""
    cpf: str = ""
    profissao: str = ""
    estado_civil: str = ""
    endereco: str = ""
    cep: str = ""
    cidade: str = ""
    uf: str = ""


class ContratoExtraido(BaseModel):
    """Schema canônico multi-financeiras para CCBs."""

    cliente: DadosCliente = Field(default_factory=DadosCliente)
    instituicao_financeira: InstituicaoFinanceira = Field(
        default_factory=InstituicaoFinanceira
    )
    numero_contrato_ccb: str = ""
    numero_cac: str = ""
    modalidade: ModalidadeCCB = "veiculo_pf"
    sistema_amortizacao: Literal["price", "sac", "nao_informado"] = "price"
    data_contratacao: date | None = None
    local_assinatura_cidade: str = ""
    local_assinatura_uf: str = ""
    status_contrato: Literal["ativo", "quitado", "renegociado"] = "ativo"
    valor_bem_ou_credito: float = 0.0
    valor_entrada: float = 0.0
    valor_liquido_liberado: float = 0.0
    valor_total_financiado: float = 0.0
    prazo_meses: int = 0
    valor_parcela: float = 0.0
    taxa_juros_diaria_pct: float = 0.0
    taxa_juros_mensal_pct: float = 0.0
    taxa_juros_anual_pct: float = 0.0
    cet_mensal_pct: float = 0.0
    cet_anual_pct: float = 0.0
    capitalizacao_diaria_expressa: bool = False
    seguros: list[SeguroExtraido] = Field(default_factory=list)
    tarifas_acessorias: list[TarifaAcessoria] = Field(default_factory=list)
    iof_total: float = 0.0
    bem: BemOperacao = Field(default_factory=BemOperacao)
    alertas_auditoria: list[AlertaAuditoria] = Field(default_factory=list)
    nivel_confianca: Literal["alto", "medio", "baixo"] = "medio"
