"""Aufruf, Exit-Codes und Regeldatei (FORMAT.md Abschnitte 1 und 3)."""

import json

import pytest

from belegbau import ebinterface
from bmdbruecke.cli import main


def test_leerer_ordner_schreibt_kopfzeilen(lauf):
    assert lauf.run() == 0
    assert lauf.out.read_bytes() == (
        b"satzart;konto;gkonto;belegnr;belegdatum;buchdatum;buchsymbol;buchcode;prozent;steuercode;"
        b"betrag;steuer;text;kost;extbelegnr;gegenbuchkz;verbuchkz;skontopz;skontotage;dokument\r\n"
    )
    assert lauf.unklar_pfad.read_bytes() == b"datei;grund;hinweis\n"


@pytest.mark.parametrize("text", ["{ kein json", "[]", "", "\"text\""])
def test_kaputte_regeldatei_exit_2_und_nichts_geschrieben(lauf, text, capsys):
    lauf.beleg("a.xml", ebinterface())
    assert lauf.run(text) == 2
    assert not lauf.out.exists() and not lauf.unklar_pfad.exists()
    assert "Regeldatei" in capsys.readouterr().err


@pytest.mark.parametrize("schluessel", ["mandant", "buchsymbole", "steuercodes", "steuersaetze", "partner"])
def test_pflichtschluessel_fehlt(lauf, regeln, schluessel, capsys):
    del regeln[schluessel]
    assert lauf.run(regeln) == 2
    assert not lauf.out.exists()
    assert schluessel in capsys.readouterr().err


def test_mandant_uid_fehlt(lauf, regeln):
    del regeln["mandant"]["uid"]
    assert lauf.run(regeln) == 2


def test_falscher_typ_in_regeldatei(lauf, regeln):
    regeln["steuersaetze"] = "20"
    assert lauf.run(regeln) == 2


def test_optionale_schluessel_duerfen_fehlen(lauf, regeln):
    del regeln["belegnr_start"]
    del regeln["eigenverbrauch_prozent"]
    lauf.beleg("a.xml", ebinterface())
    assert lauf.run(regeln) == 0
    assert lauf.zeilen[0]["belegnr"] == "1"


def test_belegnr_start_und_fehlende_belegarten(lauf, regeln):
    regeln["belegnr_start"] = {"ER": 500}
    lauf.beleg("a.xml", ebinterface(nummer="A"))
    lauf.beleg("b.xml", ebinterface(nummer="B", datum="2026-11-04"))
    lauf.beleg("c.xml", ebinterface(nummer="C", art="CreditMemo"))
    assert lauf.run(regeln) == 0
    assert [(z["buchsymbol"], z["belegnr"]) for z in lauf.zeilen] == [("ER", "500"), ("ER", "501"), ("EG", "1")]


def test_buchsymbole_aus_regeldatei(lauf, regeln):
    regeln["buchsymbole"]["ER"] = "E1"
    lauf.beleg("a.xml", ebinterface())
    assert lauf.run(regeln) == 0
    assert lauf.zeilen[0]["buchsymbol"] == "E1"


def test_aufruf_ohne_befehl_oder_mit_fehlendem_argument(tmp_path, capsys):
    assert main([]) == 2
    assert main(["convert", "--in", str(tmp_path)]) == 2
    assert main(["export"]) == 2
    err = capsys.readouterr().err
    assert "Fehler im Aufruf" in err


def test_eingangsordner_fehlt(tmp_path, regeln):
    pfad = tmp_path / "r.json"
    pfad.write_text(json.dumps(regeln))
    code = main(["convert", "--in", str(tmp_path / "gibtsnicht"), "--regeln", str(pfad),
                 "--out", str(tmp_path / "b.csv"), "--unklar", str(tmp_path / "u.csv")])
    assert code == 2
    assert not (tmp_path / "b.csv").exists()


def test_regeldatei_fehlt(tmp_path):
    (tmp_path / "belege").mkdir()
    code = main(["convert", "--in", str(tmp_path / "belege"), "--regeln", str(tmp_path / "fehlt.json"),
                 "--out", str(tmp_path / "b.csv"), "--unklar", str(tmp_path / "u.csv")])
    assert code == 2


def test_dateiendung_gross_geschrieben(lauf):
    lauf.beleg("A.XML", ebinterface())
    assert lauf.run() == 0
    assert lauf.zeilen[0]["dokument"] == "A.XML"


def test_kommentarschluessel_und_bom_werden_ueberlesen(lauf, regeln):
    regeln["_kommentar"] = "Erklärung"
    regeln["partner"][0]["_kommentar"] = "Lieferant"
    regeln["partner"][0]["stichworte"].insert(0, {"_kommentar": "nur ein Hinweis"})
    lauf.beleg("a.xml", ebinterface())
    lauf.regeln_pfad.write_bytes(b"\xef\xbb\xbf" + json.dumps(regeln).encode())
    code = main(["convert", "--in", str(lauf.belege), "--regeln", str(lauf.regeln_pfad),
                 "--out", str(lauf.out), "--unklar", str(lauf.unklar_pfad)])
    assert code == 0
    assert lauf.zeilen[0]["konto"] == "33001"


def test_ungueltiger_steuerfall_bucht_nicht(lauf, regeln):
    regeln["partner"][0]["steuerfall"] = "ausland"
    lauf.beleg("a.xml", ebinterface())
    assert lauf.run(regeln) == 0
    assert lauf.unklar == {"a.xml": "STEUERSATZ_UNBEKANNT"}


def test_fehlendes_buchsymbol_nimmt_kuerzel(lauf, regeln):
    regeln["buchsymbole"] = {}
    lauf.beleg("a.xml", ebinterface())
    assert lauf.run(regeln) == 0
    assert lauf.zeilen[0]["buchsymbol"] == "ER"
