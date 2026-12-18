"""Datenmodell eines gelesenen Belegs (unabhängig vom Eingabeformat)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal


class NichtLesbar(Exception):
    """Der Beleg kann nicht gelesen werden (Grund NICHT_LESBAR)."""


@dataclass
class Partei:
    name: str | None = None
    uid: str | None = None  # normalisiert, None wenn fehlend oder 00000000


@dataclass
class Position:
    text: str
    netto: Decimal
    satz: Decimal | None


@dataclass
class Steuerzeile:
    satz: Decimal | None
    netto: Decimal
    steuer: Decimal


@dataclass
class Beleg:
    datei: str
    quelle: str  # "ebinterface", "cii" oder "textpdf"
    nummer: str | None = None
    datum: date | None = None
    gutschrift: bool = False
    aussteller: Partei = field(default_factory=Partei)
    empfaenger: Partei = field(default_factory=Partei)
    waehrung: str | None = None
    steuern: list[Steuerzeile] = field(default_factory=list)
    brutto: Decimal | None = None
    positionen: list[Position] | None = None  # None bei Text-PDF
    skonto_pz: Decimal | None = None
    skonto_tage: int | None = None
    # Nur Text-PDF: Grund, warum die Beträge nicht eindeutig gelesen werden konnten.
    betraege_unklar: str | None = None

    @property
    def ist_xml(self) -> bool:
        return self.positionen is not None
