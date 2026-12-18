"""XML-Belege (ebInterface, CII): Buchungszeilen und Gründe für unklare Belege."""

import pytest

from belegbau import MANDANT, cii, ebinterface
from pdfbau import baue_pdf

GRUBER = ("Elektro Gruber e.U.", "ATU23456781")
SCHMIDT = ("Maschinen Schmidt GmbH", "DE 811 111 111")
HUBER = ("Bau Huber GmbH", "ATU99999999")
MUELLER = ("Software Müller GmbH", "DE822222222")
SEEWIRT = ("Gasthof Seewirt KG", "ATU45678102")


def _grund(lauf, name, daten, regeln=None):
    lauf.beleg(name, daten)
    assert lauf.run(regeln) == 0
    assert lauf.zeilen == [], "unklarer Beleg darf nicht gebucht werden"
    return lauf.unklar[name]


# ------------------------------------------------------------------ Erkennen


def test_ebinterface_50_wird_gelesen(lauf):
    lauf.beleg("a.xml", ebinterface(version="5p0"))
    assert lauf.run() == 0
    assert lauf.zeilen[0]["betrag"] == "-120,00"


@pytest.mark.parametrize(
    "daten",
    [
        ebinterface(version="6p0"),
        b"<?xml version='1.0'?><Invoice xmlns='urn:oasis:names:specification:ubl:schema:xsd:Invoice-2'/>",
        b"<Invoice><InvoiceNumber>1</InvoiceNumber></Invoice>",
        b"<?xml version='1.0'?><rsm:CrossIndustryInvoice xmlns:rsm='urn:falsch'/>",
        ebinterface()[:200],
        b"",
        b"\x00\x01\x02 kein xml",
        ebinterface(art="FinalSettlement"),
        cii(typ="384"),
        cii(typ=""),
    ],
    ids=["ebi60", "ubl", "ohne-ns", "cii-falscher-ns", "abgeschnitten", "leer", "binaer",
         "schlussrechnung", "cii-384", "cii-ohne-typ"],
)
def test_nicht_lesbar(lauf, daten):
    assert _grund(lauf, "x.xml", daten) == "NICHT_LESBAR"


def test_pdf_endung_aber_xml_inhalt_ist_nicht_lesbar(lauf):
    assert _grund(lauf, "x.pdf", ebinterface()) == "NICHT_LESBAR"


def test_documenttype_fehlt_ist_rechnung(lauf):
    lauf.beleg("a.xml", ebinterface(art=None))
    assert lauf.run() == 0
    assert lauf.zeilen[0]["buchsymbol"] == "ER"


# ------------------------------------------------------------------ Pflichtfelder, Währung, Summen


@pytest.mark.parametrize(
    "daten",
    [
        ebinterface(nummer=""),
        ebinterface(datum=""),
        ebinterface(datum="2026-02-30"),
        ebinterface(brutto=""),
        ebinterface(aussteller=("", "")),
        ebinterface(aussteller=(" ", "00000000")),
        ebinterface(nummer="§§§"),
        cii(nummer=None),
        cii(datum="2026-11-05"),
        cii(aussteller=(None, None)),
    ],
)
def test_pflichtfeld_fehlt(lauf, daten):
    assert _grund(lauf, "x.xml", daten) == "PFLICHTFELD_FEHLT"


@pytest.mark.parametrize("daten", [ebinterface(waehrung="USD"), ebinterface(waehrung=None), cii(waehrung="CHF"),
                                   cii(waehrung=None), ebinterface(waehrung="eur")])
def test_waehrung(lauf, daten):
    assert _grund(lauf, "x.xml", daten) == "WAEHRUNG"


def test_pflichtfeld_geht_vor_waehrung(lauf):
    assert _grund(lauf, "x.xml", ebinterface(nummer="", waehrung="USD")) == "PFLICHTFELD_FEHLT"


