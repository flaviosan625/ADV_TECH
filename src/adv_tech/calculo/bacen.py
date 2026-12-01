"""Cliente oficial da API BACEN SGS (Issue #15)."""

from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta
from typing import Any

import httpx
from pydantic import BaseModel

from adv_tech.config import load_yaml_catalog

_DEFAULT_TIMEOUT = 15.0
_SGS_HEADERS = {
    "Accept": "application/json",
    "User-Agent": "ADV_TECH/1.0",
}

MODALIDADE_TO_CATALOG_KEY: dict[str, str] = {
    "veiculo_pf": "veiculo_pf",
    "veiculo_pj": "veiculo_pj",
    "capital_giro_pj": "capital_giro_pj",
    "capital_giro_pj_ate_365d": "capital_giro_pj_ate_365d",
    "capital_giro_pj_acima_365d": "capital_giro_pj_acima_365d",
    "capital_giro_pj_rotativo": "capital_giro_pj_rotativo",
    "pronampe": "capital_giro_pj",
    "consignado_inss": "consignado_inss",
    "consignado_publico": "consignado_publico",
    "consignado_privado": "consignado_privado",
    "consignado_total": "consignado_total",
    "pessoal_nao_consignado": "pessoal_nao_consignado",
    "pessoal_composicao_dividas": "pessoal_composicao_dividas",
    "cheque_especial_pf": "cheque_especial_pf",
    "cheque_especial_pj": "cheque_especial_pj",
    "conta_garantida_pj": "conta_garantida_pj",
}


class TaxaBacen(BaseModel):
    """Resultado de consulta ao SGS do Banco Central."""

    modalidade: str
    serie_mensal: int
    serie_anual: int | None = None
    taxa_mensal_pct: float
    taxa_anual_pct: float | None = None
    competencia: str
    fonte_url: str


def _resolver_serie_config(modalidade: str) -> tuple[str, dict[str, Any]]:
    catalogo = load_yaml_catalog("bacen_series.yaml")
    chave = MODALIDADE_TO_CATALOG_KEY.get(modalidade, modalidade)
    modalidades = catalogo.get("modalidades", {})
    if chave not in modalidades:
        raise ValueError(f"Modalidade sem série BACEN SGS mapeada: {modalidade!r}")
    base_url = catalogo["api"]["base_url"]
    return base_url, modalidades[chave]


def fatiar_janelas_10_anos(data_inicial: date, data_final: date) -> list[tuple[date, date]]:
    """Fatia intervalos maiores que 10 anos (regra oficial API BCB desde 26/03/2025)."""
    if data_inicial > data_final:
        raise ValueError("data_inicial não pode ser posterior a data_final")

    janelas: list[tuple[date, date]] = []
    atual_inicio = data_inicial
    while atual_inicio <= data_final:
        try:
            limite = atual_inicio.replace(year=atual_inicio.year + 10) - timedelta(days=1)
        except ValueError:
            # 29/02 -> 28/02 dez anos depois
            limite = atual_inicio.replace(year=atual_inicio.year + 10, day=28) - timedelta(days=1)
        atual_fim = min(limite, data_final)
        janelas.append((atual_inicio, atual_fim))
        atual_inicio = atual_fim + timedelta(days=1)
    return janelas


def _primeiro_dia_tres_meses_antes(ini_mes: date) -> date:
    total_meses = ini_mes.year * 12 + (ini_mes.month - 1) - 3
    ano, mes0 = divmod(total_meses, 12)
    return date(ano, mes0 + 1, 1)


