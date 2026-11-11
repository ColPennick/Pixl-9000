# ADR 0001: Modularer Monolith mit Feature-Modulen

## Status

Akzeptiert. Umgesetzt. `bot.py` ist entfernt.

## Kontext

`bot.py` umfasst rund 6250 Zeilen. Konfiguration, globaler Zustand, Persistenz und Discord-Logik sind vermischt. Die Datendateien enthalten reale Nutzerdaten und dürfen nicht verloren gehen.

## Betrachtete Optionen

1. Monolithische `bot.py` beibehalten
2. Microservices
3. Modularer Monolith mit Feature-Modulen und klaren Abhängigkeitsrichtungen

## Entscheidung

Option 3. Die Anwendung bleibt ein Prozess und ein Deployment. Die Abhängigkeiten zeigen nach innen: `domain` hat keine Abhängigkeit zu discord.py, Dateien oder Konfiguration. `infrastructure` implementiert Persistenz und Discord-Ausgabe. `features` sind Cogs, die nur Eingaben entgegennehmen und Ergebnisse darstellen.

Die JSON-Dateien bleiben vorerst das Speicherformat. Die Repositories kapseln sie, damit später auf SQLite gewechselt werden kann.

## Begründung

Ein Discord-Bot auf einem Server braucht keine Skalierung über mehrere Dienste. Die Trennung nach Features und Schichten macht Fachlogik testbar, ohne Discord-Mocks.

## Konsequenzen

Positiv:
- Fachlogik ist ohne Discord testbar (`tests/unit`)
- Neue Features entstehen als eigenes Cog-Modul
- Atomare Schreibvorgänge im selben Ordner wie die Zieldatei, damit auch Linux-Deployments funktionieren

Negativ:
- Der Einstieg ist `py -m pixl9000`. Ein paralleler Start mit einem alten `bot.py` würde dieselben Slash-Commands überschreiben.
- Doppelte Logik für Werte wie Farben und Dauern existiert bis zur Migration der jeweiligen Befehle.
