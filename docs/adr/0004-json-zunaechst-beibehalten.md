# ADR 0004: JSON zunächst beibehalten

## Status

Akzeptiert. Umgesetzt.

## Kontext

Die Bestandsdaten (`bot_data.json`, `moderation_data.json`) enthalten reale Nutzerdaten wie Verwarnungen, Tempbans und Reminder. Ein Speicherwechsel birgt Datenverlustrisiken. Der Bot läuft auf einem Server mit einem Prozess.

## Betrachtete Optionen

1. Sofortiger Wechsel auf SQLite
2. JSON beibehalten, aber hinter Stores kapseln
3. JSON beibehalten und Speicherformat unverändert lassen

## Entscheidung

Option 2. Alle Daten werden über `DocumentStore` gelesen und geschrieben. Die Bestandsdateien bleiben unverändert. Neue Features bekommen jeweils eine eigene JSON-Datei, registriert in `feature_stores.py`.

Der `DocumentStore` bietet `.data` und `transaction()`. Bei einer Exception im Block wird der Zustand auf den letzten gespeicherten Stand zurückgesetzt. Schreibvorgänge laufen über `write_json_atomic` (temporäre Datei im selben Ordner, dann Ersetzen).

## Begründung

Ein einzelner Bot-Prozess braucht keine Datenbankserver. JSON ist im Betrieb lesbar und sichtbar sicherbar. Die Kapselung hinter Stores hält einen späteren Wechsel auf SQLite (ADR 0005) lokal.

## Konsequenzen

Positiv:
- Keine Migration der Bestandsdaten nötig
- Backups sind einfache Dateikopien
- Atomare Schreibvorgänge verhindern beschädigte Dateien bei Abbruch

Negativ:
- Kein Transaktionsschutz über mehrere Dateien hinweg
- Große Dateien werden bei jedem Schreiben vollständig neu geschrieben
- Gleichzeitige Schreibzugriffe von mehreren Prozessen sind nicht abgesichert