def fetch_serie_sgs(
    codigo_serie: int,
    data_inicial: date,
    data_final: date,
    client: httpx.Client | None = None,
    base_url: str = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados",
) -> list[dict[str, str]]:
    """Consulta uma série SGS fatiando automaticamente em janelas <= 10 anos."""
    janelas = fatiar_janelas_10_anos(data_inicial, data_final)
    registros: list[dict[str, str]] = []
    owns_client = client is None
    http = client or httpx.Client(timeout=_DEFAULT_TIMEOUT, headers=_SGS_HEADERS)
    try:
        url = base_url.format(codigo=codigo_serie)
        for ini, fim in janelas:
            params = {
                "formato": "json",
                "dataInicial": ini.strftime("%d/%m/%Y"),
                "dataFinal": fim.strftime("%d/%m/%Y"),
            }
            payload: Any = None
            for tentativa in range(2):
                resp = http.get(url, params=params, headers=_SGS_HEADERS)
                if resp.status_code == 404:
                    payload = []
                    break
                resp.raise_for_status()
                try:
                    payload = resp.json()
                    break
                except ValueError:
                    if tentativa == 1:
                        raise LookupError(
                            f"Resposta não-JSON da API BACEN SGS para série {codigo_serie}."
                        )
            if isinstance(payload, list):
                registros.extend(payload)
    finally:
        if owns_client:
            http.close()
    return registros


def _extrair_valor_para_competencia(
    registros: list[dict[str, str]],
) -> tuple[float, str]:
    if not registros:
        raise LookupError("Nenhum registro retornado pela API BACEN SGS para o período.")
    ordenados = sorted(
        registros,
        key=lambda item: datetime.strptime(str(item["data"]), "%d/%m/%Y").date(),
    )
    ultimo = ordenados[-1]
    return float(ultimo["valor"]), str(ultimo["data"])


def consultar_bacen_detalhado(
    modalidade: str,
    data: date,
    client: httpx.Client | None = None,
) -> TaxaBacen:
    """Consulta taxa média mensal e anual no BACEN SGS para a competência da contratação."""
    base_url, cfg = _resolver_serie_config(modalidade)
    serie_mensal = int(cfg["serie_mensal"])
    serie_anual = int(cfg["serie_anual"]) if cfg.get("serie_anual") else None

    ultimo_dia = calendar.monthrange(data.year, data.month)[1]
    ini_mes = date(data.year, data.month, 1)
    fim_mes = date(data.year, data.month, ultimo_dia)
    ini_consulta = ini_mes

    owns_client = client is None
    http = client or httpx.Client(timeout=_DEFAULT_TIMEOUT, headers=_SGS_HEADERS)
    try:
        reg_mensal = fetch_serie_sgs(serie_mensal, ini_mes, fim_mes, client=http, base_url=base_url)
        if not reg_mensal:
            # Fallback controlado respeitando a trava de até 3 meses da validação BACEN
            ini_consulta = max(
                ini_mes - timedelta(days=90),
                _primeiro_dia_tres_meses_antes(ini_mes),
            )
            reg_mensal = fetch_serie_sgs(
                serie_mensal, ini_consulta, fim_mes, client=http, base_url=base_url
            )
        taxa_m, competencia = _extrair_valor_para_competencia(reg_mensal)

        taxa_a: float | None = None
        if serie_anual is not None:
            reg_anual = fetch_serie_sgs(
                serie_anual,
                ini_consulta,
                fim_mes,
                client=http,
                base_url=base_url,
            )
            if reg_anual:
                par = next(
                    (item for item in reg_anual if str(item.get("data")) == competencia),
                    None,
                )
                if par is not None:
                    taxa_a = float(par["valor"])
                else:
                    taxa_a, _ = _extrair_valor_para_competencia(reg_anual)
    finally:
        if owns_client:
            http.close()

    fonte_url = (
        f"{base_url.format(codigo=serie_mensal)}?formato=json"
        f"&dataInicial={ini_consulta.strftime('%d/%m/%Y')}"
        f"&dataFinal={fim_mes.strftime('%d/%m/%Y')}"
    )
    return TaxaBacen(
        modalidade=modalidade,
        serie_mensal=serie_mensal,
        serie_anual=serie_anual,
        taxa_mensal_pct=taxa_m,
        taxa_anual_pct=taxa_a,
        competencia=competencia,
        fonte_url=fonte_url,
    )


def consultar_bacen(
    modalidade: str,
    data: date,
    client: httpx.Client | None = None,
) -> float:
    """Retorna a taxa média mensal (% a.m.) do BACEN SGS para a modalidade e data."""
    return consultar_bacen_detalhado(modalidade, data, client=client).taxa_mensal_pct
