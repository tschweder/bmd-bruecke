from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from bmdbruecke.cli import main  # noqa: E402

BEISPIELE = WURZEL / "beispiele"

REGELN = json.loads((BEISPIELE / "regeln.json").read_text(encoding="utf-8"))
REGELN["partner"] += [
    {"uid": "DE811111111", "name": "Maschinen Schmidt GmbH", "konto": "33010", "gkonto": "5100",
     "steuerfall": "ig_erwerb", "stichworte": [{"enthaelt": "fracht", "gkonto": "5110"}]},
    {"uid": "ATU99999999", "name": "Bau Huber GmbH", "konto": "33011", "gkonto": "5200",
     "steuerfall": "reverse_charge"},
    {"uid": "DE822222222", "name": "Software Müller GmbH", "konto": "33012", "gkonto": "7700"},
    {"name": "Kleinunternehmerin Eva Berger", "konto": "33013", "gkonto": "7400"},
    {"uid": "ATU77777777", "name": "Ohne Konto KG", "gkonto": "7000"},
    {"uid": "ATU66666666", "name": "Ohne Sachkonto OG", "konto": "33015"},
    {"uid": "ATU55555555", "konto": "33016", "gkonto": "7800"},
    {"name": "Privatkunde Franz Maier", "konto": "20002", "gkonto": "4000"},
]


@pytest.fixture
def regeln() -> dict:
    return copy.deepcopy(REGELN)


class Lauf:
    def __init__(self, ordner: Path):
        self.ordner = ordner
        self.belege = ordner / "belege"
        self.belege.mkdir()
        self.out = ordner / "buchungen.csv"
        self.unklar_pfad = ordner / "unklar.csv"
        self.regeln_pfad = ordner / "regeln.json"

    def beleg(self, name: str, daten: bytes) -> None:
        (self.belege / name).write_bytes(daten)

    def run(self, regeln: dict | str | None = None) -> int:
        if regeln is None:
            regeln = REGELN
        text = regeln if isinstance(regeln, str) else json.dumps(regeln, ensure_ascii=False)
        self.regeln_pfad.write_text(text, encoding="utf-8")
        return main([
            "convert", "--in", str(self.belege), "--regeln", str(self.regeln_pfad),
            "--out", str(self.out), "--unklar", str(self.unklar_pfad),
        ])

    @property
    def zeilen(self) -> list[dict]:
        text = self.out.read_bytes().decode("cp1252")
        kopf, *rest = text.split("\r\n")[:-1]
        namen = kopf.split(";")
        return [dict(zip(namen, z.split(";"))) for z in rest]

    @property
    def unklar(self) -> dict[str, str]:
        text = self.unklar_pfad.read_bytes().decode("utf-8")
        return {z.split(";")[0]: z.split(";")[1] for z in text.split("\n")[1:-1]}


@pytest.fixture
def lauf(tmp_path) -> Lauf:
    return Lauf(tmp_path)
