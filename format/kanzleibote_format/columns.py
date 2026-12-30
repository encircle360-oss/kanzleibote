"""The 125 columns of the booking batch in the DATEV format, format version 13, in their order.

The headings follow the example file of the format description
(https://developer.datev.de/de/file-formats/details/datev-format/getting-started). A column is a text column when its
expression in the field table starts with a quote
(https://developer.datev.de/de/file-formats/details/datev-format/format-description/booking-batch); a text column is
written as "" when empty, any other column as an empty field.
"""

COLUMNS: tuple[tuple[str, bool], ...] = (
	("Umsatz (ohne Soll/Haben-Kz)", False),  # 1
	("Soll/Haben-Kennzeichen", True),  # 2
	("WKZ Umsatz", True),  # 3
	("Kurs", False),  # 4
	("Basis-Umsatz", False),  # 5
	("WKZ Basis-Umsatz", True),  # 6
	("Konto", False),  # 7
	("Gegenkonto (ohne BU-Schlüssel)", False),  # 8
	("BU-Schlüssel", True),  # 9
	("Belegdatum", False),  # 10
	("Belegfeld 1", True),  # 11
	("Belegfeld 2", True),  # 12
	("Skonto", False),  # 13
	("Buchungstext", True),  # 14
	("Postensperre", False),  # 15
	("Diverse Adressnummer", True),  # 16
	("Geschäftspartnerbank", False),  # 17
	("Sachverhalt", False),  # 18
	("Zinssperre", False),  # 19
	("Beleglink", True),  # 20
	("Beleginfo - Art 1", True),  # 21
	("Beleginfo - Inhalt 1", True),  # 22
	("Beleginfo - Art 2", True),  # 23
	("Beleginfo - Inhalt 2", True),  # 24
	("Beleginfo - Art 3", True),  # 25
	("Beleginfo - Inhalt 3", True),  # 26
	("Beleginfo - Art 4", True),  # 27
	("Beleginfo - Inhalt 4", True),  # 28
	("Beleginfo - Art 5", True),  # 29
	("Beleginfo - Inhalt 5", True),  # 30
	("Beleginfo - Art 6", True),  # 31
	("Beleginfo - Inhalt 6", True),  # 32
	("Beleginfo - Art 7", True),  # 33
	("Beleginfo - Inhalt 7", True),  # 34
	("Beleginfo - Art 8", True),  # 35
	("Beleginfo - Inhalt 8", True),  # 36
	("KOST1 - Kostenstelle", True),  # 37
	("KOST2 - Kostenstelle", True),  # 38
	("Kost-Menge", False),  # 39
	("EU-Land u. UStID (Bestimmung)", True),  # 40
	("EU-Steuersatz (Bestimmung)", False),  # 41
	("Abw. Versteuerungsart", True),  # 42
	("Sachverhalt L+L", False),  # 43
	("Funktionsergänzung L+L", False),  # 44
	("BU 49 Hauptfunktionstyp", False),  # 45
	("BU 49 Hauptfunktionsnummer", False),  # 46
	("BU 49 Funktionsergänzung", False),  # 47
	("Zusatzinformation - Art 1", True),  # 48
	("Zusatzinformation- Inhalt 1", True),  # 49
	("Zusatzinformation - Art 2", True),  # 50
	("Zusatzinformation- Inhalt 2", True),  # 51
	("Zusatzinformation - Art 3", True),  # 52
	("Zusatzinformation- Inhalt 3", True),  # 53
	("Zusatzinformation - Art 4", True),  # 54
	("Zusatzinformation- Inhalt 4", True),  # 55
	("Zusatzinformation - Art 5", True),  # 56
	("Zusatzinformation- Inhalt 5", True),  # 57
	("Zusatzinformation - Art 6", True),  # 58
	("Zusatzinformation- Inhalt 6", True),  # 59
	("Zusatzinformation - Art 7", True),  # 60
	("Zusatzinformation- Inhalt 7", True),  # 61
	("Zusatzinformation - Art 8", True),  # 62
	("Zusatzinformation- Inhalt 8", True),  # 63
	("Zusatzinformation - Art 9", True),  # 64
	("Zusatzinformation- Inhalt 9", True),  # 65
	("Zusatzinformation - Art 10", True),  # 66
	("Zusatzinformation- Inhalt 10", True),  # 67
	("Zusatzinformation - Art 11", True),  # 68
	("Zusatzinformation- Inhalt 11", True),  # 69
	("Zusatzinformation - Art 12", True),  # 70
	("Zusatzinformation- Inhalt 12", True),  # 71
	("Zusatzinformation - Art 13", True),  # 72
	("Zusatzinformation- Inhalt 13", True),  # 73
	("Zusatzinformation - Art 14", True),  # 74
	("Zusatzinformation- Inhalt 14", True),  # 75
	("Zusatzinformation - Art 15", True),  # 76
	("Zusatzinformation- Inhalt 15", True),  # 77
	("Zusatzinformation - Art 16", True),  # 78
	("Zusatzinformation- Inhalt 16", True),  # 79
	("Zusatzinformation - Art 17", True),  # 80
	("Zusatzinformation- Inhalt 17", True),  # 81
	("Zusatzinformation - Art 18", True),  # 82
	("Zusatzinformation- Inhalt 18", True),  # 83
	("Zusatzinformation - Art 19", True),  # 84
	("Zusatzinformation- Inhalt 19", True),  # 85
	("Zusatzinformation - Art 20", True),  # 86
	("Zusatzinformation- Inhalt 20", True),  # 87
	("Stück", False),  # 88
	("Gewicht", False),  # 89
	("Zahlweise", False),  # 90
	("Forderungsart", True),  # 91
	("Veranlagungsjahr", False),  # 92
	("Zugeordnete Fälligkeit", False),  # 93
	("Skontotyp", False),  # 94
	("Auftragsnummer", True),  # 95
	("Buchungstyp", True),  # 96
	("USt-Schlüssel (Anzahlungen)", False),  # 97
	("EU-Land (Anzahlungen)", True),  # 98
	("Sachverhalt L+L (Anzahlungen)", False),  # 99
	("EU-Steuersatz (Anzahlungen)", False),  # 100
	("Erlöskonto (Anzahlungen)", False),  # 101
	("Herkunft-Kz", True),  # 102
	("Buchungs GUID", True),  # 103
	("KOST-Datum", False),  # 104
	("SEPA-Mandatsreferenz", True),  # 105
	("Skontosperre", False),  # 106
	("Gesellschaftername", True),  # 107
	("Beteiligtennummer", False),  # 108
	("Identifikationsnummer", True),  # 109
	("Zeichnernummer", True),  # 110
	("Postensperre bis", False),  # 111
	("Bezeichnung SoBil-Sachverhalt", True),  # 112
	("Kennzeichen SoBil-Buchung", False),  # 113
	("Festschreibung", False),  # 114
	("Leistungsdatum", False),  # 115
	("Datum Zuord. Steuerperiode", False),  # 116
	("Fälligkeit", False),  # 117
	("Generalumkehr (GU)", True),  # 118
	("Steuersatz", False),  # 119
	("Land", True),  # 120
	("Abrechnungsreferenz", True),  # 121
	("BVV-Position", False),  # 122
	("EU-Land u. UStID (Ursprung)", True),  # 123
	("EU-Steuersatz (Ursprung)", False),  # 124
	("Abw. Skontokonto", False),  # 125
)
