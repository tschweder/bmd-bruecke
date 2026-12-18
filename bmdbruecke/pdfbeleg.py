"""Lesen von PDF-Belegen: ZUGFeRD-PDF (eingebettete XML) und Text-PDF."""

from __future__ import annotations

import io
import logging
import re
import unicodedata
import warnings
from datetime import date
from decimal import Decimal

from .modell import Beleg, NichtLesbar, Partei, Steuerzeile
from .xmlbeleg import parse_xml
from .zahlen import NULL, normalisiere_uid

logging.getLogger("pypdf").setLevel(logging.CRITICAL)

# Eingebettete Rechnungsdateien in der Reihenfolge, in der sie bevorzugt werden.
EINGEBETTET = ("factur-x.xml", "zugferd-invoice.xml", "xrechnung.xml")

_B = "A-Za-zÄÖÜäöüß"  # Buchstaben für Wortgrenzen

# ---------------------------------------------------------------- Bezeichner

NR_BEZ = re.compile(
    rf"(?<![{_B}])(rechnungsnummer|rechnung\s+nr\b\.?|rechnungs-nr\b\.?|belegnummer|gutschrift\s+nr\b\.?)(?![{_B}])",
    re.IGNORECASE,
)
DATUM_BEZ = [
    re.compile(rf"(?<![{_B}])rechnungsdatum(?![{_B}])", re.IGNORECASE),
    re.compile(rf"(?<![{_B}])belegdatum(?![{_B}])", re.IGNORECASE),
    re.compile(rf"(?<![{_B}\-])datum(?![{_B}])", re.IGNORECASE),
]
DATUM_WERT = re.compile(r"\s*:?\s*(\d{1,2})\.(\d{1,2})\.(\d{4})(?!\d)")
UID_BEZ = re.compile(
    rf"(?<![{_B}])(?:uid(?:-nr\b\.?|-nummer|\s+nr\b\.?)?|ust-?idnr\b\.?|ust-id\b\.?)(?![{_B}])\s*:?\s*",
    re.IGNORECASE,
)
NETTO_BEZ = re.compile(rf"(?<![{_B}])netto(?:betrag)?(?![{_B}])", re.IGNORECASE)
STEUER_BEZ = re.compile(
    rf"(?<![{_B}])(?:ust|mwst|umsatzsteuer)(?![{_B}])(?!\.?-)",
    re.IGNORECASE,
)
BRUTTO_BEZ = re.compile(
    rf"(?<![{_B}])(?:brutto|gesamtbetrag|rechnungsbetrag|zahlbetrag)(?![{_B}])",
    re.IGNORECASE,
)
_NUR_ZUSATZ = re.compile(
    r"(?:inkl\.?|inklusive|incl\.?|exkl\.?|exklusive|excl\.?|ohne)\s*(?:\d{1,2}(?:[.,]\d{1,2})?\s?%\s*)?$",
    re.IGNORECASE,
)
GUTSCHRIFT_ZEILE = re.compile(r"^(gutschrift|rechnungskorrektur)", re.IGNORECASE)

BETRAG = re.compile(r"(?<![\d.,])(-?)(\d{1,3}(?:\.\d{3})+|\d+),(\d{2})(?!\d)(?![.,]\d)(?!\s*%)")
SATZ = re.compile(r"(?<![\d.,])(\d{1,2}(?:[.,]\d{1,2})?)\s?%")

FREMDWAEHRUNG = re.compile(
    r"(?<![A-Za-z])(USD|CHF|GBP|JPY|CNY|CZK|HUF|PLN|SEK|NOK|DKK|HRK|RON|BGN|CAD|AUD|TRY|RUB|"
    r"INR|NZD|SGD|HKD|ZAR|BRL|MXN|ISK|RSD|BAM|UAH)(?![A-Za-z])|[$£¥₣₤₺₽₹₴]|(?<![A-Za-z])(Kč|zł|Ft)(?![A-Za-z])"
)

# Wörter, die nach einem Nummern-Bezeichner auf ein Tabellenlayout hindeuten (dann keine Nummer).
_KEINE_NUMMER = re.compile(
    rf"^(rechnungsdatum|datum|belegdatum|kundennummer|kunden-nr|lieferdatum|uid|seite)(?![{_B}])",
    re.IGNORECASE,
)

# ---------------------------------------------------------------- UID-Muster je Land

