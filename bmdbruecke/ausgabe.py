"""Schreiben von buchungen.csv (BMD-Buchungsimport) und unklar.csv."""

from __future__ import annotations

from .regeln import BELEGARTEN, Regeln
from .verarbeitung import Buchung, Unklar, bereinige
from .zahlen import betrag_csv, zahl_ohne_nullen

KOPF_BUCHUNGEN = (
    "satzart;konto;gkonto;belegnr;belegdatum;buchdatum;buchsymbol;buchcode;prozent;steuercode;"
    "betrag;steuer;text;kost;extbelegnr;gegenbuchkz;verbuchkz;skontopz;skontotage;dokument"
)
KOPF_UNKLAR = "datei;grund;hinweis"


def sortiere(buchungen: list[Buchung]) -> list[Buchung]:
    """Belegart ER, EG, AR, AG; darin Rechnungsdatum, extbelegnr, Dateiname."""
    return sorted(
        buchungen,
        key=lambda b: (BELEGARTEN.index(b.art), b.beleg.datum, b.extbelegnr, b.beleg.datei),
    )


def buchungen_csv(buchungen: list[Buchung], regeln: Regeln) -> bytes:
    zeilen = [KOPF_BUCHUNGEN]
    zaehler = dict(regeln.belegnr_start)
    for b in sortiere(buchungen):
        belegnr = zaehler[b.art]
        zaehler[b.art] += 1
        d = b.beleg.datum
        datum = f"{d.day:02d}.{d.month:02d}.{d.year:04d}"
        skontopz = skontotage = ""
        if b.beleg.skonto_pz is not None and b.beleg.skonto_tage is not None:
            skontopz = zahl_ohne_nullen(b.beleg.skonto_pz)
            skontotage = str(b.beleg.skonto_tage)
        for z in b.zeilen:
            felder = [
                "0",
                bereinige(b.partner.konto),
                bereinige(z.gkonto),
                str(belegnr),
                datum,
                datum,
                bereinige(regeln.buchsymbole[b.art]),
                "2" if b.art in ("ER", "EG") else "1",
                z.prozent,
                bereinige(z.steuercode),
                betrag_csv(z.betrag),
                "" if z.steuer is None else betrag_csv(z.steuer),
                b.text,
                "",
                b.extbelegnr,
                "E",
                "A",
                skontopz,
                skontotage,
                bereinige(b.beleg.datei),
            ]
            zeilen.append(";".join(felder))
    return ("\r\n".join(zeilen) + "\r\n").encode("cp1252", errors="replace")


def unklar_csv(unklare: list[Unklar]) -> bytes:
    zeilen = [KOPF_UNKLAR]
    for u in sorted(unklare, key=lambda u: u.datei):
        datei = u.datei.replace(";", " ").replace("\r", " ").replace("\n", " ")
        hinweis = " ".join(u.hinweis.replace(";", ",").split())
        zeilen.append(f"{datei};{u.grund};{hinweis}")
    return ("\n".join(zeilen) + "\n").encode("utf-8", errors="replace")
