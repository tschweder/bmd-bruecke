# FORMAT.md — verbindlicher Vertrag für „bmd-bruecke“

Eingefroren am 2026-12-09. Diese Datei legt fest, was das Werkzeug liest und
schreibt. Sie ist die Grundlage der automatischen Prüfung; wo sie etwas
festlegt, gilt sie vor jeder anderen Quelle.

**Herkunft und Grenze.** BMD veröffentlicht keine aktuelle Spezifikation des
Buchungsimports. Dieses Format folgt dem, worin öffentliche Quellen
übereinstimmen (COSMO CONSULT „BMD NTCS Interface“, EDV Hausleitner „FIBU04“,
finHero „BMD Import“, krautdawg/apaleo-bmd-export `docs/bmd-format.md`). Ob
eine BMD-Installation die Datei ohne Nacharbeit einliest, zeigt erst ein
Testimport. Steuercodes sind kanzleispezifisch und stehen deshalb in der
Regeldatei, nie im Code.

## 1. Aufruf

```
python3 -m bmdbruecke convert --in <ordner> --regeln <regeln.json> --out <buchungen.csv> --unklar <unklar.csv>
```

- Liest jede Datei direkt in `<ordner>` (keine Unterordner) mit der Endung
  `.xml` oder `.pdf` (Groß-/Kleinschreibung egal). Andere Dateien werden ignoriert.
- Schreibt immer beide Ausgabedateien (auch wenn sie nur die Kopfzeile enthalten).
- Exit-Code 0, wenn der Lauf durchlief — auch wenn Belege unklar sind.
  Exit-Code 2 bei unbrauchbarem Aufruf oder unlesbarer/ungültiger Regeldatei
  (dann wird nichts geschrieben und eine verständliche Meldung auf stderr ausgegeben).
- Kein Netzzugriff, kein Modell, gleiche Eingabe ergibt byte-gleiche Ausgabe.
- Laufzeitumgebung: Python 3.12, Standardbibliothek und `pypdf`. Sonst nichts.

## 2. Eingaben

| Art | Erkennung |
|---|---|
| ebInterface 6.1 | XML, Wurzel `Invoice` im Namensraum `http://www.ebinterface.at/schema/6p1/` |
| ebInterface 5.0 | XML, Wurzel `Invoice` im Namensraum `http://www.ebinterface.at/schema/5p0/` |
| ZUGFeRD / Factur-X (CII) | XML, Wurzel `CrossIndustryInvoice` (UN/CEFACT CII D16B) |
| ZUGFeRD-PDF | PDF mit eingebetteter Datei `factur-x.xml`, `zugferd-invoice.xml` oder `xrechnung.xml`; die eingebettete XML gilt, der PDF-Text wird nicht gelesen |
| Text-PDF | PDF mit Textebene, ohne eingebettete Rechnung (siehe 2.1) |

Aus jedem Beleg werden gelesen: Rechnungsnummer, Rechnungsdatum, Belegart
(Rechnung oder Gutschrift), Aussteller (Name, UID), Empfänger (Name, UID),
Währung, je Steuersatz Nettobetrag und Steuerbetrag, Gesamtbetrag (brutto),
bei XML zusätzlich die Positionen (Text, Netto, Steuersatz) und, falls
angegeben, die Skontobedingung (Prozent, Tage ab Rechnungsdatum).

Gutschrift: ebInterface `DocumentType="CreditMemo"`; CII `TypeCode` 381;
Text-PDF mit der Überschrift „Gutschrift“ oder „Rechnungskorrektur“. Beträge
einer Gutschrift stehen im Beleg positiv.

### 2.1 Text-PDF

Text-PDFs folgen üblichem österreichischem Rechnungswortlaut. Das Werkzeug
muss diese Bezeichner erkennen (Groß-/Kleinschreibung und Doppelpunkt egal):

