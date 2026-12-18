"""Regras gerais de limpeza (spec.md, Seção 4.2)."""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation

# Legenda oficial do SIDRA/IBGE. Comparação SEMPRE por igualdade exata (nunca "contém"):
# "-0.07" é um número negativo válido (deflação), não o símbolo "-".
ZERO_ABSOLUTO = "-"                        # zero absoluto, não resultante de cálculo
SIMBOLOS_NULOS = {"..", "...", "X"}        # não se aplica / não disponível / inibido


def converter_valor(texto: object) -> Decimal | None:
    """Converte o valor textual da API em Decimal, aplicando a legenda do IBGE.

    Um texto que não é número nem símbolo conhecido gera erro: dado inesperado
    não é descartado em silêncio (agents.md, regra 5.12).
    """
    if texto is None:
        return None
    valor = str(texto).strip()
    if valor == ZERO_ABSOLUTO:
        return Decimal(0)
    if valor in SIMBOLOS_NULOS:
        return None
    try:
        return Decimal(valor)
    except InvalidOperation as erro:
        raise ValueError(f"Valor inesperado na fonte: {texto!r}") from erro


def converter_periodo_mensal(periodo: str) -> date:
    """'202611' -> date(2026, 11, 1): primeiro dia do mês de referência."""
    return date(int(periodo[:4]), int(periodo[4:6]), 1)


def converter_data_bcb(texto: str) -> date:
    """'13/12/2026' -> date(2026, 12, 13)."""
    return datetime.strptime(texto, "%d/%m/%Y").date()
