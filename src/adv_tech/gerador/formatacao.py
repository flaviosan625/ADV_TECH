"""Formatação determinística de valores e datas em português brasileiro."""

from __future__ import annotations

from datetime import date
from decimal import Decimal


def moeda(valor: float | Decimal) -> str:
    texto = f"{Decimal(str(valor)):,.2f}"
    return "R$ " + texto.replace(",", "#").replace(".", ",").replace("#", ".")


def percentual(valor: float | Decimal, casas: int = 2) -> str:
    return f"{Decimal(str(valor)):.{casas}f}".replace(".", ",") + "%"


def data_br(valor: date | None) -> str:
    return valor.strftime("%d/%m/%Y") if valor else "não informada"
