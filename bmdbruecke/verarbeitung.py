"""Prüfen eines Belegs und Bilden der Buchungszeilen (FORMAT.md Abschnitte 4 und 5)."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from .modell import Beleg
from .regeln import STEUERFAELLE, Partner, Regeln
from .zahlen import CENT, NULL, betrag_csv, runde, zahl_ohne_nullen

HINWEIS_PARTNER_UNBEKANNT = "Kein Partner der Regeldatei passt zu diesem Beleg."


@dataclass
class Unklar:
    datei: str
    grund: str
    hinweis: str


@dataclass
class Zeile:
    gkonto: str
    prozent: str  # leer, wenn kein Steuercode
    steuercode: str
    betrag: Decimal
    steuer: Decimal | None  # None, wenn kein Steuercode


@dataclass
class Buchung:
    beleg: Beleg
    art: str  # ER, EG, AR, AG
    partner: Partner
    zeilen: list[Zeile]
    text: str
    extbelegnr: str


def extbelegnr(nummer: str) -> str:
    return re.sub(r"[^A-Za-z0-9\-/._]", "", nummer)[:35]


def _eur(wert: Decimal) -> str:
    return betrag_csv(wert) + " €"


def _satz_text(satz: Decimal | None) -> str:
    return "ohne Satz" if satz is None else zahl_ohne_nullen(satz) + " %"


def pruefe(beleg: Beleg, regeln: Regeln) -> Buchung | Unklar:
    """Prüft einen gelesenen Beleg; liefert die Buchung oder den Grund, warum er unklar ist."""

    def unklar(grund: str, hinweis: str) -> Unklar:
        return Unklar(beleg.datei, grund, hinweis)

    # Richtung und Partei
    if beleg.quelle == "textpdf":
        ausgang = False
    else:
        ausgang = beleg.aussteller.uid is not None and beleg.aussteller.uid == regeln.mandant_uid
    partei = beleg.empfaenger if ausgang else beleg.aussteller
    if beleg.gutschrift:
        art = "AG" if ausgang else "EG"
    else:
        art = "AR" if ausgang else "ER"
    eingang = not ausgang

    # PFLICHTFELD_FEHLT
    fehlend = []
    if not beleg.nummer:
        fehlend.append("Rechnungsnummer")
    elif not extbelegnr(beleg.nummer):
        fehlend.append(f"verwertbare Rechnungsnummer („{beleg.nummer}“ enthält keine zulässigen Zeichen)")
    if beleg.datum is None:
        fehlend.append("Rechnungsdatum (fehlt oder ungültig)")
    if beleg.brutto is None:
        fehlend.append("Gesamtbetrag")
    if beleg.quelle == "textpdf":
        if partei.uid is None:
            fehlend.append("UID des Lieferanten (im PDF keine UID außer der des Mandanten gefunden)")
    elif partei.uid is None and not partei.name:
        fehlend.append(("Empfänger" if ausgang else "Aussteller") + " (weder UID noch Name)")
    if fehlend:
        return unklar("PFLICHTFELD_FEHLT", "Es fehlt: " + ", ".join(fehlend) + ".")

    # WAEHRUNG
    if beleg.waehrung != "EUR":
        if beleg.waehrung:
            return unklar("WAEHRUNG", f"Der Beleg lautet auf {beleg.waehrung}, nicht auf EUR.")
        return unklar("WAEHRUNG", "Der Beleg nennt keine Währung; nur EUR wird automatisch gebucht.")

    # SUMME_STIMMT_NICHT
    if beleg.betraege_unklar:
        return unklar("SUMME_STIMMT_NICHT", f"Beträge im PDF nicht eindeutig lesbar: {beleg.betraege_unklar}.")
    if beleg.brutto < 0 or any(s.netto < 0 or s.steuer < 0 for s in beleg.steuern):
        return unklar(
            "SUMME_STIMMT_NICHT",
            "Der Beleg enthält negative Summen; Gutschriften müssen als Gutschrift mit positiven Beträgen kommen.",
        )
    if not beleg.steuern:
        return unklar(
            "SUMME_STIMMT_NICHT",
            f"Keine Aufteilung in Netto und Steuer gefunden; Gesamtbetrag {_eur(beleg.brutto)}.",
        )
    summe = sum((s.netto + s.steuer for s in beleg.steuern), NULL)
    if abs(summe - beleg.brutto) > CENT:
        return unklar(
            "SUMME_STIMMT_NICHT",
            f"Netto + Steuer ergibt {_eur(summe)}, der Gesamtbetrag ist aber {_eur(beleg.brutto)}.",
        )
    je_satz: dict[Decimal | None, list[Decimal]] = {}
    for s in beleg.steuern:
        werte = je_satz.setdefault(s.satz, [NULL, NULL])
        werte[0] += s.netto
        werte[1] += s.steuer
    for satz, (netto, steuer) in je_satz.items():
        if satz is not None and abs(steuer - netto * satz / 100) > CENT:
            return unklar(
                "SUMME_STIMMT_NICHT",
                f"Steuer {_satz_text(satz)} laut Beleg {_eur(steuer)}, "
                f"aus Netto {_eur(netto)} berechnet {_eur(netto * satz / 100)}.",
            )
    if beleg.ist_xml:
        pos_je_satz: dict[Decimal | None, Decimal] = defaultdict(lambda: NULL)
        for p in beleg.positionen:
            pos_je_satz[p.satz] += p.netto
        for satz in sorted(set(pos_je_satz) | set(je_satz), key=lambda s: (s is None, s or 0)):
            pos = pos_je_satz.get(satz, NULL)
            zus = je_satz.get(satz, [NULL, NULL])[0]
            if abs(pos - zus) > CENT:
                return unklar(
                    "SUMME_STIMMT_NICHT",
                    f"Positionen {_satz_text(satz)} ergeben netto {_eur(pos)}, "
                    f"die Steuerzusammenfassung nennt {_eur(zus)}.",
                )

    # Partner suchen (für Steuerfall nötig; der Grund PARTNER_UNBEKANNT kommt später)
    if partei.uid is not None:
        partner = regeln.partner_nach_uid(partei.uid)
    else:
        partner = regeln.partner_nach_name(partei.name or "")

    # STEUERSATZ_UNBEKANNT
    steuerfall = partner.steuerfall if partner else None
    if eingang and partner is not None and steuerfall not in STEUERFAELLE:
        return unklar(
            "STEUERSATZ_UNBEKANNT",
            f"Steuerfall „{steuerfall}“ des Partners ist ungültig (erlaubt: inland, ig_erwerb, reverse_charge).",
        )
    ohne_steuer = all(s.steuer == 0 for s in beleg.steuern)
    eigen = eingang and steuerfall in ("ig_erwerb", "reverse_charge")
    if eigen:
        if not ohne_steuer or any(s.satz and s.satz > 0 and s.netto != 0 for s in beleg.steuern):
            return unklar(
                "STEUERSATZ_UNBEKANNT",
                f"Partner ist als {steuerfall} hinterlegt, der Beleg weist aber Umsatzsteuer aus.",
            )
    else:
        for satz in je_satz:
            if satz is None:
                return unklar("STEUERSATZ_UNBEKANNT", "Der Beleg nennt für einen Betrag keinen Steuersatz.")
            if satz not in regeln.steuersaetze:
                return unklar(
                    "STEUERSATZ_UNBEKANNT",
                    f"Steuersatz {_satz_text(satz)} steht nicht in „steuersaetze“ der Regeldatei.",
                )
    if eingang and steuerfall == "inland" and ohne_steuer:
        uid = partei.uid or partner.uid
        if uid and uid[:2] != "AT":
            return unklar(
                "STEUERSATZ_UNBEKANNT",
                f"Ausländischer Lieferant ({uid}) ohne Umsatzsteuer, Partner aber als inland hinterlegt "
                "(ig. Erwerb oder Reverse Charge?).",
            )

    # PARTNER_UNBEKANNT
    if partner is None:
        return unklar("PARTNER_UNBEKANNT", HINWEIS_PARTNER_UNBEKANNT)

    # KONTO_UNBEKANNT
    if not partner.konto:
        return unklar("KONTO_UNBEKANNT", f"Beim Partner „{partner.name or partner.uid}“ fehlt „konto“.")
    gruppen: dict[tuple[Decimal, str], Decimal] = defaultdict(lambda: NULL)
    if beleg.ist_xml:
        for p in beleg.positionen:
            gkonto = _gkonto(partner, p.text)
            if gkonto is None:
                return unklar(
                    "KONTO_UNBEKANNT",
                    f"Für die Position „{p.text[:60]}“ ergibt sich kein Sachkonto "
                    "(kein „gkonto“ beim Partner oder beim Stichwort).",
                )
            gruppen[(p.satz if p.satz is not None else NULL, gkonto)] += p.netto
    else:
        if not partner.gkonto:
            return unklar("KONTO_UNBEKANNT", f"Beim Partner „{partner.name or partner.uid}“ fehlt „gkonto“.")
        for satz, (netto, _) in je_satz.items():
            gruppen[(satz if satz is not None else NULL, partner.gkonto)] += netto

    zeilen = _bilde_zeilen(beleg, regeln, art, eigen, steuerfall, gruppen, je_satz)
    if isinstance(zeilen, str):
        return unklar("STEUERSATZ_UNBEKANNT", zeilen)

    name = partner.name or partei.name or ""
    text = bereinige(f"{name} {beleg.nummer}")[:40].strip()
    return Buchung(beleg, art, partner, zeilen, text, extbelegnr(beleg.nummer))


def _gkonto(partner: Partner, text: str) -> str | None:
    klein = text.lower()
    for sw in partner.stichworte:
        if sw.enthaelt.lower() in klein:
            return sw.gkonto
    return partner.gkonto


def _verteile(gesamt: Decimal, netti: list[Decimal], satz: Decimal) -> list[Decimal]:
    """Steuer je Zeile = Netto × Satz gerundet, die letzte Zeile erhält den Rest."""
    anteile = [runde(n * satz / 100) for n in netti[:-1]]
    return anteile + [gesamt - sum(anteile, NULL)]


class _FehlenderCode(Exception):
    pass


def _bilde_zeilen(beleg, regeln, art, eigen, steuerfall, gruppen, je_satz) -> list[Zeile] | str:
    """Buchungszeilen bilden; liefert einen Hinweistext, wenn ein Steuercode fehlt."""
    vorzeichen = -1 if art in ("ER", "AG") else 1  # Vorzeichen von betrag

    def code(fall: str) -> str:
        wert = regeln.steuercodes.get(fall)
        if wert is None:
            raise _FehlenderCode(fall)
        return wert

    zeilen: list[Zeile] = []
    try:
        if eigen:
            # ig. Erwerb / Reverse Charge: Steuer = Netto × eigenverbrauch_prozent
            satz = regeln.eigenverbrauch_prozent
            sc = code(steuerfall)
            nach_konto: dict[str, Decimal] = defaultdict(lambda: NULL)
            for (_, gkonto), netto in gruppen.items():
                nach_konto[gkonto] += netto
            konten = sorted(nach_konto)
            netti = [nach_konto[k] for k in konten]
            gesamt_netto = sum((s.netto for s in beleg.steuern), NULL)
            if netti:
                netti[-1] = gesamt_netto - sum(netti[:-1], NULL)
            steuern = _verteile(runde(gesamt_netto * satz / 100), netti, satz) if netti else []
            for gkonto, netto, steuer in zip(konten, netti, steuern):
                zeilen.append(_zeile(gkonto, sc, zahl_ohne_nullen(satz), netto, steuer, vorzeichen))
            return _ohne_nullzeilen(zeilen)

        for satz in sorted({s for s, _ in gruppen}, reverse=True):
            konten = sorted(k for s, k in gruppen if s == satz)
            netti = [gruppen[(satz, k)] for k in konten]
            netto_satz, steuer_satz = _zusammenfassung(je_satz, satz)
            # Die Summe der Zeilen soll genau die Zusammenfassung des Belegs ergeben.
            netti[-1] = netto_satz - sum(netti[:-1], NULL)
            steuern = _verteile(steuer_satz, netti, satz)
            if satz > 0:
                fall = "umsatzsteuer" if art in ("AR", "AG") else "vorsteuer"
            else:
                fall = "steuerfrei"
            sc = code(fall)
            for gkonto, netto, steuer in zip(konten, netti, steuern):
                zeilen.append(
                    _zeile(gkonto, sc, zahl_ohne_nullen(satz), netto + steuer, steuer, vorzeichen)
                )
        return _ohne_nullzeilen(zeilen)
    except _FehlenderCode as fehler:
        return f"In „steuercodes“ der Regeldatei fehlt der Schlüssel „{fehler.args[0]}“."


def _zusammenfassung(je_satz, satz: Decimal) -> tuple[Decimal, Decimal]:
    netto = steuer = NULL
    for s, (n, st) in je_satz.items():
        if (s if s is not None else NULL) == satz:
            netto += n
            steuer += st
    return netto, steuer


def _zeile(gkonto, steuercode, prozent, betrag, steuer, vorzeichen) -> Zeile:
    if steuercode == "":
        return Zeile(gkonto, "", "", vorzeichen * betrag, None)
    return Zeile(gkonto, prozent, steuercode, vorzeichen * betrag, -vorzeichen * steuer)


def _ohne_nullzeilen(zeilen: list[Zeile]) -> list[Zeile]:
    """Zeilen mit Betrag und Steuer 0 entfallen, sofern andere Zeilen bleiben."""
    rest = [z for z in zeilen if runde(z.betrag) != 0 or (z.steuer is not None and runde(z.steuer) != 0)]
    return rest or zeilen


def bereinige(text: str) -> str:
    """Texte für die Buchungsdatei: Trennzeichen und Umbrüche zu Leerzeichen, zusammenziehen."""
    text = re.sub(r'[;"\t\r\n\v\f]', " ", text)
    return re.sub(r" {2,}", " ", text).strip()