UID_MUSTER = {
    "AT": r"ATU\d{8}",
    "BE": r"BE[01]\d{9}",
    "BG": r"BG\d{9,10}",
    "CY": r"CY\d{8}[A-Z]",
    "CZ": r"CZ\d{8,10}",
    "DE": r"DE\d{9}",
    "DK": r"DK\d{8}",
    "EE": r"EE\d{9}",
    "EL": r"EL\d{9}",
    "ES": r"ES[A-Z0-9]\d{7}[A-Z0-9]",
    "FI": r"FI\d{8}",
    "FR": r"FR[A-HJ-NP-Z0-9]{2}\d{9}",
    "HR": r"HR\d{11}",
    "HU": r"HU\d{8}",
    "IE": r"IE\d[A-Z0-9+*]\d{5}[A-Z]{1,2}",
    "IT": r"IT\d{11}",
    "LT": r"LT(?:\d{9}|\d{12})",
    "LU": r"LU\d{8}",
    "LV": r"LV\d{11}",
    "MT": r"MT\d{8}",
    "NL": r"NL\d{9}B\d{2}",
    "PL": r"PL\d{10}",
    "PT": r"PT\d{9}",
    "RO": r"RO\d{2,10}",
    "SE": r"SE\d{12}",
    "SI": r"SI\d{8}",
    "SK": r"SK\d{10}",
    "XI": r"XI(?:\d{9}|\d{12})",
}
UID_VOLL = re.compile("|".join(f"(?:{m})" for m in UID_MUSTER.values()))
UID_GENERISCH = re.compile(r"[A-Z]{2}[0-9A-Z+*]{2,13}")
# Ohne Bezeichner: ATU-Nummern auch mit Leerzeichen, andere Länder nur zusammengeschrieben.
# Rumänische UIDs erst ab 6 Ziffern, damit IBAN-Gruppen wie „RO49“ nicht zählen.
UID_FREI = re.compile(
    r"(?<![A-Z0-9])(ATU(?: ?\d){8}|"
    + "|".join(f"(?:{m})" for k, m in UID_MUSTER.items() if k not in ("AT", "RO"))
    + r"|RO\d{6,10})(?![A-Z0-9])"
)


# ---------------------------------------------------------------- PDF öffnen


def lese_pdf(daten: bytes, datei: str, mandant_uid: str) -> Beleg:
    if b"%PDF-" not in daten[:1024]:
        raise NichtLesbar("Die Datei ist kein PDF.")
    try:
        from pypdf import PdfReader

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            leser = PdfReader(io.BytesIO(daten), strict=False)
            if leser.is_encrypted:
                try:
                    ok = leser.decrypt("")
                except Exception:
                    ok = 0
                if not ok:
                    raise NichtLesbar("Das PDF ist verschlüsselt.")
            eingebettet = _eingebettete_rechnung(leser)
            if eingebettet is None:
                text = "\n".join((seite.extract_text() or "") for seite in leser.pages)
    except NichtLesbar:
        raise
    except Exception:
        raise NichtLesbar("Das PDF ist beschädigt und kann nicht gelesen werden.") from None

    if eingebettet is not None:
        name, inhalt = eingebettet
        try:
            return parse_xml(inhalt, datei)
        except NichtLesbar as fehler:
            raise NichtLesbar(f"Eingebettete Rechnung {name}: {fehler}") from None
    if not text.strip():
        raise NichtLesbar("Das PDF enthält keinen Text (vermutlich ein Scan); bitte manuell erfassen.")
    return parse_text(text, datei, mandant_uid)


def _eingebettete_rechnung(leser) -> tuple[str, bytes] | None:
    gefunden: dict[str, bytes] = {}
    try:
        for name, inhalte in leser.attachments.items():
            kurz = str(name).replace("\\", "/").rsplit("/", 1)[-1].strip().lower()
            if kurz in EINGEBETTET and inhalte and kurz not in gefunden:
                gefunden[kurz] = inhalte[0]
    except Exception:
        pass
    if not gefunden:
        # Manche Erzeuger verweisen nur über /AF im Katalog auf die Datei.
        try:
            for spec in leser.trailer["/Root"].get("/AF", []) or []:
                spec = spec.get_object()
                name = str(spec.get("/UF") or spec.get("/F") or "").strip().lower()
                if name in EINGEBETTET and name not in gefunden:
                    ef = spec["/EF"].get_object()
                    strom = (ef.get("/F") or ef.get("/UF")).get_object()
                    gefunden[name] = strom.get_data()
        except Exception:
            pass
    for name in EINGEBETTET:
        if name in gefunden:
            return name, gefunden[name]
    return None


