# ADR 0008: Strategie für Hintergrundjobs

## Status

Akzeptiert. Umgesetzt.

## Kontext

Tempbans, Reminder, geplante Nachrichten, Geburtstage, Giveaways und Auto-Clean laufen zeitgesteuert. Die alte Version startete Schleifen teilweise in `on_ready()`. Dadurch liefen Jobs bei jedem Reconnect doppelt.

## Betrachtete Optionen

1. Schleifen in `on_ready()` starten
2. Externer Scheduler oder Task-Queue
3. `BackgroundJob` je Feature, gestartet in `cog_load` und gestoppt in `cog_unload`

## Entscheidung

Option 3. `infrastructure/discord/jobs.py` enthält `BackgroundJob(name, interval_seconds, action, ready)`.

- Start nur einmal, über `cog_load`
- `ready` wartet auf `wait_until_ready()`
- Fehler in `action` werden protokolliert, der Job läuft weiter
- Stopp über `cog_unload` mit sauberem Abbruch

Idempotenz: Reminder werden in drei Schritten verarbeitet. Erst Anspruch setzen (`claim`, mit Ablaufzeit von 120 Sekunden), dann zustellen, dann abschließen oder als fehlgeschlagen markieren. Läuft der Anspruch nach einem Absturz ab, wird der Reminder erneut zugestellt. Zustellung wird einem Verlust vorgezogen.

## Begründung

Ein Job pro Feature bleibt im Code auffindbar und lässt sich einzeln stoppen. `cog_load` und `cog_unload` sind der Lebenszyklus, den discord.py vorgibt.

## Konsequenzen

Positiv:
- Keine doppelten Schleifen nach Reconnect
- Fehler in einem Durchlauf beenden den Job nicht

Negativ:
- Einzelne Jobs können bei Ausfall eines Durchlaufs eine Verzögerung haben, bis der nächste Lauf stattfindet
- Die Claim-Logik muss bei jedem neuen zustandsbehafteten Job erneut umgesetzt werden
