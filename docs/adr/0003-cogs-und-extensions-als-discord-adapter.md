# ADR 0003: Cogs und Extensions als Discord-Adapter

## Status

Akzeptiert. Umgesetzt.

## Kontext

discord.py gruppiert Befehle in Cogs und lädt sie als Extensions. Ohne klare Regel würden Cogs Geschäftslogik, Dateizugriffe und Discord-Ausgaben vermischen.

## Betrachtete Optionen

1. Geschäftslogik direkt in Cogs
2. Cogs als reine Adapter, Logik in Domain und Infrastruktur
3. Services-Schicht zwischen Cogs und Domain

## Entscheidung

Option 2. Eine Cog macht nur:

- Eingaben aus Interaktionen entgegennehmen und validieren (Typen, `app_commands.Range`, `choices`)
- Domain-Regeln aufrufen und Speichern über den Store mit `transaction()` ausführen
- Ergebnisse über `make_embed`, `respond` und `send_storage_error` ausgeben

Die Liste aller Extensions steht in `FEATURE_EXTENSIONS` in `application.py`. Diese Datei ist die einzige Composition Root. Jede Extension hat eine `setup(bot)`-Funktion.

## Begründung

Eine Service-Schicht zwischen Cog und Domain brächte für die aktuelle Größe nur zusätzlichen Code ohne Nutzen. Die Cogs sind dünn genug, dass die Trennung über Konvention funktioniert.

## Konsequenzen

Positiv:
- Befehle sind über die Liste in `application.py` vollständig auffindbar
- Fehler werden an einer Stelle (`tree.error`, `core/errors.py`) in Nutzermeldungen übersetzt

Negativ:
- Einige Cogs sind größer als ideal (zum Beispiel Reminder, Moderation). Eine Aufteilung in Unterdateien ist möglich, wurde aber nicht erzwungen.
- Persistente Views müssen beim Start über `bot.add_view` registriert werden, sonst funktionieren Buttons nach einem Neustart nicht.
