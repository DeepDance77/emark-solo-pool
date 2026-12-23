"""eMark-Einheiten.

1 DEM = 1_000_000 Einheiten (eMark v2.1.1.0, src/main.h: COIN = 1000000). Das sind 6 Dezimalstellen.
Alle Betraege im Pool sind ganze Zahlen in Einheiten (kleinste Einheit).
"""
from __future__ import annotations

COIN = 1_000_000
DECIMALS = 6


def format_dem(units: int) -> str:
    """Einheiten -> DEM-Text ohne Rundungsfehler, z. B. 10_000_000 -> '10'."""
    if not isinstance(units, int) or isinstance(units, bool):
        raise TypeError("units must be int")
    sign = "-" if units < 0 else ""
    whole, frac = divmod(abs(units), COIN)
    if frac == 0:
        return f"{sign}{whole}"
    return f"{sign}{whole}.{frac:0{DECIMALS}d}".rstrip("0")


def parse_dem(text: str) -> int:
    """DEM-Text -> Einheiten. Mehr als 6 Nachkommastellen sind ein Fehler."""
    t = text.strip()
    neg = t.startswith("-")
    if neg:
        t = t[1:]
    if not t or t.count(".") > 1 or not t.replace(".", "").isdigit():
        raise ValueError(f"invalid DEM amount: {text!r}")
    whole, _, frac = t.partition(".")
    if len(frac) > DECIMALS:
        raise ValueError(f"too many decimal places (max {DECIMALS})")
    value = int(whole or "0") * COIN + int((frac + "0" * DECIMALS)[:DECIMALS])
    return -value if neg else value
