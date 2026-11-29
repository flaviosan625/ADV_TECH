"""Motor de cálculo financeiro: Price/SAC, BACEN SGS, Pro Rata e Valor da Causa (Issue #15)."""

from adv_tech.calculo.amortizacao import (
    ParcelaAmortizacao,
    calcular_iof_proporcional,
    calcular_parcela_price,
    calcular_pro_rata,
    gerar_tabela_price,
    gerar_tabela_sac,
    validar_equacao_ccb,
    verificar_capitalizacao_duodecuplo,
)
from adv_tech.calculo.bacen import (
    TaxaBacen,
    consultar_bacen,
    consultar_bacen_detalhado,
    fatiar_janelas_10_anos,
    fetch_serie_sgs,
)
from adv_tech.calculo.motor import CenarioCalculo, ResultadoCalculo, calcular

__all__ = [
    "CenarioCalculo",
    "ParcelaAmortizacao",
    "ResultadoCalculo",
    "TaxaBacen",
    "calcular",
    "calcular_iof_proporcional",
    "calcular_parcela_price",
    "calcular_pro_rata",
    "consultar_bacen",
    "consultar_bacen_detalhado",
    "fatiar_janelas_10_anos",
    "fetch_serie_sgs",
    "gerar_tabela_price",
    "gerar_tabela_sac",
    "validar_equacao_ccb",
    "verificar_capitalizacao_duodecuplo",
]
