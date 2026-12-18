# bmd-bruecke – Belege automatisch nach BMD NTCS

> **English summary.** `bmdbruecke` is an offline command-line tool for Austrian bookkeepers. It reads a
> folder of supplier and customer invoices (e-invoices in ebInterface 5.0/6.1, ZUGFeRD/Factur-X, CII XML,
> and plain text PDFs), matches them against a per-client rule file (business partners, ledger accounts,
> keywords, tax codes) and writes a booking import file for the accounting software **BMD NTCS**, plus a
> list of every invoice it did *not* book, with the reason. Design rule: when in doubt, don't book. A wrong
> booking costs far more than a look at an unclear invoice. Python 3.12, standard library plus `pypdf`,
> deterministic output (same invoices → byte-identical file), no network, no AI service at runtime.
> 140 automated tests; the bundled examples reproduce the expected output byte for byte.
> The rest of this README is the German user manual written for the bookkeeper.
>
> **How it was built.** The tool was the task of a benchmark I ran to compare AI coding setups: the
> same brief ([`docs/BRIEF.md`](docs/BRIEF.md), written from the point of view of a bookkeeper) and
> contract ([`docs/FORMAT.md`](docs/FORMAT.md)) went to Claude Code on its own and to my multi-agent
> system [tommy's squad](https://github.com/tschweder/public_tommys_squad), and the results were scored
> against hidden test invoices. This repository is the winning version (Claude Code, 68 of 68 hidden
> checks). All companies, tax IDs, addresses and bank accounts in the examples and tests are invented.

`bmdbruecke` liest einen Ordner mit Rechnungen eines Mandanten und schreibt daraus

1. **`buchungen.csv`**: eine Datei für den Buchungsimport in BMD NTCS und
2. **`unklar.csv`**: eine Liste der Belege, die das Werkzeug **nicht** gebucht hat, jeweils mit Grund.

Grundsatz: **Was das Werkzeug nicht sicher weiß, bucht es nicht.** Ein Beleg in der
Unklar-Liste kostet Sie einen Blick. Eine falsche Buchung kostet viel mehr. Darum
prüft das Werkzeug jeden Beleg streng und lässt ihn im Zweifel liegen.

Das Werkzeug läuft auf Ihrem eigenen Rechner, ohne Internet, ohne KI-Dienst und
ohne laufende Kosten. Gleiche Belege ergeben immer genau dieselbe Datei.

Verbindlich ist die technische Beschreibung in [`docs/FORMAT.md`](docs/FORMAT.md).
Diese Anleitung erklärt sie in Alltagssprache.

---

## Inhalt

1. [Einrichten](#1-einrichten)
2. [Arbeitsablauf](#2-arbeitsablauf)
3. [Welche Belege das Werkzeug liest](#3-welche-belege-das-werkzeug-liest)
4. [Die Regeldatei pflegen](#4-die-regeldatei-pflegen)
5. [Was in der Buchungsdatei steht](#5-was-in-der-buchungsdatei-steht)
6. [Import in BMD NTCS](#6-import-in-bmd-ntcs)
7. [Die Unklar-Liste: Gründe und was zu tun ist](#7-die-unklar-liste-gründe-und-was-zu-tun-ist)
8. [Was das Werkzeug nicht kann](#8-was-das-werkzeug-nicht-kann)
9. [Entscheidungen, die wir für Sie getroffen haben](#9-entscheidungen-die-wir-für-sie-getroffen-haben)
10. [Für Technikinteressierte: Tests](#10-für-technikinteressierte-tests)

---

## 1. Einrichten

Sie brauchen **Python 3.12** und die Zusatzbibliothek **pypdf**. Das ist einmalige Arbeit.

**Windows**

1. Python 3.12 von <https://www.python.org/downloads/> installieren. Im Installer
   „Add python.exe to PATH“ anhaken.
2. Eingabeaufforderung öffnen (Start → „cmd“) und eingeben:
   ```
   py -3.12 -m pip install pypdf
   ```
3. Den Ordner dieses Werkzeugs (mit dem Unterordner `bmdbruecke`) an einen festen
   Platz kopieren, z. B. `C:\bmd-bruecke`.

**macOS / Linux**

```
python3 -m pip install pypdf
```

**Probelauf mit den mitgelieferten Beispielen**

Im Ordner des Werkzeugs (unter Windows `py -3.12` statt `python3`):

```
python3 -m bmdbruecke convert --in beispiele/belege --regeln beispiele/regeln.json --out buchungen.csv --unklar unklar.csv
```

Danach liegen `buchungen.csv` und `unklar.csv` im Ordner. Sie entsprechen genau den
Dateien in `beispiele/erwartet/`. Auf dem Bildschirm steht eine Zusammenfassung,
z. B. `5 Beleg(e) gebucht (8 Zeilen), 1 unklar.`

> Tipp für Windows: Legen Sie je Mandant eine Datei `umwandeln.bat` an, dann reicht ein Doppelklick:
> ```
> cd /d C:\bmd-bruecke
> py -3.12 -m bmdbruecke convert --in "D:\Mandanten\Muster\2026-11\belege" --regeln "D:\Mandanten\Muster\regeln.json" --out "D:\Mandanten\Muster\2026-11\buchungen.csv" --unklar "D:\Mandanten\Muster\2026-11\unklar.csv"
> pause
> ```

Wer möchte, kann das Werkzeug mit `python3 -m pip install .` installieren. Dann heißt
der Befehl einfach `bmdbruecke convert …`.

---

## 2. Arbeitsablauf

1. **Belege sammeln.** Alle Rechnungen eines Mandanten und Zeitraums kommen in einen
   Ordner. Gelesen werden nur Dateien mit der Endung `.xml` oder `.pdf`, und zwar nur direkt in diesem Ordner.
   Unterordner und andere Dateien (z. B. `.txt`, `.jpg`) werden übergangen.
2. **Umwandeln** (Befehl wie oben). Beide Ausgabedateien werden immer geschrieben,
   notfalls nur mit der Kopfzeile. Vorhandene Dateien gleichen Namens werden überschrieben.
3. **`unklar.csv` ansehen** (öffnet sich in Excel; Trennzeichen Semikolon, Kodierung UTF-8).
   Jede Zeile nennt Datei, Grund und Hinweis. Diese Belege buchen Sie wie bisher
   selbst. Oder Sie ergänzen die Regeldatei (z. B. einen neuen Lieferanten) und lassen den Lauf noch
   einmal laufen.
4. **`buchungen.csv` in BMD importieren** (siehe Abschnitt 6).

**Wichtig beim erneuten Lauf:** Die Belegnummern beginnen in jedem Lauf wieder bei
`belegnr_start`. Wenn Sie nach dem Nachpflegen den ganzen Ordner neu umwandeln,
importieren Sie in BMD **nur die neue Datei** und verwerfen die alte, sonst sind Belege doppelt
gebucht. Am besten: erst alles Unklare klären, dann einmal umwandeln und einmal importieren.
Belege, die schon in BMD sind, nehmen Sie aus dem Ordner. Das Werkzeug erkennt Duplikate
nur **innerhalb eines Laufs**, nicht gegenüber Ihrer BMD-Buchhaltung.

**Exit-Code** (für Stapeldateien): `0` = Lauf durchgelaufen (auch wenn Belege unklar
sind), `2` = Aufruf falsch oder Regeldatei fehlerhaft. Dann wird **nichts** geschrieben,
und eine Meldung erklärt, was nicht stimmt, z. B.
`Regeldatei ungültig: Pflichtschlüssel „partner“ fehlt in der Regeldatei.`

---

## 3. Welche Belege das Werkzeug liest

| Beleg | Wie erkannt | Was gelesen wird |
|---|---|---|
| **ebInterface 6.1 und 5.0** (XML) | Wurzel `Invoice` im ebInterface-Namensraum 6p1 bzw. 5p0 | alles inkl. Positionen und Skonto |
| **ZUGFeRD / Factur-X** (XML, „CII“) | Wurzel `CrossIndustryInvoice` | alles inkl. Positionen und Skonto |
| **ZUGFeRD-PDF** | PDF mit eingebetteter `factur-x.xml`, `zugferd-invoice.xml` oder `xrechnung.xml` | **nur** die eingebettete XML; der sichtbare PDF-Text wird ignoriert |
| **Text-PDF** | PDF mit Textebene, ohne eingebettete Rechnung | Kopfdaten und Summen, **keine Positionen** |

Nicht gelesen werden u. a.: ebInterface 4.x/6.0, UBL/XRechnung-UBL, ZUGFeRD 1.0, gescannte PDFs ohne Textebene,
Bilder. Solche Dateien landen mit `NICHT_LESBAR` in der Unklar-Liste.

**Text-PDFs** werden über die üblichen österreichischen Bezeichner gelesen
(Groß-/Kleinschreibung und Doppelpunkt egal):

- Rechnungsnummer: `Rechnungsnummer`, `Rechnung Nr.`, `Rechnungs-Nr.`, `Belegnummer`, `Gutschrift Nr.`
  (es zählt das erste Wort danach; es muss eine Ziffer enthalten)
- Datum: `Rechnungsdatum`, `Belegdatum`, `Datum`, Format `TT.MM.JJJJ`
  (gibt es mehrere, gilt diese Reihenfolge; „Lieferdatum“ o. Ä. zählt nicht)
- UID: `UID`, `UID-Nr.`, `UID-Nummer` oder eine UID-Nummer wie `ATU12345678`, `DE123456789` usw.
  **Lieferant ist der Inhaber der ersten UID, die nicht die UID des Mandanten ist.**
- Beträge: `Netto`/`Nettobetrag`, `USt`/`MwSt`/`Umsatzsteuer` mit Satz (`20 %`),
  `Brutto`/`Gesamtbetrag`/`Rechnungsbetrag`/`Zahlbetrag`; Zahlen wie `1.234,56`, mit oder ohne `€`/`EUR`.
  Bei mehreren Steuersätzen eine Zeile je Satz: `Netto 100,00 € USt 20 % 20,00 €`.
- Gutschrift: wenn eine Zeile mit „Gutschrift“ oder „Rechnungskorrektur“ beginnt.

Text-PDFs gelten **immer als Eingangsbelege** (Eingangsrechnung bzw. -gutschrift) und immer als Euro-Belege,
außer bei den Beträgen steht eine andere Währung (z. B. `CHF`).

---

## 4. Die Regeldatei pflegen

Je Mandant gibt es **eine Regeldatei** (`regeln.json`). Darin steht, wer der Mandant ist,
welche Lieferanten und Kunden er hat, auf welche Konten gebucht wird und welche
Steuercodes Ihre Kanzlei in BMD verwendet. Eine ausführlich kommentierte Vorlage liegt in
[`beispiele/regeln.kommentiert.json`](beispiele/regeln.kommentiert.json).
Kopieren Sie sie und passen Sie sie an.

Die Datei ist eine JSON-Textdatei. Sie können sie mit jedem Texteditor bearbeiten
(Windows: Editor/Notepad, besser Notepad++). Speichern Sie sie als **UTF-8**. Typische Fehler,
die zu einer Fehlermeldung führen:

- Texte müssen in `"doppelten Anführungszeichen"` stehen.
- Zwischen zwei Einträgen steht ein Komma, **nach dem letzten Eintrag keines**.
- Klammern `{ }` und `[ ]` müssen paarweise auftreten.

JSON kennt keine Kommentare. Schlüssel, die das Werkzeug nicht kennt (z. B. alle,
die mit `_` beginnen), werden einfach überlesen. Die Vorlage nutzt das für Erklärungen.

### Aufbau

```json
{
  "mandant": {"name": "Muster Handels GmbH", "uid": "ATU12345678"},
  "buchsymbole": {"ER": "ER", "EG": "EG", "AR": "AR", "AG": "AG"},
  "belegnr_start": {"ER": 1, "EG": 1, "AR": 1, "AG": 1},
  "steuercodes": {"vorsteuer": "2", "umsatzsteuer": "1", "ig_erwerb": "9", "reverse_charge": "19", "steuerfrei": ""},
  "steuersaetze": [20, 13, 10, 0],
  "eigenverbrauch_prozent": 20,
  "partner": [
    {"uid": "ATU87654321", "name": "Papier & Co KG", "konto": "33001", "gkonto": "7600",
     "steuerfall": "inland",
     "stichworte": [{"enthaelt": "toner", "gkonto": "7610"}]}
  ]
}
```

| Schlüssel | Pflicht? | Bedeutung |
|---|---|---|
| `mandant.uid` | ja | UID des Mandanten. Stellt der Mandant den Beleg aus, ist er eine **Ausgangsrechnung**, sonst eine **Eingangsrechnung**. |
| `mandant.name` | nein | nur zur Orientierung |
| `buchsymbole` | ja | Buchungssymbol in BMD je Belegart: `ER` Eingangsrechnung, `EG` Eingangsgutschrift, `AR` Ausgangsrechnung, `AG` Ausgangsgutschrift. Fehlt eine Belegart, wird ihr Kürzel verwendet. |
| `belegnr_start` | nein (Standard 1) | erste Belegnummer je Belegart in diesem Lauf, z. B. die nächste freie Nummer im BMD-Buchungskreis |
| `steuercodes` | ja | Ihre BMD-Steuercodes je Steuerfall (siehe unten) |
| `steuersaetze` | ja | Sätze, die automatisch gebucht werden dürfen. Alles andere ist unklar. |
| `eigenverbrauch_prozent` | nein (Standard 20) | Satz der Erwerbsteuer bei ig. Erwerb und Reverse Charge |
| `partner` | ja (darf `[]` sein) | Lieferanten und Kunden |

### Partner (Lieferanten und Kunden)

| Feld | Bedeutung |
|---|---|
| `uid` | UID-Nummer. Leerzeichen und Kleinschreibung sind egal (`atu 8765 4321` = `ATU87654321`). |
| `name` | Name, genau wie auf der Rechnung (Groß-/Kleinschreibung und Leerzeichen am Rand egal). Er steht auch im Buchungstext. |
| `konto` | Personenkonto: Kreditor (Lieferant) bzw. Debitor (Kunde). **Muss in BMD angelegt sein.** |
| `gkonto` | Standard-Sachkonto: Aufwand (Lieferant) bzw. Erlös (Kunde) |
| `steuerfall` | `inland` (Standard), `ig_erwerb` oder `reverse_charge`. Gilt nur für Eingangsrechnungen. |
| `stichworte` | nur für E-Rechnungen (XML): `{"enthaelt": "toner", "gkonto": "7610"}`. Enthält ein Positionstext das Stichwort (Groß-/Kleinschreibung egal), wird diese Position auf das angegebene Konto gebucht. **Die erste passende Regel gewinnt.** Spezielles also vor Allgemeinem eintragen. |

**So wird der Partner gefunden:** Steht im Beleg eine UID, wird **nur über die UID**
gesucht. Nur wenn der Beleg keine UID hat (z. B. Kleinunternehmer, Privatkunde, ebInterface-Ersatz-UID
`00000000`), wird über den Namen gesucht. Einen Partner ohne UID in der Regeldatei
legen Sie also nur für Belege ohne UID an. Text-PDFs brauchen immer eine UID.

**Ein Beleg, mehrere Konten:** Eine E-Rechnung wird je Kombination aus Sachkonto und
Steuersatz in eine eigene Zeile aufgeteilt (Splitbuchung). Beispiel `Papier & Co`:
Papier → 7600, Toner → 7610, Fachbuch (10 %) → 7650.

### Steuercodes und Steuerfälle

Die Steuercodes sind kanzleispezifisch. Tragen Sie die Codes ein, die in Ihrer BMD-Installation
für diese Fälle hinterlegt sind:

| Schlüssel | Wann | Prozent in der Buchung | Steuer in der Buchung |
|---|---|---|---|
| `vorsteuer` | Eingangsrechnung, Partner `inland`, Satz > 0 | Satz laut Beleg | Steuer laut Beleg |
| `umsatzsteuer` | Ausgangsrechnung, Satz > 0 | Satz laut Beleg | Steuer laut Beleg |
| `steuerfrei` | Satz 0 bei Partner `inland` oder bei Ausgangsrechnungen | `0` | `0,00` |
| `ig_erwerb` | Eingangsrechnung, Partner `ig_erwerb`, Rechnung ohne Steuer | `eigenverbrauch_prozent` | Netto × Satz |
| `reverse_charge` | Eingangsrechnung, Partner `reverse_charge`, Rechnung ohne Steuer | `eigenverbrauch_prozent` | Netto × Satz |

- Steht als Code `""` (leer), wird die Zeile **ohne** Steuercode, Prozent und Steuer übergeben.
  Das passt z. B. für steuerfreie Umsätze, wenn Ihr BMD dafür keinen Code braucht.
- Fehlt ein Schlüssel ganz, bucht das Werkzeug Belege mit diesem Steuerfall nicht
  (`STEUERSATZ_UNBEKANNT`), statt ohne Steuer zu buchen.

**Lieferanten aus dem Ausland:** Ein Lieferant mit ausländischer UID, der ohne
Umsatzsteuer fakturiert, muss als `ig_erwerb` oder `reverse_charge` eingetragen sein. Steht er auf
`inland`, landet die Rechnung in der Unklar-Liste. Umgekehrt landet eine Rechnung
mit Umsatzsteuer von einem Partner mit `ig_erwerb`/`reverse_charge` ebenfalls dort.

---

## 5. Was in der Buchungsdatei steht

`buchungen.csv`: Windows-1252 (ANSI), Semikolon, Zeilenende CRLF, erste Zeile = Feldnamen.

| Feld | Inhalt |
|---|---|
| `satzart` | immer `0` (normale FIBU-Buchung) |
| `konto` | Personenkonto des Partners |
| `gkonto` | Sachkonto der Zeile |
| `belegnr` | fortlaufend je Belegart ab `belegnr_start` |
| `belegdatum`, `buchdatum` | Rechnungsdatum `TT.MM.JJJJ` |
| `buchsymbol`, `buchcode` | Symbol laut Regeldatei; Buchcode `2` bei ER/EG, `1` bei AR/AG |
| `prozent`, `steuercode`, `steuer` | siehe Steuerfälle |
| `betrag` | Bruttobetrag der Zeile (bei ig. Erwerb/Reverse Charge: Netto) |
| `text` | `<Partnername> <Rechnungsnummer>`, höchstens 40 Zeichen |
| `extbelegnr` | Rechnungsnummer des Belegs (nur Buchstaben, Ziffern und `- / . _`, max. 35 Zeichen) |
| `gegenbuchkz`, `verbuchkz` | immer `E` und `A` |
| `skontopz`, `skontotage` | Skonto aus der E-Rechnung (z. B. `2` und `14`), sonst leer |
| `dokument` | Dateiname des Belegs |

**Vorzeichen:** Eingangsrechnung: Betrag negativ, Steuer positiv. Eingangsgutschrift: umgekehrt.
Ausgangsrechnung: Betrag positiv, Steuer negativ. Ausgangsgutschrift: umgekehrt.

**Reihenfolge:** erst alle ER, dann EG, AR, AG; darin nach Datum, dann Rechnungsnummer, dann Dateiname.

Beispiel (Eingangsrechnung über 768,00 € brutto, 20 % USt):

```
0;33003;7300;3;10.11.2026;10.11.2026;ER;2;20;2;-768,00;128,00;Reinigung Blitzblank GmbH BB-26-0412;;BB-26-0412;E;A;;;blitzblank_2026-11.pdf
```

---

## 6. Import in BMD NTCS

BMD veröffentlicht keine aktuelle Beschreibung seines Buchungsimports. Das Dateiformat folgt dem,
worin öffentliche Quellen übereinstimmen (Feldnamen wie im BMD-Standard: `satzart`, `konto`,
`gkonto`, `belegnr`, …). **Machen Sie den ersten Import bitte in einem Testmandanten oder einer
Kopie** und prüfen Sie das Ergebnis, bevor Sie echte Mandanten so buchen.

Vorgehen (Menünamen können je nach BMD-Version leicht abweichen):

1. **Personenkonten anlegen:** Alle `konto`-Nummern aus der Regeldatei müssen in BMD
   als Kreditor/Debitor existieren, alle `gkonto` als Sachkonto.
2. **Importmodell einmal einrichten:** FIBU → *Buchen* → *Import Buchungen*. Firma und
   Buchhaltung wählen, ein Importmodell anlegen (Kennzeichen „FIBU-bezogen“), Dateityp
   CSV, Trennzeichen Semikolon, Zeichensatz ANSI/Windows-1252, erste Zeile = Feldnamen.
   Die Spalten heißen wie die BMD-Felder und werden normalerweise automatisch zugeordnet.
   Prüfen Sie die Zuordnung einmal.
3. **Empfohlen: über die Vorerfassung importieren** (*Buchen* → *Vorerfassung Buchungen* →
   *Extras* → *Import Buchungen*). Dann sehen Sie die Buchungen vor dem Verbuchen und
   können sie dort kontrollieren und verbuchen.
4. **Belegnummern:** Stellen Sie `belegnr_start` in der Regeldatei vor dem Lauf auf die
   nächste freie Nummer je Buchungskreis, damit sich nichts überschneidet.
5. **Belegdateien:** Das Feld `dokument` enthält nur den Dateinamen. Wenn BMD die Belege
   verknüpfen soll, legen Sie die Dateien in den im Importmodell hinterlegten Belegordner.
   Oder Sie ordnen die Spalte dort nicht zu.

---

## 7. Die Unklar-Liste: Gründe und was zu tun ist

`unklar.csv` (UTF-8, Semikolon) hat die Spalten `datei;grund;hinweis`. Ein Beleg in
dieser Liste steht **nie** in der Buchungsdatei. Treffen mehrere Gründe zu, steht der
erste aus dieser Tabelle:

| Grund | Bedeutung | Was tun? |
|---|---|---|
| `NICHT_LESBAR` | Datei ist kaputt, kein unterstütztes XML (z. B. UBL, ebInterface 4.x), ein PDF ohne Text (Scan), verschlüsselt, oder eine Belegart, die nicht automatisch gebucht wird (z. B. ebInterface „FinalSettlement“, CII-Typ 384 Korrekturrechnung) | Beleg selbst buchen; ggf. beim Lieferanten eine E-Rechnung anfordern |
| `PFLICHTFELD_FEHLT` | Rechnungsnummer, Rechnungsdatum, Gesamtbetrag oder Partner (UID und Name) fehlt bzw. ist ungültig. Bei Text-PDFs: keine UID außer der des Mandanten gefunden, oder die Bezeichner weichen vom üblichen Wortlaut ab | Beleg ansehen und selbst buchen |
| `WAEHRUNG` | Beleg lautet nicht auf Euro (oder nennt keine Währung) | selbst buchen (Kurs!) |
| `SUMME_STIMMT_NICHT` | Netto + Steuer ≠ Gesamtbetrag (mehr als 1 Cent), Steuer passt nicht zum Satz, Positionen ergeben nicht die Steuersumme (z. B. Rabatte oder Zuschläge auf Belegebene), negative Summen, oder die Beträge im PDF sind nicht eindeutig (z. B. Gesamtbetrag und abweichender Zahlbetrag nach Anzahlung) | Rechnung prüfen, ggf. beim Lieferanten reklamieren; selbst buchen |
| `STEUERSATZ_UNBEKANNT` | Ein Steuersatz steht nicht in `steuersaetze`; oder Partner ist `ig_erwerb`/`reverse_charge`, aber die Rechnung weist Steuer aus; oder ausländischer Lieferant ohne Steuer, aber als `inland` eingetragen; oder in `steuercodes` fehlt der nötige Schlüssel bzw. der `steuerfall` ist falsch geschrieben | steuerliche Beurteilung; ggf. Regeldatei korrigieren |
| `PARTNER_UNBEKANNT` | Kein Partner der Regeldatei passt (UID unbekannt; ohne UID: Name unbekannt) | Partner in der Regeldatei ergänzen (und in BMD anlegen), neu umwandeln |
| `KONTO_UNBEKANNT` | Beim Partner fehlt `konto`, oder für eine Position ergibt sich kein Sachkonto (kein `gkonto` beim Partner und kein passendes Stichwort) | Regeldatei ergänzen |
| `DUPLIKAT` | Gleicher Partner und gleiche Rechnungsnummer wie ein Beleg, der in diesem Lauf schon gebucht wurde (gebucht wird der Beleg mit dem alphabetisch kleineren Dateinamen) | prüfen, ob die Rechnung doppelt geschickt wurde; meist einfach löschen |

---

## 8. Was das Werkzeug nicht kann

- **Keine Texterkennung (OCR).** Gescannte PDFs ohne Textebene werden nicht gelesen.
- **Text-PDFs nur mit üblichem Wortlaut** (Abschnitt 3). Ungewöhnliche Rechnungslayouts,
  andere Bezeichner („Summe“, „Endbetrag“, „Re.-Nr.“) oder Werte in einer eigenen Zeile unter dem Bezeichner
  führen zur Unklar-Liste. Positionen und Skonto werden aus Text-PDFs nicht gelesen. Stichworte gelten dort nicht,
  es wird immer auf das `gkonto` des Partners gebucht.
- **Text-PDFs sind immer Eingangsbelege.** Eigene Ausgangsrechnungen des Mandanten bitte als E-Rechnung
  (ebInterface/ZUGFeRD) einlesen oder selbst buchen.
- **Keine Fremdwährungen**, keine Anzahlungs-, Teil- oder Schlussrechnungen, keine Rabatte und Zuschläge auf Belegebene
  (diese landen in der Unklar-Liste).
- **Keine Kostenstellen** (`kost` bleibt leer), keine Fälligkeiten außer Skonto, keine OP-Nummern.
- **Keine Prüfung gegen BMD:** Ob Konten existieren, ob ein Beleg schon in BMD gebucht ist oder ob die
  Belegnummer frei ist, weiß das Werkzeug nicht.
- **Keine steuerliche Beurteilung:** Das Werkzeug wendet nur die Regeln an, die Sie hinterlegen. Ob ein
  Lieferant wirklich ig. Erwerb ist oder ein Steuersatz stimmt, beurteilen Sie.
- **Kein Ersatz für einen Testimport:** Ob Ihre BMD-Installation die Datei ohne Nacharbeit einliest, zeigt erst ein Testimport.

---

## 9. Entscheidungen, die wir für Sie getroffen haben

Wo `docs/FORMAT.md` etwas offen lässt, haben wir uns im Zweifel für **„nicht buchen“** entschieden:

1. **Partnersuche:** Hat der Beleg eine UID, wird nur über die UID gesucht. Passt sie zu keinem Partner, ist der Beleg
   `PARTNER_UNBEKANNT`, auch wenn der Name passen würde. Gleicher Name mit anderer UID kann ein anderes Unternehmen sein.
2. **Währung:** Eine fehlende Währungsangabe in einer E-Rechnung ergibt `WAEHRUNG`. Der Code wird genau geprüft (`EUR`, nicht `eur`).
3. **Negative Summen** (z. B. eine „Rechnung“ mit Minusbeträgen statt einer Gutschrift) ergeben `SUMME_STIMMT_NICHT`.
   Einzelne negative Positionen (Rabattzeilen) sind erlaubt, wenn die Summen stimmen.
4. **Mehrdeutige Beträge im Text-PDF:** Gibt es mehrere verschiedene Gesamtbeträge (z. B. Gesamtbetrag und Zahlbetrag nach
   Anzahlung) oder lassen sich Netto und Steuer nicht eindeutig einem Satz zuordnen, ist der Beleg `SUMME_STIMMT_NICHT`.
   Fehlt die Netto-/Steueraufteilung ganz (nur ein Gesamtbetrag), ebenso. Hat ein Text-PDF eine Nettozeile, aber keine Steuerzeile,
   gilt es als Beleg mit 0 % (nur wenn Netto = Gesamtbetrag ist, wird er gebucht).
5. **Rechnungsnummer im Text-PDF** muss mindestens eine Ziffer enthalten. Bezeichner am Zeilenanfang haben Vorrang vor
   Bezeichnern mitten im Satz.
6. **Ungültiges Datum** (z. B. 31.02.) gilt als fehlend (`PFLICHTFELD_FEHLT`). Ebenso eine Rechnungsnummer, von der nach
   dem Bereinigen für `extbelegnr` nichts übrig bleibt.
7. **Fehlender Schlüssel in `steuercodes`** führt nicht zum Abbruch. Belege, die diesen Steuerfall brauchen, werden mit
   `STEUERSATZ_UNBEKANNT` nicht gebucht. Ein falsch geschriebener `steuerfall` beim Partner ebenso.
8. **Steuersatz fehlt in der E-Rechnung:** CII-Steuerkategorien ohne Satz
   (`E`, `AE`, `K`, `G`, `O`, `Z`) gelten als 0 %. Ein fehlender Satz bei anderen Kategorien ergibt `STEUERSATZ_UNBEKANNT`.
9. **Zeilen einer Splitbuchung** ergeben in Summe genau Netto und Steuer der Steuerzusammenfassung des Belegs.
   Rundungscents erhält die letzte Zeile eines Steuersatzes.
10. **Skonto in Wochen** (CII `unitCode="WEE"`) wird in Tage umgerechnet. Andere Einheiten werden nicht übernommen.
11. **Sicherheit:** XML-Dateien mit Entity-Deklarationen werden nicht gelesen (`NICHT_LESBAR`). Echte Rechnungen enthalten so etwas nie.
12. **Beträge mit Leerzeichen-Trennzeichen** oder ohne zwei Nachkommastellen werden im Text-PDF nicht als Betrag erkannt.

---

## 10. Für Technikinteressierte: Tests

```
python3 -m pip install pypdf pytest
python3 -m pytest -q tests        # 140 passed
```

Die Tests prüfen u. a., dass die Beispiele byte-genau die erwartete Ausgabe ergeben, dass jeder Grund der
Unklar-Liste ausgelöst wird, dass ein unklarer Beleg nie gebucht wird, und das Verhalten bei kaputten Dateien und
Regeldateien. Testbelege werden in `tests/belegbau.py` (XML) und `tests/pdfbau.py` (PDF) erzeugt. Alle Daten sind erfunden.

Aufbau des Pakets `bmdbruecke/`:

| Datei | Aufgabe |
|---|---|
| `cli.py` | Aufruf, Ordner lesen, Duplikate, Dateien schreiben |
| `xmlbeleg.py` | ebInterface 5.0/6.1 und CII lesen |
| `pdfbeleg.py` | ZUGFeRD-PDF und Text-PDF lesen |
| `regeln.py` | Regeldatei laden und prüfen |
| `verarbeitung.py` | Prüfungen (Unklar-Gründe) und Buchungszeilen |
| `ausgabe.py` | `buchungen.csv` und `unklar.csv` schreiben |

---

Lizenz: MIT, siehe [LICENSE](LICENSE).