@pytest.mark.parametrize(
    "daten",
    [
        ebinterface(brutto="120.02"),
        ebinterface(steuern=[(20, "100.00", "20.02")], brutto="120.02"),
        ebinterface(positionen=[("A", "100.00", 20)], steuern=[(20, "100.02", "20.00")], brutto="120.02"),
        ebinterface(positionen=[("A", "100.00", 20), ("B", "10.00", 10)], steuern=[(20, "110.00", "22.00")]),
        ebinterface(steuern=[], brutto="120.00"),
        cii(brutto="99.00"),
        ebinterface(art="CreditMemo", positionen=[("A", "-100.00", 20)]),
    ],
    ids=["brutto", "steuer", "positionen", "position-anderer-satz", "ohne-steuer", "cii", "negativ"],
)
def test_summe_stimmt_nicht(lauf, daten):
    assert _grund(lauf, "x.xml", daten) == "SUMME_STIMMT_NICHT"


def test_abweichung_von_einem_cent_ist_erlaubt(lauf):
    lauf.beleg("a.xml", ebinterface(steuern=[(20, "100.00", "20.01")], brutto="120.00"))
    assert lauf.run() == 0
    assert lauf.zeilen[0]["steuer"] == "20,01"


# ------------------------------------------------------------------ Steuersätze und Partner


def test_steuersatz_nicht_in_liste(lauf):
    daten = ebinterface(positionen=[("A", "100.00", 19)])
    assert _grund(lauf, "x.xml", daten) == "STEUERSATZ_UNBEKANNT"


def test_ig_partner_mit_steuer(lauf):
    daten = cii(aussteller=SCHMIDT, positionen=[("Maschine", "1000.00", 20)])
    assert _grund(lauf, "x.xml", daten) == "STEUERSATZ_UNBEKANNT"


def test_inland_partner_mit_auslands_uid_ohne_steuer(lauf):
    daten = cii(aussteller=MUELLER, positionen=[("Lizenz", "500.00", 0)])
    assert _grund(lauf, "x.xml", daten) == "STEUERSATZ_UNBEKANNT"


def test_inland_partner_mit_auslands_uid_mit_oesterreichischer_steuer_wird_gebucht(lauf):
    lauf.beleg("a.xml", cii(aussteller=MUELLER, positionen=[("Lizenz", "500.00", 20)]))
    assert lauf.run() == 0
    assert lauf.zeilen[0]["steuercode"] == "2"


def test_steuersatz_unbekannt_geht_vor_partner_unbekannt(lauf):
    daten = ebinterface(aussteller=("Fremd GmbH", "ATU11111111"), positionen=[("A", "100.00", 7)])
    assert _grund(lauf, "x.xml", daten) == "STEUERSATZ_UNBEKANNT"


def test_partner_unbekannt(lauf):
    assert _grund(lauf, "x.xml", ebinterface(aussteller=("Fremd GmbH", "ATU11111111"))) == "PARTNER_UNBEKANNT"


def test_uid_unbekannt_aber_name_bekannt_bleibt_unklar(lauf):
    daten = ebinterface(aussteller=("Papier & Co KG", "ATU11111111"))
    assert _grund(lauf, "x.xml", daten) == "PARTNER_UNBEKANNT"


def test_partner_ueber_namen_wenn_uid_fehlt(lauf):
    lauf.beleg("a.xml", ebinterface(aussteller=("  kleinunternehmerin EVA Berger ", "00000000"),
                                    positionen=[("Beratung", "300.00", 0)]))
    assert lauf.run() == 0
    z = lauf.zeilen[0]
    assert (z["konto"], z["gkonto"], z["prozent"], z["steuercode"], z["betrag"], z["steuer"]) == \
        ("33013", "7400", "", "", "-300,00", "")
    assert z["text"] == "Kleinunternehmerin Eva Berger RE-1"


def test_partner_uid_mit_leerzeichen_und_kleinbuchstaben(lauf):
    lauf.beleg("a.xml", ebinterface(aussteller=("Papier", "atu 8765 4321")))
    assert lauf.run() == 0
    assert lauf.zeilen[0]["konto"] == "33001"
    assert lauf.zeilen[0]["text"] == "Papier & Co KG RE-1"