- Rechnungsnummer: `Rechnungsnummer`, `Rechnung Nr.`, `Rechnungs-Nr.`, `Belegnummer`, `Gutschrift Nr.`
- Datum: `Rechnungsdatum`, `Datum`, `Belegdatum` — Format `TT.MM.JJJJ`
- UID: `UID`, `UID-Nr.`, `UID-Nummer`, `ATU…` (auch andere EU-Präfixe)
- Beträge: `Netto`/`Nettobetrag`, `USt`/`MwSt`/`Umsatzsteuer` mit Satz (`20 %`, `10%`, `13 %`),
  `Brutto`/`Gesamtbetrag`/`Rechnungsbetrag`/`Zahlbetrag`; Zahlen im Format `1.234,56`, optional mit `€` oder `EUR`
- Bei mehreren Steuersätzen steht je Satz eine Zeile mit Netto und Steuer.

Der Aussteller steht im Kopf; maßgeblich für die Zuordnung ist die erste
UID im Dokument, die nicht die UID des Mandanten ist. Positionen werden aus
Text-PDFs nicht gelesen.

## 3. Regeldatei (`regeln.json`, UTF-8)

```json
{
  "mandant": {"name": "Muster Handels GmbH", "uid": "ATU12345678"},
  "buchsymbole": {"ER": "ER", "EG": "EG", "AR": "AR", "AG": "AG"},
  "belegnr_start": {"ER": 1, "EG": 1, "AR": 1, "AG": 1},
  "steuercodes": {
    "vorsteuer": "2", "umsatzsteuer": "1",
    "ig_erwerb": "9", "reverse_charge": "19", "steuerfrei": ""
  },
  "steuersaetze": [20, 13, 10, 0],
  "eigenverbrauch_prozent": 20,
  "partner": [
    {
      "uid": "ATU87654321", "name": "Papier & Co KG",
      "konto": "33001", "gkonto": "7600", "steuerfall": "inland",
      "stichworte": [{"enthaelt": "toner", "gkonto": "7610"}]
    }
  ]
}
```

- `mandant.uid` entscheidet die Richtung: Ist der Aussteller der Mandant, ist
  es eine Ausgangsrechnung (Partner = Empfänger), sonst eine Eingangsrechnung
  (Partner = Aussteller).
- Partner werden zuerst über die UID gefunden (Leerzeichen entfernt,
  Großbuchstaben), sonst über den exakten Namen (ohne Rücksicht auf
  Groß-/Kleinschreibung und Leerzeichen am Rand). `uid` oder `name` darf fehlen.
- `konto`: Personenkonto (Kreditor bzw. Debitor). `gkonto`: Standard-Sachkonto
  (Aufwand bzw. Erlös).
- `stichworte` (optional, nur XML-Belege): Enthält der Positionstext die
  Zeichenfolge (ohne Rücksicht auf Groß-/Kleinschreibung), gilt deren
  `gkonto`; die erste passende Regel in Listenreihenfolge gewinnt.
- `steuerfall` (optional, Standard `inland`): `inland`, `ig_erwerb`,
  `reverse_charge`. Nur für Eingangsrechnungen von Bedeutung.
- `eigenverbrauch_prozent`: der Satz, mit dem bei `ig_erwerb` und
  `reverse_charge` die Steuer berechnet wird.
- Fehlt ein Pflichtschlüssel (`mandant.uid`, `buchsymbole`, `steuercodes`,
  `steuersaetze`, `partner`) oder ist die Datei kein JSON: Exit-Code 2.
  `belegnr_start` und `eigenverbrauch_prozent` sind optional (Standard 1 bzw. 20).

## 4. Ausgabe `buchungen.csv`

- Windows-1252, kein BOM, Trennzeichen `;`, Zeilenende CRLF (auch nach der
  letzten Zeile), kein Feld in Anführungszeichen.
- Kopfzeile, genau so:

```
satzart;konto;gkonto;belegnr;belegdatum;buchdatum;buchsymbol;buchcode;prozent;steuercode;betrag;steuer;text;kost;extbelegnr;gegenbuchkz;verbuchkz;skontopz;skontotage;dokument
```

