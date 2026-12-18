"""PDF-Belege: ZUGFeRD-PDF und Text-PDF."""

import pytest

from belegbau import cii, ebinterface
from pdfbau import baue_pdf, rechnung_pdf


def _grund(lauf, name, daten):
    lauf.beleg(name, daten)
    assert lauf.run() == 0
    assert lauf.zeilen == []
    return lauf.unklar[name]


def _eine_zeile(lauf, daten):
    lauf.beleg("a.pdf", daten)
    assert lauf.run() == 0
    assert lauf.unklar == {}
    return lauf.zeilen


# ------------------------------------------------------------------ ZUGFeRD


@pytest.mark.parametrize("name", ["factur-x.xml", "zugferd-invoice.xml", "ZUGFeRD-invoice.xml", "xrechnung.xml"])
def test_zugferd_pdf_nutzt_eingebettete_xml(lauf, name):
    xml = cii(nummer="ZF-1", positionen=[("Arbeitszeit", "50.00", 20), ("Kabel", "50.00", 20)])
    pdf = baue_pdf(["Ganz anderer Text", "UID: ATU34567810", "Rechnungsnummer: FALSCH"], anhang=(name, xml))
    zeilen = _eine_zeile(lauf, pdf)
    assert [(z["konto"], z["gkonto"], z["extbelegnr"]) for z in zeilen] == [
        ("33002", "7200", "ZF-1"), ("33002", "7210", "ZF-1")]


def test_zugferd_pdf_mit_ebinterface(lauf):
    zeilen = _eine_zeile(lauf, baue_pdf(["Rechnung"], anhang=("factur-x.xml", ebinterface())))
    assert zeilen[0]["konto"] == "33001"


def test_zugferd_pdf_mit_kaputter_xml_ist_nicht_lesbar(lauf):
    # Der Text wäre lesbar, aber die eingebettete XML gilt.
    pdf = baue_pdf(["Testlieferant", "UID: ATU34567810", "Rechnungsnummer: T-1", "Rechnungsdatum: 01.12.2026",
                    "Nettobetrag 10,00", "USt 20 % 2,00", "Gesamtbetrag 12,00"], anhang=("factur-x.xml", b"<kaputt"))
    assert _grund(lauf, "x.pdf", pdf) == "NICHT_LESBAR"


def test_anderer_anhang_wird_als_text_pdf_gelesen(lauf):
    pdf = baue_pdf(
        ["Reinigung", "UID: ATU34567810", "Rechnungsnummer: T-1", "Rechnungsdatum: 01.12.2026",
         "Nettobetrag 10,00", "USt 20 % 2,00", "Gesamtbetrag 12,00"],
        anhang=("lieferschein.xml", b"<x/>"),
    )
    assert _eine_zeile(lauf, pdf)[0]["betrag"] == "-12,00"


# ------------------------------------------------------------------ Text-PDF lesen


def test_text_pdf_standard(lauf):
    z = _eine_zeile(lauf, rechnung_pdf())[0]
    assert (z["konto"], z["gkonto"], z["belegdatum"], z["prozent"], z["steuercode"], z["betrag"], z["steuer"],
            z["text"], z["extbelegnr"], z["skontopz"]) == \
        ("33003", "7300", "10.11.2026", "20", "2", "-120,00", "20,00", "Reinigung Blitzblank GmbH T-1", "T-1", "")


@pytest.mark.parametrize(
    "nummer, datum, erwartet",
    [
        ("Rechnung Nr. 2026/17", "Datum: 01.12.2026", ("2026/17", "01.12.2026")),
        ("RECHNUNGS-NR.: RN-55", "Belegdatum 01.12.2026", ("RN-55", "01.12.2026")),
        ("belegnummer X99", "rechnungsdatum 3.2.2026", ("X99", "03.02.2026")),
        ("Rechnungsnummer AB-1 Kundennummer 5", "Lieferdatum 01.01.2026 Datum 02.01.2026", ("AB-1", "02.01.2026")),
    ],
)
def test_text_pdf_bezeichner(lauf, nummer, datum, erwartet):
    z = _eine_zeile(lauf, rechnung_pdf(nummer=nummer, datum=datum))[0]
    assert (z["extbelegnr"], z["belegdatum"]) == erwartet