def test_partner_ohne_name_in_regeln_nimmt_belegnamen(lauf):
    lauf.beleg("a.xml", ebinterface(aussteller=("Namenlos & Söhne", "ATU55555555")))
    assert lauf.run() == 0
    assert lauf.zeilen[0]["text"] == "Namenlos & Söhne RE-1"


def test_konto_fehlt(lauf):
    assert _grund(lauf, "x.xml", ebinterface(aussteller=("Ohne Konto KG", "ATU77777777"))) == "KONTO_UNBEKANNT"


def test_gkonto_fehlt(lauf):
    daten = ebinterface(aussteller=("Ohne Sachkonto OG", "ATU66666666"))
    assert _grund(lauf, "x.xml", daten) == "KONTO_UNBEKANNT"


def test_gkonto_fehlt_aber_stichwort_passt(lauf, regeln):
    regeln["partner"][-3]["stichworte"] = [{"enthaelt": "papier", "gkonto": "7601"}]
    lauf.beleg("a.xml", ebinterface(aussteller=("Ohne Sachkonto OG", "ATU66666666")))
    assert lauf.run(regeln) == 0
    assert lauf.zeilen[0]["gkonto"] == "7601"


def test_partner_unbekannt_geht_vor_konto(lauf):
    assert _grund(lauf, "x.xml", ebinterface(aussteller=("X", "ATU10101010"))) == "PARTNER_UNBEKANNT"


# ------------------------------------------------------------------ Duplikate


def test_duplikat_erster_wird_gebucht(lauf):
    lauf.beleg("a.xml", ebinterface(nummer="RE-7"))
    lauf.beleg("b.xml", ebinterface(nummer="RE-7", datum="2026-11-20"))
    lauf.beleg("c.xml", ebinterface(nummer="RE-7", aussteller=GRUBER))
    assert lauf.run() == 0
    assert lauf.unklar == {"b.xml": "DUPLIKAT"}
    assert sorted(z["dokument"] for z in lauf.zeilen) == ["a.xml", "c.xml"]


def test_duplikat_nur_gegen_gebuchte_belege(lauf):
    lauf.beleg("a.xml", ebinterface(nummer="RE-7", brutto="1.00"))
    lauf.beleg("b.xml", ebinterface(nummer="RE-7"))
    assert lauf.run() == 0
    assert lauf.unklar == {"a.xml": "SUMME_STIMMT_NICHT"}
    assert lauf.zeilen[0]["dokument"] == "b.xml"


def test_duplikat_ueber_formate_hinweg(lauf):
    lauf.beleg("a.xml", cii(nummer="2026-1", aussteller=GRUBER))
    lauf.beleg("b.pdf", baue_pdf(["Rechnung"], anhang=("factur-x.xml", cii(nummer="2026-1", aussteller=GRUBER))))
    assert lauf.run() == 0
    assert lauf.unklar == {"b.pdf": "DUPLIKAT"}


# ------------------------------------------------------------------ Buchungszeilen


def test_splitbuchung_mit_stichworten_und_steuerrest(lauf):
    lauf.beleg("a.xml", ebinterface(positionen=[
        ("Kopierpapier", "10.03", 20), ("TONER schwarz", "10.03", 20), ("Fachbuch", "20.00", 10),
        ("Fachbuch Toner", "5.00", 10),
    ], steuern=[(20, "20.06", "4.01"), (10, "25.00", "2.50")]))
    assert lauf.run() == 0
    zeilen = [(z["gkonto"], z["prozent"], z["betrag"], z["steuer"]) for z in lauf.zeilen]
    assert zeilen == [
        ("7600", "20", "-12,04", "2,01"),
        ("7610", "20", "-12,03", "2,00"),
        ("7610", "10", "-5,50", "0,50"),
        ("7650", "10", "-22,00", "2,00"),
    ]