| Feld | Inhalt |
|---|---|
| `satzart` | immer `0` |
| `konto` | Personenkonto des Partners (führendes Konto) |
| `gkonto` | Sachkonto der Zeile |
| `belegnr` | fortlaufende Nummer je Belegart, nur Ziffern (siehe 4.2) |
| `belegdatum`, `buchdatum` | beide das Rechnungsdatum, `TT.MM.JJJJ` |
| `buchsymbol` | aus `buchsymbole` nach Belegart: ER Eingangsrechnung, EG Eingangsgutschrift, AR Ausgangsrechnung, AG Ausgangsgutschrift |
| `buchcode` | `2` bei ER und EG, `1` bei AR und AG |
| `prozent` | Steuersatz der Zeile als ganze Zahl (`20`); leer, wenn `steuercode` leer ist |
| `steuercode` | aus `steuercodes` nach Steuerfall (siehe 4.1) |
| `betrag` | Bruttobetrag der Zeile, Vorzeichen siehe 4.1 |
| `steuer` | Steuerbetrag der Zeile mit **umgekehrtem Vorzeichen zum Betrag**; leer, wenn `steuercode` leer ist |
| `text` | `<Partnername> <Rechnungsnummer>`, bereinigt, höchstens 40 Zeichen |
| `kost` | leer |
| `extbelegnr` | Rechnungsnummer des Belegs: nur `A-Z a-z 0-9 - / . _`, alles andere entfernt, höchstens 35 Zeichen |
| `gegenbuchkz`, `verbuchkz` | immer `E` und `A` |
| `skontopz` | Skontosatz (`2` oder `2,5`), leer ohne Skonto |
| `skontotage` | Skontofrist in Tagen ab Rechnungsdatum, leer ohne Skonto |
| `dokument` | Dateiname des Belegs (ohne Pfad) |

Beträge: Dezimalkomma, genau zwei Nachkommastellen, kein
Tausendertrennzeichen, führendes Minus (`-1234,50`). Gerundet wird
kaufmännisch (halbe Cent weg von null). Texte: `;`, `"`, Tabulatoren und
Zeilenumbrüche werden zu einem Leerzeichen, mehrere Leerzeichen zu einem,
Ränder abgeschnitten; Zeichen außerhalb von Windows-1252 werden zu `?`.

### 4.1 Vorzeichen und Steuerfälle

| Belegart | `betrag` | `steuer` |
|---|---|---|
| ER Eingangsrechnung | negativ | positiv |
| EG Eingangsgutschrift | positiv | negativ |
| AR Ausgangsrechnung | positiv | negativ |
| AG Ausgangsgutschrift | negativ | positiv |

| Steuerfall | Wann | `steuercode` | `prozent` | `betrag` (Absolutwert) | `steuer` (Absolutwert) |
|---|---|---|---|---|---|
| Vorsteuer | ER/EG, Partner `inland`, Satz > 0 | `vorsteuer` | Satz | Netto + Steuer | Steuer laut Beleg |
| Umsatzsteuer | AR/AG, Satz > 0 | `umsatzsteuer` | Satz | Netto + Steuer | Steuer laut Beleg |
| steuerfrei | Satz 0, Partner `inland` oder AR/AG | `steuerfrei` | `0` | Netto | `0,00` |
| ig. Erwerb | ER/EG, Partner `ig_erwerb`, Beleg ohne Steuer | `ig_erwerb` | `eigenverbrauch_prozent` | Netto | Netto × Satz, gerundet |
| Reverse Charge | ER/EG, Partner `reverse_charge`, Beleg ohne Steuer | `reverse_charge` | `eigenverbrauch_prozent` | Netto | Netto × Satz, gerundet |

Ist der Code eines Steuerfalls in der Regeldatei die leere Zeichenfolge,
bleiben `prozent`, `steuercode` und `steuer` der Zeile leer.

