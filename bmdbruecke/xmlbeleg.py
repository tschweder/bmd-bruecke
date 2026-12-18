"""Lesen von ebInterface 5.0/6.1 und ZUGFeRD/Factur-X (CII)."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import date
from decimal import Decimal

from .modell import Beleg, NichtLesbar, Partei, Position, Steuerzeile
from .zahlen import NULL, normalisiere_uid, xml_zahl

NS_EBI = {
    "http://www.ebinterface.at/schema/6p1/": "ebInterface 6.1",
    "http://www.ebinterface.at/schema/5p0/": "ebInterface 5.0",
}
NS_CII = "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100"

# CII-Steuerkategorien, bei denen ein fehlender Satz 0 % bedeutet.
CII_NULLKATEGORIEN = {"E", "AE", "K", "G", "O", "Z"}


def _lokal(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _namensraum(tag: str) -> str:
    return tag[1:].split("}", 1)[0] if isinstance(tag, str) and tag.startswith("{") else ""


def _kinder(el: ET.Element | None, name: str) -> list[ET.Element]:
    if el is None:
        return []
    return [k for k in el if _lokal(k.tag) == name]


def _finde(el: ET.Element | None, pfad: str) -> ET.Element | None:
    for teil in pfad.split("/"):
        treffer = _kinder(el, teil)
        if not treffer:
            return None
        el = treffer[0]
    return el


def _finde_alle(el: ET.Element | None, pfad: str) -> list[ET.Element]:
    teile = pfad.split("/")
    aktuelle = [el] if el is not None else []
    for teil in teile:
        aktuelle = [k for e in aktuelle for k in _kinder(e, teil)]
    return aktuelle


def _text(el: ET.Element | None, pfad: str | None = None) -> str | None:
    """Text eines Elements, Ränder abgeschnitten; leer gilt als fehlend."""
    if pfad is not None:
        el = _finde(el, pfad)
    if el is None or el.text is None:
        return None
    text = el.text.strip()
    return text or None


def _betrag(el: ET.Element | None, pfad: str, was: str) -> Decimal:
    """Pflicht-Betrag in Steuer/Positionen: fehlend = 0, ungültig = nicht lesbar."""
    roh = _text(el, pfad)
    if roh is None:
        return NULL
    wert = xml_zahl(roh)
    if wert is None:
        raise NichtLesbar(f"Ungültige Zahl „{roh}“ bei {was}.")
    return wert


def _satz(roh: str | None, was: str) -> Decimal | None:
    if roh is None:
        return None
    wert = xml_zahl(roh)
    if wert is None:
        raise NichtLesbar(f"Ungültiger Steuersatz „{roh}“ bei {was}.")
    return wert


def _iso_datum(roh: str | None) -> date | None:
    if roh is None:
        return None
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})(Z|[+-]\d{2}:\d{2})?$", roh)
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def _cii_datum(el: ET.Element | None) -> date | None:
    if el is None:
        return None
    roh = _text(el)
    fmt = (el.get("format") or "102").strip()
    if roh is None or fmt != "102" or not re.match(r"^\d{8}$", roh):
        return None
    try:
        return date(int(roh[:4]), int(roh[4:6]), int(roh[6:8]))
    except ValueError:
        return None


def parse_xml(daten: bytes, datei: str) -> Beleg:
    """XML-Beleg lesen; wirft NichtLesbar bei kaputtem oder unbekanntem XML."""
    if not daten.strip():
        raise NichtLesbar("Die Datei ist leer.")
    if b"<!ENTITY" in daten:
        raise NichtLesbar("XML mit Entity-Deklarationen wird aus Sicherheitsgründen nicht gelesen.")
    try:
        wurzel = ET.fromstring(daten)
    except ET.ParseError as fehler:
        raise NichtLesbar(f"Kein gültiges XML ({fehler}).") from None
    except Exception:  # z. B. Kodierungsfehler
        raise NichtLesbar("Kein gültiges XML.") from None
    ns, name = _namensraum(wurzel.tag), _lokal(wurzel.tag)
    if name == "Invoice" and ns in NS_EBI:
        return _parse_ebinterface(wurzel, datei)
    if name == "CrossIndustryInvoice" and ns == NS_CII:
        return _parse_cii(wurzel, datei)
    beschreibung = f"{{{ns}}}{name}" if ns else name
    raise NichtLesbar(
        f"Unbekanntes XML-Format (Wurzelelement {beschreibung}); "
        "unterstützt sind ebInterface 5.0/6.1 und ZUGFeRD/Factur-X (CII)."
    )


# --------------------------------------------------------------------------- ebInterface


def _ebi_partei(el: ET.Element | None) -> Partei:
    return Partei(
        name=_text(el, "Address/Name"),
        uid=normalisiere_uid(_text(el, "VATIdentificationNumber")),
    )


def _parse_ebinterface(wurzel: ET.Element, datei: str) -> Beleg:
    art = (wurzel.get("DocumentType") or "").strip()
    if art in ("", "Invoice"):
        gutschrift = False
    elif art == "CreditMemo":
        gutschrift = True
    else:
        raise NichtLesbar(
            f"ebInterface-Belegart „{art}“ wird nicht automatisch gebucht "
            "(nur Invoice und CreditMemo)."
        )
    beleg = Beleg(datei=datei, quelle="ebinterface", gutschrift=gutschrift)
    beleg.nummer = _text(wurzel, "InvoiceNumber")
    beleg.datum = _iso_datum(_text(wurzel, "InvoiceDate"))
    beleg.waehrung = (wurzel.get("InvoiceCurrency") or "").strip() or None
    beleg.aussteller = _ebi_partei(_finde(wurzel, "Biller"))
    beleg.empfaenger = _ebi_partei(_finde(wurzel, "InvoiceRecipient"))
    beleg.brutto = xml_zahl(_text(wurzel, "TotalGrossAmount"))

    for item in _finde_alle(wurzel, "Tax/TaxItem"):
        beleg.steuern.append(
            Steuerzeile(
                satz=_satz(_text(item, "TaxPercent"), "Steuerzusammenfassung"),
                netto=_betrag(item, "TaxableAmount", "Steuerzusammenfassung"),
                steuer=_betrag(item, "TaxAmount", "Steuerzusammenfassung"),
            )
        )

    beleg.positionen = []
    for pos in _finde_alle(wurzel, "Details/ItemList/ListLineItem"):
        texte = [_text(d) for d in _kinder(pos, "Description")]
        text = " ".join(t for t in texte if t)
        if _finde(pos, "LineItemAmount") is not None:
            netto = _betrag(pos, "LineItemAmount", "Position")
        else:
            netto = _betrag(pos, "TaxItem/TaxableAmount", "Position")
        saetze = {
            _satz(_text(t, "TaxPercent"), "Position") for t in _kinder(pos, "TaxItem")
        }
        satz = saetze.pop() if len(saetze) == 1 else None
        beleg.positionen.append(Position(text=text, netto=netto, satz=satz))

    rabatt = _finde(wurzel, "PaymentConditions/Discount")
    if rabatt is not None:
        prozent = xml_zahl(_text(rabatt, "Percentage"))
        bis = _iso_datum(_text(rabatt, "PaymentDate"))
        if prozent is not None and prozent > 0 and bis is not None and beleg.datum is not None:
            tage = (bis - beleg.datum).days
            if tage >= 0:
                beleg.skonto_pz, beleg.skonto_tage = prozent, tage
    return beleg


# --------------------------------------------------------------------------- CII


def _cii_partei(el: ET.Element | None) -> Partei:
    uid = None
    for reg in _finde_alle(el, "SpecifiedTaxRegistration/ID"):
        if (reg.get("schemeID") or "").strip().upper() == "VA":
            uid = normalisiere_uid(_text(reg))
            if uid:
                break
    return Partei(name=_text(el, "Name"), uid=uid)


def _cii_satz(steuer: ET.Element | None, was: str) -> Decimal | None:
    satz = _satz(_text(steuer, "RateApplicablePercent"), was)
    if satz is None and (_text(steuer, "CategoryCode") or "").upper() in CII_NULLKATEGORIEN:
        satz = NULL
    return satz


def _parse_cii(wurzel: ET.Element, datei: str) -> Beleg:
    dok = _finde(wurzel, "ExchangedDocument")
    typ = _text(dok, "TypeCode")
    if typ == "380":
        gutschrift = False
    elif typ == "381":
        gutschrift = True
    else:
        raise NichtLesbar(
            f"CII-Belegart (TypeCode) „{typ or ''}“ wird nicht automatisch gebucht "
            "(nur 380 Rechnung und 381 Gutschrift)."
        )
    beleg = Beleg(datei=datei, quelle="cii", gutschrift=gutschrift)
    beleg.nummer = _text(dok, "ID")
    beleg.datum = _cii_datum(_finde(dok, "IssueDateTime/DateTimeString"))

    handel = _finde(wurzel, "SupplyChainTradeTransaction")
    vereinbarung = _finde(handel, "ApplicableHeaderTradeAgreement")
    beleg.aussteller = _cii_partei(_finde(vereinbarung, "SellerTradeParty"))
    beleg.empfaenger = _cii_partei(_finde(vereinbarung, "BuyerTradeParty"))

    abrechnung = _finde(handel, "ApplicableHeaderTradeSettlement")
    beleg.waehrung = _text(abrechnung, "InvoiceCurrencyCode")
    beleg.brutto = xml_zahl(
        _text(abrechnung, "SpecifiedTradeSettlementHeaderMonetarySummation/GrandTotalAmount")
    )
    for steuer in _kinder(abrechnung, "ApplicableTradeTax"):
        beleg.steuern.append(
            Steuerzeile(
                satz=_cii_satz(steuer, "Steuerzusammenfassung"),
                netto=_betrag(steuer, "BasisAmount", "Steuerzusammenfassung"),
                steuer=_betrag(steuer, "CalculatedAmount", "Steuerzusammenfassung"),
            )
        )

    beleg.positionen = []
    for pos in _kinder(handel, "IncludedSupplyChainTradeLineItem"):
        abr = _finde(pos, "SpecifiedLineTradeSettlement")
        beleg.positionen.append(
            Position(
                text=_text(pos, "SpecifiedTradeProduct/Name") or "",
                netto=_betrag(
                    abr, "SpecifiedTradeSettlementLineMonetarySummation/LineTotalAmount", "Position"
                ),
                satz=_cii_satz(_finde(abr, "ApplicableTradeTax"), "Position"),
            )
        )

    for bedingung in _finde_alle(abrechnung, "SpecifiedTradePaymentTerms/ApplicableTradePaymentDiscountTerms"):
        prozent = xml_zahl(_text(bedingung, "CalculationPercent"))
        frist_el = _finde(bedingung, "BasisPeriodMeasure")
        frist = xml_zahl(_text(frist_el))
        einheit = ((frist_el.get("unitCode") if frist_el is not None else None) or "DAY").strip().upper()
        if prozent is None or prozent <= 0 or frist is None or frist < 0:
            continue
        if einheit == "WEE":
            frist *= 7
        elif einheit != "DAY":
            continue
        if frist != frist.to_integral_value():
            continue
        beleg.skonto_pz, beleg.skonto_tage = prozent, int(frist)
        break
    return beleg