def test_ig_erwerb(lauf):
    lauf.beleg("a.xml", cii(aussteller=SCHMIDT, positionen=[("Fräsmaschine", "1000.05", 0),
                                                             ("Fracht", "100.05", 0)]))
    assert lauf.run() == 0
    zeilen = [(z["konto"], z["gkonto"], z["prozent"], z["steuercode"], z["betrag"], z["steuer"])
              for z in lauf.zeilen]
    # 1100,10 × 20 % = 220,02; 1000,05 × 20 % = 200,01 → Rest 20,01
    assert zeilen == [
        ("33010", "5100", "20", "9", "-1000,05", "200,01"),
        ("33010", "5110", "20", "9", "-100,05", "20,01"),
    ]


def test_reverse_charge_gutschrift_und_eigenverbrauch(lauf, regeln):
    regeln["eigenverbrauch_prozent"] = 10
    lauf.beleg("a.xml", ebinterface(aussteller=HUBER, art="CreditMemo",
                                    positionen=[("Bauleistung", "500.00", 0)]))
    assert lauf.run(regeln) == 0
    z = lauf.zeilen[0]
    assert (z["buchsymbol"], z["buchcode"], z["prozent"], z["steuercode"], z["betrag"], z["steuer"]) == \
        ("EG", "2", "10", "19", "500,00", "-50,00")


def test_leerer_steuercode_laesst_prozent_und_steuer_leer(lauf, regeln):
    regeln["steuercodes"]["reverse_charge"] = ""
    lauf.beleg("a.xml", ebinterface(aussteller=HUBER, positionen=[("Bauleistung", "500.00", 0)]))
    assert lauf.run(regeln) == 0
    z = lauf.zeilen[0]
    assert (z["prozent"], z["steuercode"], z["betrag"], z["steuer"]) == ("", "", "-500,00", "")


def test_fehlender_steuercode_schluessel_bucht_nicht(lauf, regeln):
    del regeln["steuercodes"]["ig_erwerb"]
    daten = cii(aussteller=SCHMIDT, positionen=[("Maschine", "100.00", 0)])
    assert _grund(lauf, "x.xml", daten, regeln) == "STEUERSATZ_UNBEKANNT"


def test_ausgangsrechnung_und_ausgangsgutschrift(lauf, regeln):
    regeln["steuercodes"]["steuerfrei"] = "0"
    lauf.beleg("ar.xml", cii(nummer="AR-1", aussteller=MANDANT, empfaenger=SEEWIRT,
                             positionen=[("Ware", "100.00", 20), ("Export", "50.00", 0)]))
    lauf.beleg("ag.xml", ebinterface(nummer="AG-1", art="CreditMemo", aussteller=MANDANT,
                                     empfaenger=("Privatkunde Franz Maier", ""),
                                     positionen=[("Retour", "10.00", 10)]))
    assert lauf.run(regeln) == 0
    zeilen = [(z["buchsymbol"], z["buchcode"], z["konto"], z["prozent"], z["steuercode"], z["betrag"], z["steuer"])
              for z in lauf.zeilen]
    assert zeilen == [
        ("AR", "1", "20001", "20", "1", "120,00", "-20,00"),
        ("AR", "1", "20001", "0", "0", "50,00", "0,00"),
        ("AG", "1", "20002", "10", "1", "-11,00", "1,00"),
    ]


def test_skonto(lauf):
    lauf.beleg("a.xml", ebinterface(skonto=("2.50", "2026-11-17")))
    lauf.beleg("b.xml", cii(skonto=("3.00", "10")))
    assert lauf.run() == 0
    skonto = {z["dokument"]: (z["skontopz"], z["skontotage"]) for z in lauf.zeilen}
    assert skonto == {"a.xml": ("2,5", "14"), "b.xml": ("3", "10")}


def test_text_und_extbelegnr_bereinigt(lauf):
    nummer = 'RE;2026 "Ä"/№ 0001_ABCDEFGHIJKLMNOPQRSTUVWXYZ'
    lauf.beleg("a.xml", ebinterface(nummer=nummer))
    assert lauf.run() == 0
    z = lauf.zeilen[0]
    assert z["extbelegnr"] == "RE2026/0001_ABCDEFGHIJKLMNOPQRSTUVW"
    assert len(z["extbelegnr"]) == 35
    assert z["text"] == "Papier & Co KG RE 2026 Ä /? 0001_ABCDEFG"
    assert len(z["text"]) <= 40


