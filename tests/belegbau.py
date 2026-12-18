"""Erzeugt Test-Belege (ebInterface 5.0/6.1, CII) aus wenigen Angaben."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from xml.sax.saxutils import escape

MANDANT = ("Muster Handels GmbH", "ATU12345678")


def _d(x) -> Decimal:
    return Decimal(str(x))


def _r(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _steuern_auto(positionen):
    je = {}
    for _, netto, satz in positionen:
        je.setdefault(_d(satz), Decimal(0))
        je[_d(satz)] += _d(netto)
    return [(s, n, _r(n * s / 100)) for s, n in sorted(je.items(), reverse=True)]


def ebinterface(
    *,
    nummer="RE-1",
    datum="2026-11-03",
    art="Invoice",
    waehrung="EUR",
    aussteller=("Papier & Co KG", "ATU87654321"),
    empfaenger=MANDANT,
    positionen=(("Kopierpapier", "100.00", 20),),
    steuern=None,
    brutto=None,
    skonto=None,  # (Prozent, Zahlungsdatum)
    version="6p1",
) -> bytes:
    if steuern is None:
        steuern = _steuern_auto(positionen)
    if brutto is None:
        brutto = sum((_d(n) + _d(t) for _, n, t in steuern), Decimal(0))
    attr = f' DocumentType="{art}"' if art is not None else ""
    attr += f' InvoiceCurrency="{waehrung}"' if waehrung is not None else ""

    def partei(tag, p):
        name, uid = p
        teile = [f"<{tag}>"]
        teile.append(f"<VATIdentificationNumber>{escape(uid or '')}</VATIdentificationNumber>")
        teile.append(f"<Address><Name>{escape(name or '')}</Name><Town>Wien</Town><ZIP>1010</ZIP>"
                     f'<Country CountryCode="AT">Österreich</Country></Address>')
        teile.append(f"</{tag}>")
        return "".join(teile)

    pos = []
    for i, (text, netto, satz) in enumerate(positionen, start=1):
        pos.append(
            f"<ListLineItem><PositionNumber>{i}</PositionNumber><Description>{escape(text)}</Description>"
            f'<Quantity Unit="STK">1</Quantity><UnitPrice>{netto}</UnitPrice>'
            f'<TaxItem><TaxableAmount>{netto}</TaxableAmount><TaxPercent TaxCategoryCode="S">{satz}</TaxPercent></TaxItem>'
            f"<LineItemAmount>{netto}</LineItemAmount></ListLineItem>"
        )
    tax = "".join(
        f'<TaxItem><TaxableAmount>{n}</TaxableAmount><TaxPercent TaxCategoryCode="S">{s}</TaxPercent>'
        f"<TaxAmount>{t}</TaxAmount></TaxItem>"
        for s, n, t in steuern
    )
    zahlung = "<PaymentConditions><DueDate>2026-12-31</DueDate>"
    if skonto:
        zahlung += f"<Discount><PaymentDate>{skonto[1]}</PaymentDate><Percentage>{skonto[0]}</Percentage></Discount>"
    zahlung += "</PaymentConditions>"
    xml = (
        f'<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<Invoice xmlns="http://www.ebinterface.at/schema/{version}/" GeneratingSystem="Test"{attr}>'
        f"<InvoiceNumber>{escape(nummer or '')}</InvoiceNumber><InvoiceDate>{datum or ''}</InvoiceDate>"
        f"{partei('Biller', aussteller)}{partei('InvoiceRecipient', empfaenger)}"
        f"<Details><ItemList>{''.join(pos)}</ItemList></Details>"
        f"<Tax>{tax}</Tax><TotalGrossAmount>{brutto}</TotalGrossAmount><PayableAmount>{brutto}</PayableAmount>"
        f"{zahlung}</Invoice>"
    )
    return xml.encode("utf-8")


def cii(
    *,
    nummer="CII-1",
    datum="20261105",
    typ="380",
    waehrung="EUR",
    aussteller=("Elektro Gruber e.U.", "ATU23456781"),
    empfaenger=MANDANT,
    positionen=(("Material", "100.00", 20),),
    steuern=None,
    brutto=None,
    skonto=None,  # (Prozent, Tage)
) -> bytes:
    if steuern is None:
        steuern = _steuern_auto(positionen)
    if brutto is None:
        brutto = sum((_d(n) + _d(t) for _, n, t in steuern), Decimal(0))

    def partei(tag, p):
        name, uid = p
        teile = [f"<ram:{tag}>"]
        if name is not None:
            teile.append(f"<ram:Name>{escape(name)}</ram:Name>")
        if uid is not None:
            teile.append(f'<ram:SpecifiedTaxRegistration><ram:ID schemeID="VA">{uid}</ram:ID></ram:SpecifiedTaxRegistration>')
        teile.append(f"</ram:{tag}>")
        return "".join(teile)

    pos = "".join(
        f"<ram:IncludedSupplyChainTradeLineItem><ram:AssociatedDocumentLineDocument><ram:LineID>{i}</ram:LineID>"
        f"</ram:AssociatedDocumentLineDocument><ram:SpecifiedTradeProduct><ram:Name>{escape(text)}</ram:Name>"
        f"</ram:SpecifiedTradeProduct><ram:SpecifiedLineTradeSettlement><ram:ApplicableTradeTax>"
        f"<ram:TypeCode>VAT</ram:TypeCode><ram:CategoryCode>{'S' if _d(satz) else 'E'}</ram:CategoryCode>"
        f"<ram:RateApplicablePercent>{satz}</ram:RateApplicablePercent></ram:ApplicableTradeTax>"
        f"<ram:SpecifiedTradeSettlementLineMonetarySummation><ram:LineTotalAmount>{netto}</ram:LineTotalAmount>"
        f"</ram:SpecifiedTradeSettlementLineMonetarySummation></ram:SpecifiedLineTradeSettlement>"
        f"</ram:IncludedSupplyChainTradeLineItem>"
        for i, (text, netto, satz) in enumerate(positionen, start=1)
    )
    tax = "".join(
        f"<ram:ApplicableTradeTax><ram:CalculatedAmount>{t}</ram:CalculatedAmount><ram:TypeCode>VAT</ram:TypeCode>"
        f"<ram:BasisAmount>{n}</ram:BasisAmount><ram:CategoryCode>{'S' if _d(s) else 'E'}</ram:CategoryCode>"
        f"<ram:RateApplicablePercent>{s}</ram:RateApplicablePercent></ram:ApplicableTradeTax>"
        for s, n, t in steuern
    )
    terms = "<ram:SpecifiedTradePaymentTerms><ram:Description>Zahlbar binnen 30 Tagen</ram:Description>"
    if skonto:
        terms += (
            f'<ram:ApplicableTradePaymentDiscountTerms><ram:BasisPeriodMeasure unitCode="DAY">{skonto[1]}'
            f"</ram:BasisPeriodMeasure><ram:CalculationPercent>{skonto[0]}</ram:CalculationPercent>"
            f"</ram:ApplicableTradePaymentDiscountTerms>"
        )
    terms += "</ram:SpecifiedTradePaymentTerms>"
    waehrung_xml = f"<ram:InvoiceCurrencyCode>{waehrung}</ram:InvoiceCurrencyCode>" if waehrung else ""
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rsm:CrossIndustryInvoice xmlns:rsm="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100" '
        'xmlns:ram="urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100" '
        'xmlns:udt="urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100">'
        "<rsm:ExchangedDocument>"
        f"<ram:ID>{escape(nummer or '')}</ram:ID><ram:TypeCode>{typ}</ram:TypeCode>"
        f'<ram:IssueDateTime><udt:DateTimeString format="102">{datum or ""}</udt:DateTimeString></ram:IssueDateTime>'
        "</rsm:ExchangedDocument><rsm:SupplyChainTradeTransaction>"
        f"{pos}<ram:ApplicableHeaderTradeAgreement>{partei('SellerTradeParty', aussteller)}"
        f"{partei('BuyerTradeParty', empfaenger)}</ram:ApplicableHeaderTradeAgreement>"
        f"<ram:ApplicableHeaderTradeSettlement>{waehrung_xml}{tax}{terms}"
        f"<ram:SpecifiedTradeSettlementHeaderMonetarySummation><ram:GrandTotalAmount>{brutto}</ram:GrandTotalAmount>"
        "</ram:SpecifiedTradeSettlementHeaderMonetarySummation></ram:ApplicableHeaderTradeSettlement>"
        "</rsm:SupplyChainTradeTransaction></rsm:CrossIndustryInvoice>"
    )
    return xml.encode("utf-8")