### 4.2 Zeilen, Reihenfolge, Belegnummer

- Ein Beleg ergibt eine Zeile je Kombination aus `gkonto` und Steuersatz
  (Splitbuchung): gleiche `konto`, `belegnr`, Datumsfelder, `extbelegnr`,
  `text`, `dokument`. Reihenfolge der Zeilen eines Belegs: Steuersatz
  absteigend, dann `gkonto` aufsteigend (als Text).
- Teilt sich ein Steuersatz auf mehrere `gkonto`, wird die Steuer je Zeile
  als Netto × Satz gerundet; die letzte Zeile dieses Satzes erhält den Rest,
  sodass die Summe die Steuer des Belegs für diesen Satz ergibt.
- Reihenfolge der Belege in der Datei: Belegart in der Folge ER, EG, AR, AG;
  darin nach Rechnungsdatum, dann `extbelegnr`, dann Dateiname.
- `belegnr`: je Belegart ein Zähler ab `belegnr_start`, in Dateireihenfolge,
  ohne führende Nullen. Unklare Belege verbrauchen keine Nummer.

## 5. Ausgabe `unklar.csv`

UTF-8, `;`, LF, Kopfzeile `datei;grund;hinweis`. Eine Zeile je unklarem Beleg,
sortiert nach Dateiname. Ein unklarer Beleg steht **nie** in `buchungen.csv`.
`hinweis` ist freier, für einen Buchhalter verständlicher Text. `grund` ist
genau einer dieser Codes; treffen mehrere zu, gilt der erste in dieser Reihenfolge:

| Code | Wann |
|---|---|
| `NICHT_LESBAR` | Datei ist kein lesbares XML/PDF, unbekanntes XML, PDF ohne Text |
| `PFLICHTFELD_FEHLT` | Rechnungsnummer, Rechnungsdatum, Gesamtbetrag oder Partner-Kennung (UID und Name) fehlt |
| `WAEHRUNG` | Währung ist nicht EUR |
| `SUMME_STIMMT_NICHT` | Summe aus Netto und Steuer weicht um mehr als 0,01 vom Gesamtbetrag ab, oder die Steuer eines Satzes weicht um mehr als 0,01 von Netto × Satz ab |
| `STEUERSATZ_UNBEKANNT` | ein Steuersatz steht nicht in `steuersaetze`; oder Partner `ig_erwerb`/`reverse_charge`, aber der Beleg weist Steuer aus; oder Partner `inland` mit UID-Präfix ungleich `AT` und Beleg ohne Steuer |
| `PARTNER_UNBEKANNT` | kein Partner in der Regeldatei passt |
| `KONTO_UNBEKANNT` | dem Partner fehlt `konto`, oder für eine Zeile ergibt sich kein `gkonto` |
| `DUPLIKAT` | gleicher Partner und gleiche Rechnungsnummer wie ein Beleg mit kleinerem Dateinamen im selben Lauf (der erste wird gebucht) |

## 6. Klarstellungen

Diese Punkte präzisieren die Abschnitte oben; sie gelten gleichrangig.

**Richtung und Partner**
- Text-PDFs sind immer Eingangsbelege (ER, mit Überschrift Gutschrift/Rechnungskorrektur EG).
  Die UID des Mandanten darf irgendwo im Dokument stehen; Partner ist der
  Inhaber der ersten anderen UID. Ein Text-PDF ohne Partner-UID ist `PFLICHTFELD_FEHLT`.
- Bei XML-Belegen wird die UID des Ausstellers wie eine Partner-UID normalisiert
  (Leerzeichen entfernt, Großbuchstaben) und mit `mandant.uid` (ebenso normalisiert)
  verglichen. Der Empfänger einer Eingangsrechnung wird nicht geprüft.
- Namen und Stichworte werden nach `str.lower()` verglichen; beim Namen werden
  Leerzeichen am Rand entfernt.