def test_text_ohne_rand_nach_kuerzen(lauf, regeln):
    regeln["partner"][0]["name"] = "A" * 39
    lauf.beleg("a.xml", ebinterface(nummer="X1"))
    assert lauf.run(regeln) == 0
    assert lauf.zeilen[0]["text"] == "A" * 39


def test_reihenfolge_und_belegnummern(lauf):
    lauf.beleg("z.xml", ebinterface(nummer="B-2", datum="2026-11-01"))
    lauf.beleg("y.xml", ebinterface(nummer="A-9", datum="2026-11-01", aussteller=GRUBER))
    lauf.beleg("x.xml", ebinterface(nummer="A-1", datum="2026-11-02"))
    lauf.beleg("w.xml", ebinterface(nummer="G-1", datum="2026-10-01", art="CreditMemo"))
    lauf.beleg("v.xml", cii(nummer="AR-5", datum="20261001", aussteller=MANDANT, empfaenger=SEEWIRT))
    lauf.beleg("u.xml", cii(nummer="AG-5", datum="20261001", aussteller=MANDANT, empfaenger=SEEWIRT, typ="381"))
    assert lauf.run() == 0
    folge = [(z["buchsymbol"], z["belegnr"], z["dokument"]) for z in lauf.zeilen]
    assert folge == [("ER", "1", "y.xml"), ("ER", "2", "z.xml"), ("ER", "3", "x.xml"),
                     ("EG", "1", "w.xml"), ("AR", "1", "v.xml"), ("AG", "1", "u.xml")]


def test_null_ist_nie_negativ(lauf, regeln):
    regeln["steuercodes"]["steuerfrei"] = "7"
    lauf.beleg("a.xml", ebinterface(aussteller=("Kleinunternehmerin Eva Berger", ""),
                                    positionen=[("Beratung", "300.00", 0)]))
    assert lauf.run(regeln) == 0
    assert lauf.zeilen[0]["steuer"] == "0,00"
    assert lauf.zeilen[0]["prozent"] == "0"


def test_kodierung_windows_1252_und_crlf(lauf):
    lauf.beleg("rechnung_ä.xml", ebinterface(aussteller=("Namenlos € Ω", "ATU55555555")))
    assert lauf.run() == 0
    roh = lauf.out.read_bytes()
    assert roh.endswith(b"\r\n") and b"\n" not in roh.replace(b"\r\n", b"")
    assert "Namenlos € ? RE-1".encode("cp1252") in roh
    assert "rechnung_ä.xml".encode("cp1252") in roh


def test_cii_skonto_in_wochen_und_ohne_prozent(lauf):
    daten = cii(skonto=("2", "2")).replace(b'unitCode="DAY"', b'unitCode="WEE"')
    lauf.beleg("a.xml", daten)
    lauf.beleg("b.xml", cii(nummer="CII-2", skonto=("", "10")))
    assert lauf.run() == 0
    skonto = {z["dokument"]: (z["skontopz"], z["skontotage"]) for z in lauf.zeilen}
    assert skonto == {"a.xml": ("2", "14"), "b.xml": ("", "")}


def test_entity_deklaration_wird_nicht_gelesen(lauf):
    daten = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]>' + ebinterface().split(b"?>", 1)[1]
    assert _grund(lauf, "x.xml", daten) == "NICHT_LESBAR"


def test_namensraum_praefix_bei_ebinterface(lauf):
    daten = ebinterface().replace(b'<Invoice xmlns="http://www.ebinterface.at/schema/6p1/"',
                                  b'<eb:Invoice xmlns:eb="http://www.ebinterface.at/schema/6p1/" '
                                  b'xmlns="http://www.ebinterface.at/schema/6p1/"').replace(
                                  b"</Invoice>", b"</eb:Invoice>")
    lauf.beleg("a.xml", daten)
    assert lauf.run() == 0
    assert lauf.zeilen[0]["konto"] == "33001"