# ---------------------------------------------------------------- Text auswerten


def _zeilen(text: str) -> list[str]:
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return [re.sub(r"[^\S\n]+", " ", z).strip() for z in text.split("\n")]


def _betrag(m: re.Match) -> Decimal:
    wert = Decimal(m.group(2).replace(".", "") + "." + m.group(3))
    return -wert if m.group(1) else wert


def _satz_wert(text: str) -> Decimal | None:
    m = SATZ.search(text)
    return Decimal(m.group(1).replace(",", ".")) if m else None


def parse_text(text: str, datei: str, mandant_uid: str) -> Beleg:
    zeilen = _zeilen(text)
    beleg = Beleg(datei=datei, quelle="textpdf", waehrung="EUR")
    beleg.gutschrift = any(GUTSCHRIFT_ZEILE.match(z) for z in zeilen)
    beleg.nummer = _finde_nummer(zeilen)
    beleg.datum = _finde_datum(zeilen)
    name = next((z for z in zeilen if z), None)
    beleg.aussteller = Partei(name=name, uid=_finde_partner_uid(zeilen, mandant_uid))
    _lese_betraege(zeilen, beleg)
    return beleg


def _finde_nummer(zeilen: list[str]) -> str | None:
    kandidaten = []  # (Rang, Zeile, Spalte, Nummer)
    for nr, zeile in enumerate(zeilen):
        for m in NR_BEZ.finditer(zeile):
            rest = zeile[m.end():]
            rest = re.sub(r"^\s*:?\s*", "", rest)
            if not rest:
                continue
            wort = rest.split(" ", 1)[0].rstrip(",;:")
            # Rechnungsnummern enthalten Ziffern; so wird aus „… die Rechnungsnummer an.“ keine Nummer.
            if not re.search(r"\d", wort) or _KEINE_NUMMER.match(wort):
                continue
            rang = 0 if not zeile[: m.start()].strip() else 1
            kandidaten.append((rang, nr, m.start(), wort))
    return min(kandidaten)[3] if kandidaten else None


def _finde_datum(zeilen: list[str]) -> date | None:
    for bezeichner in DATUM_BEZ:
        for zeile in zeilen:
            for m in bezeichner.finditer(zeile):
                w = DATUM_WERT.match(zeile, m.end())
                if not w:
                    continue
                try:
                    return date(int(w.group(3)), int(w.group(2)), int(w.group(1)))
                except ValueError:
                    return None  # Datum steht da, ist aber ungültig
    return None


def _uid_nach_bezeichner(rest: str) -> str | None:
    teile = rest.split(" ")[:4]
    for anzahl in range(1, len(teile) + 1):
        kandidat = "".join(teile[:anzahl]).upper()
        if UID_VOLL.fullmatch(kandidat):
            return kandidat
    erstes = teile[0].upper().rstrip(",;.") if teile else ""
    if UID_GENERISCH.fullmatch(erstes) and re.search(r"\d", erstes):
        return erstes
    return None


def _finde_partner_uid(zeilen: list[str], mandant_uid: str) -> str | None:
    funde = []  # (Zeile, Spalte, UID)
    for nr, zeile in enumerate(zeilen):
        for m in UID_BEZ.finditer(zeile):
            uid = _uid_nach_bezeichner(zeile[m.end():])
            if uid:
                funde.append((nr, m.end(), uid))
        for m in UID_FREI.finditer(zeile):
            funde.append((nr, m.start(), m.group(1)))
    for _, _, uid in sorted(funde):
        uid = normalisiere_uid(uid)
        if uid and uid != mandant_uid:
            return uid
    return None


def _segmente(zeile: str) -> list[tuple[str, str]]:
    """Zerlegt eine Zeile in (Art, Text nach dem Bezeichner bis zum nächsten Bezeichner)."""
    treffer = []
    for art, muster in (("netto", NETTO_BEZ), ("steuer", STEUER_BEZ), ("brutto", BRUTTO_BEZ)):
        for m in muster.finditer(zeile):
            # „inkl. USt“, „ohne MwSt“ beschreiben einen anderen Betrag, keine Steuerzeile.
            if art == "steuer" and _NUR_ZUSATZ.search(zeile[: m.start()]):
                continue
            treffer.append((m.start(), m.end(), art))
    treffer.sort()
    segmente = []
    for i, (_, ende, art) in enumerate(treffer):
        bis = treffer[i + 1][0] if i + 1 < len(treffer) else len(zeile)
        segmente.append((art, zeile[ende:bis]))
    return segmente


