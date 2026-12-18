"""Die beiliegenden Beispiele müssen byte-genau die erwartete Ausgabe ergeben."""

import shutil
import subprocess
import sys

from conftest import BEISPIELE, WURZEL


def _konvertiere(tmp_path, ordner=BEISPIELE / "belege", regeln=BEISPIELE / "regeln.json"):
    out, unklar = tmp_path / "b.csv", tmp_path / "u.csv"
    erg = subprocess.run(
        [sys.executable, "-m", "bmdbruecke", "convert", "--in", str(ordner), "--regeln", str(regeln),
         "--out", str(out), "--unklar", str(unklar)],
        cwd=WURZEL, capture_output=True, text=True,
    )
    return erg, out, unklar


def test_beispiele_byte_genau(tmp_path):
    erg, out, unklar = _konvertiere(tmp_path)
    assert erg.returncode == 0, erg.stderr
    assert out.read_bytes() == (BEISPIELE / "erwartet" / "buchungen.csv").read_bytes()
    assert unklar.read_bytes() == (BEISPIELE / "erwartet" / "unklar.csv").read_bytes()


def test_gleiche_eingabe_gleiche_ausgabe(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    erste = _konvertiere(tmp_path / "a")
    zweite = _konvertiere(tmp_path / "b")
    assert erste[1].read_bytes() == zweite[1].read_bytes()
    assert erste[2].read_bytes() == zweite[2].read_bytes()


def test_andere_dateien_und_unterordner_werden_ignoriert(tmp_path):
    ordner = tmp_path / "belege"
    shutil.copytree(BEISPIELE / "belege", ordner)
    (ordner / "notiz.txt").write_text("keine Rechnung")
    (ordner / "unter").mkdir()
    (ordner / "unter" / "kaputt.xml").write_text("<kaputt")
    (ordner / "ordner.xml").mkdir()
    shutil.copy(ordner / "gruber_2026-0815.xml", ordner / "unter" / "gruber_kopie.xml")
    erg, out, unklar = _konvertiere(tmp_path, ordner=ordner)
    assert erg.returncode == 0
    assert out.read_bytes() == (BEISPIELE / "erwartet" / "buchungen.csv").read_bytes()
    assert unklar.read_bytes() == (BEISPIELE / "erwartet" / "unklar.csv").read_bytes()


def test_kommentierte_beispiel_regeldatei_ist_gueltig(tmp_path):
    erg, out, unklar = _konvertiere(tmp_path, regeln=BEISPIELE / "regeln.kommentiert.json")
    assert erg.returncode == 0, erg.stderr
    assert out.read_bytes() == (BEISPIELE / "erwartet" / "buchungen.csv").read_bytes()
