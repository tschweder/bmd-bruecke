"""Minimaler PDF-Erzeuger für Tests (Helvetica, WinAnsi, optional eingebettete Datei)."""

from __future__ import annotations


def _pdf_text(text: str) -> bytes:
    roh = text.encode("cp1252")
    return roh.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def baue_pdf(zeilen: list, anhang: tuple[str, bytes] | None = None) -> bytes:
    """zeilen: Liste von Text oder Liste von (x, Text)-Stücken je Zeile."""
    inhalt = []
    y = 800
    for zeile in zeilen:
        stuecke = [(50, zeile)] if isinstance(zeile, str) else zeile
        for x, text in stuecke:
            inhalt.append(b"BT /F1 10 Tf %d %d Td (" % (x, y) + _pdf_text(text) + b") Tj ET")
        y -= 15
    strom = b"\n".join(inhalt)

    objekte: list[bytes] = []
    katalog = b"<< /Type /Catalog /Pages 2 0 R"
    if anhang:
        name = anhang[0].encode("ascii")
        katalog += b" /Names << /EmbeddedFiles << /Names [(" + name + b") 7 0 R] >> >>"
    katalog += b" >>"
    objekte.append(katalog)
    objekte.append(b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    objekte.append(
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>"
    )
    objekte.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    objekte.append(b"<< /Length %d >>\nstream\n" % len(strom) + strom + b"\nendstream")
    if anhang:
        objekte.append(b"<< /Type /Metadata >>")  # Platzhalter für Objekt 6
        name = anhang[0].encode("ascii")
        objekte.append(b"<< /Type /Filespec /F (" + name + b") /UF (" + name + b") /EF << /F 8 0 R >> >>")
        daten = anhang[1]
        objekte.append(
            b"<< /Type /EmbeddedFile /Subtype /text#2Fxml /Length %d >>\nstream\n" % len(daten)
            + daten
            + b"\nendstream"
        )

    aus = bytearray(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for i, obj in enumerate(objekte, start=1):
        offsets.append(len(aus))
        aus += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    xref = len(aus)
    aus += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objekte) + 1)
    for off in offsets:
        aus += b"%010d 00000 n \n" % off
    aus += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objekte) + 1, xref)
    return bytes(aus)


def rechnung_pdf(
    *,
    kopf: str = "Testlieferant GmbH",
    uid: str | None = "UID: ATU34567810",
    titel: str = "RECHNUNG",
    nummer: str | None = "Rechnungsnummer: T-1",
    datum: str | None = "Rechnungsdatum: 10.11.2026",
    betraege: list | None = None,
    extra: list | None = None,
) -> bytes:
    zeilen: list = [kopf, "Teststraße 1, 1010 Wien"]
    if uid:
        zeilen.append(uid)
    zeilen += ["An", "Muster Handels GmbH", "Ihre UID-Nummer: ATU12345678", titel]
    if nummer:
        zeilen.append(nummer)
    if datum:
        zeilen.append(datum)
    zeilen += ["Pos Bezeichnung Betrag", "1 Leistung 100,00 €"]
    if betraege is None:
        betraege = ["Nettobetrag 100,00 €", "USt 20 % 20,00 €", "Gesamtbetrag 120,00 €"]
    zeilen += betraege
    zeilen += extra or []
    return baue_pdf(zeilen)
