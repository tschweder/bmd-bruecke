"""Kommandozeile: python3 -m bmdbruecke convert --in … --regeln … --out … --unklar …"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .ausgabe import buchungen_csv, unklar_csv
from .modell import NichtLesbar
from .pdfbeleg import lese_pdf
from .regeln import RegelFehler, Regeln, lade_regeln
from .verarbeitung import Buchung, Unklar, pruefe
from .xmlbeleg import parse_xml


class AufrufFehler(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message: str):  # noqa: D401 - argparse-Schnittstelle
        raise AufrufFehler(message)


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="python3 -m bmdbruecke",
        description="Belege (ebInterface, ZUGFeRD/Factur-X, PDF) in eine BMD-NTCS-Importdatei umwandeln.",
    )
    unter = parser.add_subparsers(dest="befehl", parser_class=_Parser)
    conv = unter.add_parser("convert", help="Belegordner umwandeln")
    conv.add_argument("--in", dest="eingang", required=True, help="Ordner mit den Belegen")
    conv.add_argument("--regeln", required=True, help="Regeldatei des Mandanten (JSON)")
    conv.add_argument("--out", required=True, help="Ausgabe: Buchungsdatei für BMD (CSV)")
    conv.add_argument("--unklar", required=True, help="Ausgabe: Liste der unklaren Belege (CSV)")
    return parser


def lese_beleg(pfad: Path, regeln: Regeln):
    try:
        daten = pfad.read_bytes()
    except OSError as fehler:
        raise NichtLesbar(f"Datei kann nicht gelesen werden ({fehler.strerror}).") from None
    if pfad.suffix.lower() == ".xml":
        return parse_xml(daten, pfad.name)
    return lese_pdf(daten, pfad.name, regeln.mandant_uid)


def verarbeite_ordner(ordner: Path, regeln: Regeln) -> tuple[list[Buchung], list[Unklar]]:
    dateien = sorted(
        (p for p in ordner.iterdir() if p.suffix.lower() in (".xml", ".pdf") and p.is_file()),
        key=lambda p: p.name,
    )
    buchungen: list[Buchung] = []
    unklare: list[Unklar] = []
    gebucht: dict[tuple[int, str], str] = {}  # (Partner, Rechnungsnummer) -> Datei
    for pfad in dateien:
        try:
            beleg = lese_beleg(pfad, regeln)
            ergebnis = pruefe(beleg, regeln)
        except NichtLesbar as fehler:
            ergebnis = Unklar(pfad.name, "NICHT_LESBAR", str(fehler))
        except Exception as fehler:  # Sicherheitsnetz: lieber unklar als abbrechen
            ergebnis = Unklar(pfad.name, "NICHT_LESBAR", f"Beleg konnte nicht verarbeitet werden ({type(fehler).__name__}).")
        if isinstance(ergebnis, Buchung):
            schluessel = (ergebnis.partner.index, ergebnis.beleg.nummer)
            if schluessel in gebucht:
                ergebnis = Unklar(
                    pfad.name,
                    "DUPLIKAT",
                    f"Rechnungsnummer {ergebnis.beleg.nummer} dieses Partners wurde in diesem Lauf "
                    f"bereits mit {gebucht[schluessel]} gebucht.",
                )
            else:
                gebucht[schluessel] = pfad.name
        (buchungen if isinstance(ergebnis, Buchung) else unklare).append(ergebnis)
    return buchungen, unklare


def main(argv: list[str] | None = None) -> int:
    try:
        args = _parser().parse_args(argv)
        if args.befehl != "convert":
            raise AufrufFehler("Befehl fehlt. Aufruf: python3 -m bmdbruecke convert --in <ordner> "
                               "--regeln <regeln.json> --out <buchungen.csv> --unklar <unklar.csv>")
        ordner = Path(args.eingang)
        if not ordner.is_dir():
            raise AufrufFehler(f"Belegordner {ordner} existiert nicht oder ist kein Ordner.")
        for ziel in (Path(args.out), Path(args.unklar)):
            if not ziel.parent.is_dir():
                raise AufrufFehler(f"Ordner für die Ausgabedatei {ziel} existiert nicht.")
            if ziel.is_dir():
                raise AufrufFehler(f"Ausgabedatei {ziel} ist ein Ordner.")
        regeln = lade_regeln(Path(args.regeln))
    except AufrufFehler as fehler:
        print(f"bmdbruecke: Fehler im Aufruf: {fehler}", file=sys.stderr)
        return 2
    except RegelFehler as fehler:
        print(f"bmdbruecke: Regeldatei ungültig: {fehler}", file=sys.stderr)
        return 2

    buchungen, unklare = verarbeite_ordner(ordner, regeln)
    inhalt_buchungen = buchungen_csv(buchungen, regeln)
    inhalt_unklar = unklar_csv(unklare)
    try:
        Path(args.out).write_bytes(inhalt_buchungen)
        Path(args.unklar).write_bytes(inhalt_unklar)
    except OSError as fehler:
        print(f"bmdbruecke: Ausgabedatei kann nicht geschrieben werden: {fehler}", file=sys.stderr)
        return 2
    anzahl_zeilen = sum(len(b.zeilen) for b in buchungen)
    print(
        f"bmdbruecke: {len(buchungen)} Beleg(e) gebucht ({anzahl_zeilen} Zeilen), "
        f"{len(unklare)} unklar.",
        file=sys.stderr,
    )
    return 0


def main_konsole() -> None:
    """Einstieg für den Befehl `bmdbruecke` nach `pip install .`."""
    sys.exit(main())
