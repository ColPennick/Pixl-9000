# ADR 0006: Typisierte Konfiguration

## Status

Akzeptiert. Umgesetzt.

## Kontext

Die alte `bot.py` las `config.json` und Umgebungswerte an vielen Stellen. Fehlende oder falsche Werte fielen erst zur Laufzeit auf. Pfade waren teilweise fest auf Benutzerordner verdrahtet.

## Betrachtete Optionen

1. Zugriff auf `config.json` in jedem Modul
2. Dictionary-basierte Konfiguration mit Prüfung an Stellen des Codes
3. Eine typisierte, unveränderliche Settings-Klasse, geladen einmal beim Start

## Entscheidung

Option 3. `core/settings.py` enthält die frozen Dataclass `Settings`. `load_settings()` führt die Prüfung durch. Pflichtfelder sind `discord_token`, `lm_studio_url` und `model`. Der Token kommt aus der Datei `.env` (Schlüssel `DISCORD_TOKEN`) und hat Vorrang vor `config.json`. Der Zeitzonenschlüssel `timezone` ist standardmäßig `Europe/Berlin`.

Pfade kommen aus `core/paths.py`. Die Umgebungsvariable `PIXL_BASE_DIR` überschreibt den Standard. Es gibt keine festen Benutzerpfade.

Fehler bei der Konfiguration erzeugen `ConfigError` mit verständlicher Meldung. Die Anwendung bricht vor dem Discord-Login ab.

## Begründung

Eine Stelle für Lesen und Prüfen verhindert verstreute Zugriffe. Ein unveränderliches Objekt vermeidet Änderungen zur Laufzeit.

## Konsequenzen

Positiv:
- Fehlende Werte werden beim Start gemeldet, nicht erst im Betrieb
- Token bleibt außerhalb von Git (`.env.example` dokumentiert die Variablen)

Negativ:
- Konfigurationsänderungen erfordern einen Neustart
- Neue Schlüssel müssen in `Settings` ergänzt werden