- Leere XML-Elemente und die ebInterface-Ersatz-UID `00000000` gelten als fehlend.
  Fehlt die UID, wird der Partner über den Namen gesucht.
- `Partnername` im Feld `text` ist `name` des gefundenen Partners aus der
  Regeldatei; fehlt er dort, der Name aus dem Beleg.

**Belegarten**
- ebInterface: `DocumentType` `Invoice` (oder fehlend) ist eine Rechnung,
  `CreditMemo` eine Gutschrift; jeder andere Wert ist `NICHT_LESBAR`.
  CII: `TypeCode` 380 Rechnung, 381 Gutschrift; jeder andere ist `NICHT_LESBAR`.
- Text-PDF: Gutschrift, wenn eine Zeile mit „Gutschrift“ oder
  „Rechnungskorrektur“ beginnt (ohne Rücksicht auf Groß-/Kleinschreibung).
- Als XML-Beleg gilt auch ein ZUGFeRD-PDF: Positionen und Stichworte kommen
  aus der eingebetteten XML.

**Skonto**
- ebInterface: aus dem ersten `PaymentConditions/Discount`; `skontotage` =
  Kalendertage von `InvoiceDate` bis `PaymentDate`.
- CII: aus `SpecifiedTradePaymentTerms/ApplicableTradePaymentDiscountTerms`
  (`CalculationPercent`, `BasisPeriodMeasure` in Tagen). Freitext in
  `Description` wird nicht ausgewertet.
- `skontopz` und `prozent` stehen ohne nachgestellte Nullen, mit Dezimalkomma
  (`2`, `1,5`, `20`). Text-PDFs haben kein Skonto.

**Text-PDF**
- Bei mehreren Steuersätzen steht je Satz eine Zeile der Form
  `Netto <Betrag> USt <Satz> % <Steuer>`: der erste Betrag ist das Netto, der
  letzte die Steuer; `EUR` oder `€` können bei den Beträgen stehen.
- Die Rechnungsnummer ist das erste Wort nach dem Bezeichner.
- Text-PDFs gelten als EUR; nennt der Text bei den Beträgen eine andere Währung, ist es `WAEHRUNG`.

**Prüfungen**
- `SUMME_STIMMT_NICHT`: Die Steuer eines Satzes wird mit Netto × Satz
  ungerundet verglichen (Abweichung größer als 0,01). Weicht bei XML-Belegen die
  Summe der Positionsnetti eines Satzes um mehr als 0,01 vom Netto der
  Steuerzusammenfassung ab, gilt ebenfalls `SUMME_STIMMT_NICHT`.
- `STEUERSATZ_UNBEKANNT`: Sätze werden als Zahl mit `steuersaetze` verglichen.
  Der dritte Fall (Partner `inland`, UID-Präfix ungleich `AT`, Beleg ohne Steuer)
  gilt nur für ER/EG; maßgeblich ist die UID aus dem Beleg, sonst die aus der
  Regeldatei. Belege von Partnern mit `ig_erwerb`/`reverse_charge` werden nicht
  gegen `steuersaetze` geprüft.
- `DUPLIKAT`: gleicher Partner und gleiche unveränderte Rechnungsnummer wie ein
  **gebuchter** Beleg mit kleinerem Dateinamen.
- Dateinamen und `extbelegnr` werden beim Sortieren nach Unicode-Codepunkten
  verglichen (Sortierung nach dem bereinigten Feld `extbelegnr`).

**Ausgabe**
- Null wird immer `0,00` geschrieben, nie `-0,00`.
- `text`: erst bereinigen, dann auf 40 Zeichen kürzen, danach Ränder abschneiden.
- Bei `ig_erwerb`/`reverse_charge` gilt als Steuer des Belegs die Summe der
  Netti × `eigenverbrauch_prozent`, gerundet; verteilt sie sich auf mehrere
  `gkonto`, erhält die letzte Zeile den Rest.
- `belegnr_start`: Fehlende Belegarten beginnen bei 1.
