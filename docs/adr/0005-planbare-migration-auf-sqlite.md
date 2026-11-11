# ADR 0005: Planbare Migration auf SQLite

## Status

Vorgeschlagen. Nicht umgesetzt.

## Kontext

Mit wachsender Anzahl an Features (Verwarnungen, Starboard, Giveaways, Tickets, Umfragen) steigt die Datenmenge und die Zahl der Querverweise. JSON stößt bei Abfragen wie "alle offenen Tickets eines Nutzers" an Grenzen. ADR 0004 schließt einen Wechsel bewusst aus, solange er nicht nötig ist.

## Betrachtete Optionen

1. Bei JSON bleiben
2. Sofortiger Wechsel auf SQLite mit Umbau aller Stores
3. Schrittweise Migration je Store, erst nach Stabilisierung der Repository-Abstraktion

## Entscheidung

Option 3, vorerst nur als Plan. Die Schritte:

1. Schema je Feature entwerfen
2. Migrationsskript, das JSON liest und in SQLite schreibt
3. Vor jeder Migration Backup über `backup_file`
4. Dry-Run: Zählen und Prüfen von Datensätzen und Beziehungen ohne Schreiben
5. Vergleich der Zahlen zwischen JSON und SQLite
6. Rollback: JSON bleibt bis zur Bestätigung erhalten
7. JSON-Dateien werden archiviert, nicht gelöscht

## Begründung

Eine Umstellung ohne Stabilisierung würde Bestandsdaten gefährden. Die Store-Schicht ist die Stelle, an der der Austausch ansetzt.

## Konsequenzen

Positiv:
- Kein Datenverlust, da JSON bis zur Bestätigung bleibt
- Jeder Store lässt sich einzeln migrieren

Negativ:
- Übergangsphase mit zwei Speicherformaten
- Der Aufwand ist erst sinnvoll, wenn die Datenmenge oder Abfragen es verlangen
