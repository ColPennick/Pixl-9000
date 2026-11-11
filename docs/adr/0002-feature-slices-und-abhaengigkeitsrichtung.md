# ADR 0002: Feature-Slices und Abhängigkeitsrichtung

## Status

Akzeptiert. Umgesetzt.

## Kontext

Die alte `bot.py` mischte Befehle, Persistenz, Konfiguration und Hintergrundlogik. Änderungen an einem Feature wirkten auf andere Features.

## Betrachtete Optionen

1. Schichten nach Technik (alle Commands, alle Modelle, alle Stores getrennt)
2. Feature-Slices, jedes Feature mit eigenem Domain-, Adapter- und Persistenzteil
3. Feature-Slices mit gemeinsamer Infrastruktur und strikter Abhängigkeitsrichtung

## Entscheidung

Option 3. Pro Feature gibt es:

- `domain/<feature>/rules.py`: reine Regeln auf Daten, ohne discord.py, ohne Dateizugriff
- `features/<feature>/cog.py`: Discord-Adapter
- Eintrag in `infrastructure/persistence/feature_stores.py` mit eigener JSON-Datei

Abhängigkeitsrichtung: `features` darf `domain` und `infrastructure` nutzen. `infrastructure` darf `domain` und `core` nutzen. `domain` importiert nur `core` und die Standardbibliothek. Gemeinsame Bausteine liegen in `domain/common` und `infrastructure/discord`.

## Begründung

Fachregeln wie Dauerparsing, Fallnummern oder Reminder-Status lassen sich ohne Discord-Mocks testen. Ein Feature lässt sich entfernen oder ersetzen, ohne andere Slices zu berühren.

## Konsequenzen

Positiv:
- Fachregeln sind testbar (`tests/unit`)
- Neue Features folgen einem festen Muster

Negativ:
- Domain-Regeln arbeiten auf Dictionaries aus den JSON-Dateien, nicht auf typisierten Modellen. Typisierte Modelle sind ein späterer Schritt, falls die Datenstruktur wächst.
- Die Einhaltung der Abhängigkeitsrichtung wird nur durch Review und Tests geprüft, nicht durch ein Import-Linter-Werkzeug.