def test_text_pdf_wert_in_eigener_spalte(lauf):
    pdf = rechnung_pdf(nummer=None, datum=None, extra=[
        [(50, "Rechnungsnummer:"), (200, "SP-1")], [(50, "Rechnungsdatum:"), (200, "05.12.2026")]])
    z = _eine_zeile(lauf, pdf)[0]
    assert (z["extbelegnr"], z["belegdatum"]) == ("SP-1", "05.12.2026")


@pytest.mark.parametrize("titel, nummer", [("GUTSCHRIFT", "Gutschrift Nr. GS-9"),
                                           ("Rechnungskorrektur", "Belegnummer: K-1")])
def test_text_pdf_gutschrift(lauf, titel, nummer):
    z = _eine_zeile(lauf, rechnung_pdf(titel=titel, nummer=nummer))[0]
    assert (z["buchsymbol"], z["betrag"], z["steuer"]) == ("EG", "120,00", "-20,00")


def test_text_pdf_mehrere_steuersaetze(lauf):
    pdf = rechnung_pdf(betraege=["Netto 1.000,00 € USt 20 % 200,00 €", "Netto 50,00 EUR MwSt 10% 5,00 EUR",
                                 "Rechnungsbetrag: EUR 1.255,00"])
    zeilen = _eine_zeile(lauf, pdf)
    assert [(z["prozent"], z["betrag"], z["steuer"]) for z in zeilen] == [
        ("20", "-1200,00", "200,00"), ("10", "-55,00", "5,00")]


def test_text_pdf_uid_mit_leerzeichen_und_mandant_zuerst(lauf):
    pdf = rechnung_pdf(kopf="Reinigung", uid=None, extra=["UID-Nr.: ATU 3456 7810"])
    assert _eine_zeile(lauf, pdf)[0]["konto"] == "33003"


def test_text_pdf_ohne_steuer_von_inlaendischem_kleinunternehmer(lauf, regeln):
    pdf = rechnung_pdf(betraege=["Nettobetrag 80,00 €", "Gesamtbetrag 80,00 €"])
    z = _eine_zeile(lauf, pdf)[0]
    assert (z["prozent"], z["steuercode"], z["betrag"], z["steuer"]) == ("", "", "-80,00", "")


def test_text_pdf_ig_erwerb(lauf):
    pdf = rechnung_pdf(uid="USt-IdNr.: DE811111111",
                       betraege=["Nettobetrag 1.000,00 €", "USt 0 % 0,00 €", "Gesamtbetrag 1.000,00 €"])
    z = _eine_zeile(lauf, pdf)[0]
    assert (z["konto"], z["gkonto"], z["prozent"], z["steuercode"], z["betrag"], z["steuer"]) == \
        ("33010", "5100", "20", "9", "-1000,00", "200,00")


# ------------------------------------------------------------------ Text-PDF unklar


def test_pdf_ohne_text(lauf):
    assert _grund(lauf, "scan.pdf", baue_pdf([])) == "NICHT_LESBAR"


@pytest.mark.parametrize("daten", [b"", b"%PDF-1.4\n kaputt", rechnung_pdf()[:300], b"Hallo"])
def test_kaputtes_pdf(lauf, daten):
    assert _grund(lauf, "x.pdf", daten) == "NICHT_LESBAR"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"uid": None},
        {"nummer": None},
        {"datum": None},
        {"datum": "Rechnungsdatum: 31.02.2026"},
        {"betraege": ["Nettobetrag 100,00 €", "USt 20 % 20,00 €"]},
        {"nummer": "Rechnungsnummer:"},
    ],
)
def test_text_pdf_pflichtfeld_fehlt(lauf, kwargs):
    assert _grund(lauf, "x.pdf", rechnung_pdf(**kwargs)) == "PFLICHTFELD_FEHLT"


def test_text_pdf_nur_mandanten_uid(lauf):
    pdf = rechnung_pdf(uid="UID: ATU12345678")
    assert _grund(lauf, "x.pdf", pdf) == "PFLICHTFELD_FEHLT"


