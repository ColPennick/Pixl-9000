# ADR 0009: Datenmigration und Rückwärtskompatibilität

## Status

Akzeptiert. Umgesetzt.

## Kontext

Die Datendateien enthalten Verwarnungen, Tempbans, Reminder und Custom Commands. Ein Verlust oder ein Format-Bruch wäre nicht rückholbar, wenn kein Backup existiert.

## Betrachtete Optionen

1. Datenformat bei Änderungen überschreiben
2. Migration mit Backup und ohne Löschung alter Daten
3. Versionierte Migration mit Schemaversion im Dokument

## Entscheidung

Option 2 mit Ansatz aus Option 3 für neue Dateien.

- Vor jedem Schreiben einer Bestandsdatei wird ein Backup mit `backup_file` erzeugt.
- Fehlende Felder in alten Datensätzen werden beim Laden mit Standardwerten ergänzt. Vorhandene Werte werden nicht überschrieben.
- Ungültiges JSON führt zu `PersistenceError` mit verständlicher Meldung.
- Gelöschte Verwarnungen bleiben inaktiv und werden nicht reaktiviert.
- Migrationen sind wiederholbar, da fehlende Felder nur mit `setdefault` ergänzt werden.

## Begründung

Bestandsdaten sind das wichtigste Gut. Backup vor Schreiben und tolerantes Laden schützen gegen Abbrüche und alte Formate.

## Konsequenzen

Positiv:
- Auch bei Fehlern bleibt der letzte gute Stand erhalten
- Alte Datensätze laufen ohne manuelle Umwandlung weiter

Negativ:
- Backups brauchen Speicherplatz und müssen von Hand aufgeräumt werden
- Ergänzte Standardwerte müssen bei jeder Schemaänderung bedacht werden