def _lese_betraege(zeilen: list[str], beleg: Beleg) -> None:
    kombi: list[tuple[Decimal | None, Decimal, Decimal]] = []
    netti: list[tuple[Decimal | None, Decimal]] = []
    steuern: list[tuple[Decimal | None, Decimal]] = []
    brutti: list[Decimal] = []
    unklar: list[str] = []

    for zeile in zeilen:
        segmente = _segmente(zeile)
        if not segmente:
            continue
        fremd = FREMDWAEHRUNG.search(zeile)
        if fremd:
            beleg.waehrung = fremd.group(0)
        zeilensatz = _satz_wert(zeile)
        arten = {art for art, _ in segmente}
        netto_seg = next((s for a, s in segmente if a == "netto" and BETRAG.search(s)), None)
        steuer_seg = next((s for a, s in segmente if a == "steuer" and BETRAG.search(s)), None)

        if netto_seg is not None and steuer_seg is not None:
            netto = _betrag(BETRAG.search(netto_seg))
            steuer = _betrag(list(BETRAG.finditer(steuer_seg))[-1])
            satz = _satz_wert(steuer_seg)
            if satz is None:
                satz = zeilensatz
            kombi.append((satz, netto, steuer))
        elif netto_seg is not None:
            netti.append((_satz_wert(netto_seg), _betrag(BETRAG.search(netto_seg))))
        elif steuer_seg is not None:
            satz = _satz_wert(steuer_seg)
            if satz is None:
                satz = zeilensatz
            steuern.append((satz, _betrag(list(BETRAG.finditer(steuer_seg))[-1])))
        if "brutto" in arten:
            for art, seg in segmente:
                if art == "brutto":
                    m = BETRAG.search(seg)
                    if m:
                        brutti.append(_betrag(m))

    netti = list(dict.fromkeys(netti))
    steuern = list(dict.fromkeys(steuern))
    eintraege: list[tuple[Decimal | None, Decimal, Decimal]] = []
    if kombi:
        eintraege = list(dict.fromkeys(kombi))
    elif not steuern:
        if len(netti) == 1:
            satz, netto = netti[0]
            eintraege = [(satz if satz is not None else NULL, netto, NULL)]
        elif len(netti) > 1:
            unklar.append("mehrere verschiedene Nettobeträge ohne Steuerzeile")
    elif len(steuern) == 1:
        satz, steuer = steuern[0]
        passend = [n for n in netti if n[0] is None or n[0] == satz]
        if len(netti) == 1 and len(passend) == 1:
            eintraege = [(satz, passend[0][1], steuer)]
        elif not netti:
            unklar.append("kein Nettobetrag gefunden")
        else:
            unklar.append("Nettobetrag passt nicht eindeutig zur Steuerzeile")
    else:
        satz_netti = {s: n for s, n in netti}
        satz_steuern = [s for s, _ in steuern]
        if (
            all(s is not None for s, _ in netti)
            and len(satz_netti) == len(netti)
            and len(set(satz_steuern)) == len(steuern)
            and set(satz_netti) == set(satz_steuern)
        ):
            eintraege = [(s, satz_netti[s], st) for s, st in steuern]
        elif len(netti) == len(steuern) and all(s is None for s, _ in netti):
            eintraege = [(s, n, st) for (_, n), (s, st) in zip(netti, steuern)]
        else:
            unklar.append("Netto- und Steuerbeträge je Steuersatz nicht eindeutig zuzuordnen")

    beleg.steuern = [Steuerzeile(satz=s, netto=n, steuer=st) for s, n, st in eintraege]
    if len(set(brutti)) > 1:
        werte = ", ".join(sorted({f"{b:.2f}".replace(".", ",") for b in brutti}))
        unklar.append(f"mehrere verschiedene Gesamtbeträge ({werte})")
    if brutti:
        beleg.brutto = brutti[0]
    if unklar:
        beleg.betraege_unklar = "; ".join(unklar)
