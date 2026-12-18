"""Laden und Prüfen der Regeldatei eines Mandanten."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .zahlen import normalisiere_uid

BELEGARTEN = ("ER", "EG", "AR", "AG")
STEUERFAELLE = ("inland", "ig_erwerb", "reverse_charge")


class RegelFehler(Exception):
    """Die Regeldatei ist unlesbar oder ungültig (Exit-Code 2)."""


@dataclass
class Stichwort:
    enthaelt: str
    gkonto: str | None


@dataclass
class Partner:
    index: int
    uid: str | None
    name: str | None
    konto: str | None
    gkonto: str | None
    steuerfall: str
    stichworte: list[Stichwort] = field(default_factory=list)


@dataclass
class Regeln:
    mandant_name: str | None
    mandant_uid: str
    buchsymbole: dict[str, str]
    belegnr_start: dict[str, int]
    steuercodes: dict[str, str | None]  # None = Schlüssel fehlt in der Regeldatei
    steuersaetze: list[Decimal]
    eigenverbrauch_prozent: Decimal
    partner: list[Partner]

    def partner_nach_uid(self, uid: str) -> Partner | None:
        return next((p for p in self.partner if p.uid == uid), None)

    def partner_nach_name(self, name: str) -> Partner | None:
        gesucht = name.strip().lower()
        return next(
            (p for p in self.partner if p.name is not None and p.name.strip().lower() == gesucht),
            None,
        )


def _text(wert: object, was: str, leer_ist_none: bool = True) -> str | None:
    if wert is None:
        return None
    if isinstance(wert, bool) or not isinstance(wert, (str, int)):
        raise RegelFehler(f"{was} muss Text sein, ist aber {json.dumps(wert, ensure_ascii=False)}.")
    text = str(wert).strip()
    if leer_ist_none and not text:
        return None
    return text


def _zahl(wert: object, was: str) -> Decimal:
    if isinstance(wert, bool) or not isinstance(wert, (int, float, str)):
        raise RegelFehler(f"{was} muss eine Zahl sein.")
    try:
        zahl = Decimal(str(wert).strip().replace(",", "."))
    except InvalidOperation:
        raise RegelFehler(f"{was} muss eine Zahl sein, ist aber „{wert}“.") from None
    if not zahl.is_finite():
        raise RegelFehler(f"{was} muss eine Zahl sein.")
    return zahl


def lade_regeln(pfad: Path) -> Regeln:
    try:
        roh = pfad.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise RegelFehler(f"Regeldatei {pfad} nicht gefunden.") from None
    except (OSError, UnicodeDecodeError) as fehler:
        raise RegelFehler(f"Regeldatei {pfad} kann nicht gelesen werden ({fehler}).") from None
    try:
        daten = json.loads(roh)
    except json.JSONDecodeError as fehler:
        raise RegelFehler(
            f"Regeldatei {pfad} ist kein gültiges JSON (Zeile {fehler.lineno}, Spalte {fehler.colno}: {fehler.msg})."
        ) from None
    if not isinstance(daten, dict):
        raise RegelFehler("Die Regeldatei muss ein JSON-Objekt ({ … }) sein.")
    return pruefe_regeln(daten)


def pruefe_regeln(daten: dict) -> Regeln:
    for schluessel in ("mandant", "buchsymbole", "steuercodes", "steuersaetze", "partner"):
        if schluessel not in daten:
            raise RegelFehler(f"Pflichtschlüssel „{schluessel}“ fehlt in der Regeldatei.")

    mandant = daten["mandant"]
    if not isinstance(mandant, dict):
        raise RegelFehler("„mandant“ muss ein Objekt mit „uid“ (und „name“) sein.")
    mandant_uid = normalisiere_uid(_text(mandant.get("uid"), "mandant.uid"))
    if mandant_uid is None:
        raise RegelFehler("Pflichtschlüssel „mandant.uid“ fehlt oder ist leer.")

    symbole = daten["buchsymbole"]
    if not isinstance(symbole, dict):
        raise RegelFehler("„buchsymbole“ muss ein Objekt sein, z. B. {\"ER\": \"ER\", …}.")
    buchsymbole = {}
    for art in BELEGARTEN:
        wert = _text(symbole.get(art), f"buchsymbole.{art}")
        buchsymbole[art] = wert if wert is not None else art

    start_roh = daten.get("belegnr_start", {})
    if start_roh is None:
        start_roh = {}
    if not isinstance(start_roh, dict):
        raise RegelFehler("„belegnr_start“ muss ein Objekt sein, z. B. {\"ER\": 1, …}.")
    belegnr_start = {}
    for art in BELEGARTEN:
        wert = start_roh.get(art, 1)
        if isinstance(wert, str) and wert.strip().isdigit():
            wert = int(wert.strip())
        if isinstance(wert, bool) or not isinstance(wert, int) or wert < 0:
            raise RegelFehler(f"belegnr_start.{art} muss eine ganze Zahl ab 0 sein.")
        belegnr_start[art] = wert

    codes_roh = daten["steuercodes"]
    if not isinstance(codes_roh, dict):
        raise RegelFehler("„steuercodes“ muss ein Objekt sein.")
    steuercodes: dict[str, str | None] = {}
    for fall in ("vorsteuer", "umsatzsteuer", "ig_erwerb", "reverse_charge", "steuerfrei"):
        if fall in codes_roh:
            wert = codes_roh[fall]
            steuercodes[fall] = "" if wert is None else _text(wert, f"steuercodes.{fall}", False)
        else:
            steuercodes[fall] = None

    saetze_roh = daten["steuersaetze"]
    if not isinstance(saetze_roh, list):
        raise RegelFehler("„steuersaetze“ muss eine Liste von Zahlen sein, z. B. [20, 13, 10, 0].")
    steuersaetze = [_zahl(s, "Eintrag in steuersaetze") for s in saetze_roh]

    if "eigenverbrauch_prozent" in daten and daten["eigenverbrauch_prozent"] is not None:
        eigen = _zahl(daten["eigenverbrauch_prozent"], "eigenverbrauch_prozent")
    else:
        eigen = Decimal(20)

    partner_roh = daten["partner"]
    if not isinstance(partner_roh, list):
        raise RegelFehler("„partner“ muss eine Liste sein.")
    partner = []
    for i, p in enumerate(partner_roh):
        was = f"partner[{i}]"
        if not isinstance(p, dict):
            raise RegelFehler(f"{was} muss ein Objekt sein.")
        steuerfall = _text(p.get("steuerfall"), f"{was}.steuerfall") or "inland"
        stichworte = []
        sw_roh = p.get("stichworte") or []
        if not isinstance(sw_roh, list):
            raise RegelFehler(f"{was}.stichworte muss eine Liste sein.")
        for j, sw in enumerate(sw_roh):
            if not isinstance(sw, dict):
                raise RegelFehler(f"{was}.stichworte[{j}] muss ein Objekt sein.")
            enthaelt = _text(sw.get("enthaelt"), f"{was}.stichworte[{j}].enthaelt", False)
            if not enthaelt:
                continue  # leeres Stichwort würde auf alles passen
            stichworte.append(Stichwort(enthaelt, _text(sw.get("gkonto"), f"{was}.stichworte[{j}].gkonto")))
        name = p.get("name")
        if name is not None and not isinstance(name, str):
            raise RegelFehler(f"{was}.name muss Text sein.")
        partner.append(
            Partner(
                index=i,
                uid=normalisiere_uid(_text(p.get("uid"), f"{was}.uid")),
                name=name if name and name.strip() else None,
                konto=_text(p.get("konto"), f"{was}.konto"),
                gkonto=_text(p.get("gkonto"), f"{was}.gkonto"),
                steuerfall=steuerfall,
                stichworte=stichworte,
            )
        )

    return Regeln(
        mandant_name=mandant.get("name") if isinstance(mandant.get("name"), str) else None,
        mandant_uid=mandant_uid,
        buchsymbole=buchsymbole,
        belegnr_start=belegnr_start,
        steuercodes=steuercodes,
        steuersaetze=steuersaetze,
        eigenverbrauch_prozent=eigen,
        partner=partner,
    )
