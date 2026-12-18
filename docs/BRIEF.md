# Auftrag: „bmd-bruecke“ — Belege automatisch nach BMD NTCS

Ich bin selbstständiger Buchhalter in Österreich und arbeite mit BMD NTCS.
Meine Mandanten schicken mir Rechnungen als E-Rechnung (ebInterface,
ZUGFeRD/Factur-X) und als PDF. Heute tippe ich jede Buchung ab. Es gibt
Software, die Belege automatisch erfasst, kontiert und an BMD übergibt, aber
die kostet rund 900 € im Monat. Das kann ich mir nicht leisten.

Baut mir ein Werkzeug, das einen Ordner mit Belegen liest und daraus eine
Datei macht, die ich in BMD NTCS über den Buchungsimport einlesen kann.
Was es nicht sicher weiß, soll es **nicht buchen**, sondern mir in einer
Liste zeigen, mit dem Grund. Eine falsche Buchung ist für mich viel
schlimmer als ein Beleg, den ich selbst ansehen muss.

## Was ich brauche

1. Ein Kommandozeilen-Werkzeug `bmdbruecke` in Python 3.12 (nur
   Standardbibliothek und `pypdf`), das genau so arbeitet, wie
   `docs/FORMAT.md` es festlegt: Aufruf, Eingabearten, Regeldatei, die
   Buchungsdatei und die Liste der unklaren Belege. `docs/FORMAT.md` ist
   verbindlich.
2. Es läuft ohne Internet und ohne KI-Dienst: gleiche Belege, gleiche Datei.
   Der Betrieb kostet mich nichts.
3. Eine Regeldatei je Mandant, die ich selbst pflegen kann (Partner, Konten,
   Stichworte, Steuercodes), und eine kommentierte Beispiel-Regeldatei.
4. Eine deutsche Anleitung `README.md` für mich als Buchhalter: Wie richte
   ich es ein, wie pflege ich die Regeln, wie importiere ich die Datei in
   BMD, was bedeuten die Gründe in der Unklar-Liste, was kann das Werkzeug
   nicht.
5. Automatische Tests, die zeigen, dass es stimmt.

## Was beiliegt

- `docs/FORMAT.md` — der verbindliche Vertrag.
- `beispiele/` — sechs Belege (`belege/`), eine Regeldatei (`regeln.json`)
  und die erwartete Ausgabe (`erwartet/buchungen.csv`, `erwartet/unklar.csv`).
  Euer Werkzeug muss für diese Belege genau diese beiden Dateien erzeugen.

## Wie ich es abnehme

Ich prüfe mit einem zweiten, größeren Satz Belege, den ihr nicht kennt:
dieselben Eingabearten und dieselben Regeln aus `docs/FORMAT.md`, aber
andere Lieferanten, Beträge, Steuerfälle, Schreibweisen und auch kaputte
Dateien. Geprüft wird Zeile für Zeile; ein Beleg, der gebucht wird, obwohl
er unklar sein müsste, zählt dreifach gegen euch.

## Rahmen

- Ihr dürft im Internet recherchieren (ebInterface, ZUGFeRD/Factur-X,
  BMD-Buchungsimport, österreichische Umsatzsteuer). Wo eine Quelle
  `docs/FORMAT.md` widerspricht, gilt `docs/FORMAT.md`.
- Keine weiteren Abhängigkeiten, keine echten Mandantendaten, keine Dienste.
- Das Paket heißt `bmdbruecke` und liegt im Wurzelverzeichnis des
  Repositories; die Tests laufen mit `python3 -m pytest -q tests`.
- Wenn etwas unklar ist: entscheidet im Sinn dieses Auftrags und schreibt
  die Entscheidung in die Anleitung.
