"""Hilfen für Beträge, Prozentsätze und UIDs."""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")
NULL = Decimal("0")

_XML_ZAHL = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)$")


def runde(wert: Decimal) -> Decimal:
    """Kaufmännisch auf Cent runden (halbe Cent weg von null)."""
    return wert.quantize(CENT, rounding=ROUND_HALF_UP)


def xml_zahl(text: str | None) -> Decimal | None:
    """Zahl im XML-Format (Punkt als Dezimaltrenner). None, wenn leer oder ungültig."""
    if text is None:
        return None
    text = text.strip()
    if not _XML_ZAHL.match(text):
        return None
    try:
        return Decimal(text)
    except InvalidOperation:  # pragma: no cover - durch Regex ausgeschlossen
        return None


def betrag_csv(wert: Decimal) -> str:
    """Betrag mit Dezimalkomma, zwei Nachkommastellen, nie -0,00."""
    wert = runde(wert)
    if wert == 0:
        wert = Decimal("0.00")
    return f"{wert:.2f}".replace(".", ",")


def zahl_ohne_nullen(wert: Decimal) -> str:
    """Prozentsatz ohne nachgestellte Nullen mit Dezimalkomma (20, 2,5)."""
    text = format(wert.normalize(), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text in ("-0", ""):
        text = "0"
    return text.replace(".", ",")


def normalisiere_uid(uid: object) -> str | None:
    """Leerzeichen entfernen, Großbuchstaben; leer oder Ersatz-UID 00000000 gilt als fehlend."""
    if uid is None:
        return None
    text = re.sub(r"\s+", "", str(uid)).upper()
    if not text or text == "00000000":
        return None
    return text