def test_text_pdf_fremdwaehrung(lauf):
    pdf = rechnung_pdf(betraege=["Nettobetrag CHF 100,00", "USt 20 % CHF 20,00", "Gesamtbetrag CHF 120,00"])
    assert _grund(lauf, "x.pdf", pdf) == "WAEHRUNG"


@pytest.mark.parametrize(
    "betraege",
    [
        ["Nettobetrag 100,00 €", "USt 20 % 20,00 €", "Gesamtbetrag 121,00 €"],
        ["Nettobetrag 100,00 €", "USt 20 % 19,00 €", "Gesamtbetrag 119,00 €"],
        ["Gesamtbetrag 120,00 €"],
        ["Nettobetrag 100,00 €", "USt 20 % 20,00 €", "Gesamtbetrag 120,00 €", "Zahlbetrag 60,00 €"],
        ["Nettobetrag 150,00 €", "USt 20 % 20,00 €", "USt 10 % 5,00 €", "Gesamtbetrag 175,00 €"],
    ],
    ids=["brutto", "steuer", "nur-brutto", "zwei-gesamtbetraege", "netto-nicht-zuordenbar"],
)
def test_text_pdf_summe_stimmt_nicht(lauf, betraege):
    assert _grund(lauf, "x.pdf", rechnung_pdf(betraege=betraege)) == "SUMME_STIMMT_NICHT"


def test_text_pdf_auslaendischer_inlandspartner_ohne_steuer(lauf):
    pdf = rechnung_pdf(uid="DE822222222", betraege=["Nettobetrag 100,00 €", "Gesamtbetrag 100,00 €"])
    assert _grund(lauf, "x.pdf", pdf) == "STEUERSATZ_UNBEKANNT"


def test_text_pdf_unbekannter_steuersatz(lauf):
    pdf = rechnung_pdf(betraege=["Nettobetrag 100,00 €", "MwSt 19 % 19,00 €", "Gesamtbetrag 119,00 €"])
    assert _grund(lauf, "x.pdf", pdf) == "STEUERSATZ_UNBEKANNT"


def test_text_pdf_partner_unbekannt(lauf):
    assert _grund(lauf, "x.pdf", rechnung_pdf(uid="UID: ATU13131313")) == "PARTNER_UNBEKANNT"


def test_text_pdf_partner_ohne_gkonto(lauf):
    assert _grund(lauf, "x.pdf", rechnung_pdf(uid="ATU66666666")) == "KONTO_UNBEKANNT"


def test_text_pdf_rechnungsnummer_im_fliesstext_zaehlt_nicht(lauf):
    pdf = rechnung_pdf(nummer=None, extra=["Bitte geben Sie bei Zahlung die Rechnungsnummer an."])
    assert _grund(lauf, "x.pdf", pdf) == "PFLICHTFELD_FEHLT"


def test_text_pdf_bezeichner_am_zeilenanfang_hat_vorrang(lauf):
    pdf = rechnung_pdf(nummer="Belegnummer: K-77", titel="Rechnungskorrektur zu Rechnung Nr. 2026-100")
    z = _eine_zeile(lauf, pdf)[0]
    assert (z["extbelegnr"], z["buchsymbol"]) == ("K-77", "EG")


def test_text_pdf_nicht_gelistete_bezeichner_werden_nicht_erkannt(lauf):
    pdf = rechnung_pdf(betraege=["Nettobetrag 100,00 €", "USt 20 % 20,00 €", "Summe 120,00 €"])
    assert _grund(lauf, "x.pdf", pdf) == "PFLICHTFELD_FEHLT"


def test_text_pdf_inkl_ust_ist_keine_steuerzeile(lauf):
    pdf = rechnung_pdf(betraege=["Nettobetrag 100,00 €", "zzgl. 20 % USt 20,00 €", "Gesamtbetrag inkl. USt 120,00 €"])
    z = _eine_zeile(lauf, pdf)[0]
    assert (z["betrag"], z["steuer"]) == ("-120,00", "20,00")
