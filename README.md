# Pixl-9000

Pixl-9000 ist ein selbst gehosteter Discord-Bot für Moderation, Serververwaltung und Community-Funktionen. Zusätzlich beantwortet er Anfragen über ein lokal betriebenes Sprachmodell in LM Studio. Der Bot läuft auf deinem eigenen Rechner. Seine Daten liegen als JSON-Dateien im Projektordner.

> **Projektstatus:** Aktive Entwicklung, Version 0.2.0.

## Inhalt

- [Funktionen](#funktionen)
- [Voraussetzungen](#voraussetzungen)
- [Einrichtung](#einrichtung)
  - [1. Discord-Anwendung anlegen](#1-discord-anwendung-anlegen)
  - [2. Bot-Token einrichten](#2-bot-token-einrichten)
  - [3. Bot auf den Server einladen](#3-bot-auf-den-server-einladen)
  - [4. LM Studio vorbereiten](#4-lm-studio-vorbereiten)
  - [5. Projekt installieren](#5-projekt-installieren)
  - [6. Konfiguration](#6-konfiguration)
  - [7. Starten](#7-starten)
- [Fehlerbehebung beim Start](#fehlerbehebung-beim-start)
- [Bedienung](#bedienung)
- [Befehlsübersicht](#befehlsübersicht)
- [Datenhaltung und Datenschutz](#datenhaltung-und-datenschutz)
- [Fehlerverhalten](#fehlerverhalten)
- [Sicherheit](#sicherheit)
- [Entwicklung](#entwicklung)
- [Bekannte Einschränkungen](#bekannte-einschränkungen)
- [Geplante Erweiterungen](#geplante-erweiterungen)
- [Hinweise](#hinweise)

## Funktionen

| Bereich | Funktion |
|---|---|
| KI-Chat | Antworten über ein lokales Sprachmodell per `!ai`, Erwähnung oder Gesprächsmodus |
| Moderation | Verwarnungen mit Fallnummern, Timeouts, Kick, Ban, temporäre Bans, Rollen, Slowmode, Kanalsperre, Nachrichten löschen |
| Serverlog | Protokolliert Mitgliederereignisse und Moderationsfälle in einem Kanal |
| Begrüßung | Begrüßungs- und Abschiedsnachrichten sowie Auto-Rolle |
| Erinnerungen | Persönliche Erinnerungen mit Wiederholung, Pause und Bearbeitung |
| Geplante Nachrichten | Einmalige oder wiederkehrende Nachrichten zu einer festen lokalen Zeit |
| Eigene Textbefehle | Antworten für `!name`, optional mit Rollenvergabe und Abklingzeit |
| Rollenmenüs | Mitglieder wählen Rollen selbst über ein Menü |
| Temporäre Sprachkanäle | Mitglieder erstellen eigene Sprachkanäle und verwalten sie |
| Tickets | Support-Tickets über ein Panel, mit Teammitgliedern und Transkript |
| Community | Starboard, Vorschläge, Umfragen, Verlosungen, Geburtstage |
| Statistik | Statistik-Sprachkanäle für Mitglieder, Menschen, Bots und Online-Mitglieder |
| Auto-Clean | Löscht alte Nachrichten in festgelegten Kanälen automatisch |
| Hilfsfunktionen | Nutzer-, Server-, Rollen- und Kanalinfos, Zufallsauswahl, Nachrichten und Embeds senden |

## Voraussetzungen

- Windows mit PowerShell. Die Befehle in dieser Anleitung gelten für PowerShell.
- Python 3.10 oder neuer. Der Python-Launcher `py` muss verfügbar sein.
- Ein Discord-Konto mit Administratorrechten auf dem Zielserver.
- LM Studio für KI-Antworten. Ohne LM Studio laufen alle übrigen Funktionen weiter; KI-Anfragen erhalten dann Offline-Antworten.

## Einrichtung

Die Schritte 1 bis 3 finden im Discord Developer Portal und in Discord statt. Die Schritte 4 bis 7 erfolgen auf dem eigenen Rechner.

### 1. Discord-Anwendung anlegen

1. Öffne das [Discord Developer Portal](https://discord.com/developers/applications) und klicke auf **New Application**.
2. Vergib einen Namen für die Anwendung.
3. Öffne den Reiter **Bot** und lege Bot-Namen und Avatar fest.
4. Deaktiviere unter **Bot** die Option **Public Bot**. Danach kann nur dein Konto den Bot einladen.
5. Aktiviere unter **Bot → Privileged Gateway Intents** folgende Intents:

| Intent | Pflicht | Wofür Pixl-9000 ihn braucht |
|---|---|---|
| **Presence Intent** | Ja | Online-Zähler der Statistik-Kanäle |
| **Server Members Intent** | Ja | Mitgliederereignisse, Begrüßung und Auto-Rolle, Geburtstage, Nutzerinfos |
| **Message Content Intent** | Ja | Lesen von `!ai`-Anfragen, Gesprächen und Textbefehlen |

Fehlt einer dieser Intents, bricht der Start mit einem Intent-Fehler ab.

Die übrigen Intents (Server, Nachrichten, Sprachkanäle, Bans, Auto-Moderation) sind nicht privilegiert. Sie müssen im Portal nicht aktiviert werden. Der Bot fordert sie im Code an.

### 2. Bot-Token einrichten

Das Token ist das Passwort des Bots. Wer es kennt, kann den Bot steuern.

1. Öffne im Developer Portal **Bot** und klicke auf **Reset Token**. Bestätige die Abfrage und kopiere das Token. Discord zeigt es danach nur einmal an.
2. Trage das Token in die Datei `.env` ein, die neben `config.json` liegt. Eine Zeile genügt: `DISCORD_TOKEN=DEIN_BOT_TOKEN`. Die `.env` gehört nicht ins Repository.

Die Reihenfolge ist: `.env`, dann `discord_token` in `config.json` (siehe [Konfiguration](#6-konfiguration)). Der Wert in `config.json` bleibt leer, damit die Datei ohne Token ins Repository passt.

Hinweise zum Token:

- Nicht in Git, Chat, Screenshots oder Logs weitergeben.
- Wurde ein Token veröffentlicht, sofort über **Reset Token** ein neues erzeugen und den Bot neu starten. Das alte Token ist danach ungültig.

### 3. Bot auf den Server einladen

1. Öffne im Developer Portal **OAuth2 → URL Generator**.
2. Wähle unter **Scopes** die Optionen `bot` und `applications.commands`.
3. Wähle unter **Bot Permissions** die Berechtigungen aus der Tabelle unten.
4. Kopiere die erzeugte URL, öffne sie im Browser, wähle deinen Server und bestätige.

Empfohlene Bot-Berechtigungen:

| Berechtigung | Wird benötigt für |
|---|---|
| Kanäle ansehen | Grundfunktion in allen Kanälen, in denen der Bot arbeitet |
| Nachrichten senden | Antworten, Embeds, Umfragen, Logs |
| Links einbetten | Embeds mit Bildern und Thumbnails |
| Nachrichtenverlauf lesen | `/clear`, Auto-Clean, Ticket-Transkripte |
| Nachrichten verwalten | `/clear`, Auto-Clean, geplante Nachrichten, Umfragen |
| Reaktionen hinzufügen | Abstimmungen und Starboard |
| Kanäle verwalten | Slowmode, Sperren, Statistik-Kanäle, temporäre Sprachkanäle, Ticket-Kanäle |
| Rollen verwalten | Rollenmenüs, `/role-add`, `/role-remove`, Auto-Rolle, Geburtstagsrolle |
| Mitglieder moderieren | Timeouts und Verwarnungen |
| Mitglieder kicken | `/kick` |
| Mitglieder bannen | `/ban`, `/tempban`, `/unban` |
| Audit-Log anzeigen | Auswertung von Audit-Log-Ereignissen im Serverlog |

Alternativ kann **Administrator** gewählt werden. Das ist einfacher, für einen Bot mit vielen Funktionen aber nicht empfohlen.

Danach zwei Einstellungen auf dem Server prüfen:

- **Rollenhierarchie:** Ziehe in den Servereinstellungen unter **Rollen** die Rolle des Bots über alle Rollen, die er vergeben oder moderieren soll. Ohne das schlagen Moderationsbefehle fehl. Der Serverinhaber kann nicht moderiert werden.
- **Server-ID:** Aktiviere in Discord unter **Einstellungen → Erweitert** den **Entwicklermodus**. Danach mit der rechten Maustaste auf das Server-Symbol klicken und **Server-ID kopieren** wählen. Den Wert trägst du als `discord_server_id` ein.

### 4. LM Studio vorbereiten

Dieser Schritt ist nur für KI-Antworten nötig.

1. Lade in LM Studio ein Modell. Standard ist `dolphin3.0-llama3.1-8b`. Der Name muss exakt mit `model` in der Konfiguration übereinstimmen.
2. Starte den lokalen Server in LM Studio (Developer-Bereich). Der Standardport ist `1234`.
3. Prüfe die Erreichbarkeit im Browser unter `http://127.0.0.1:1234/v1/models`. Dort sollte das geladene Modell erscheinen.

Läuft LM Studio auf einem anderen Gerät, muss `lm_studio_url` angepasst werden. Die Adresse `127.0.0.1` funktioniert nur, wenn Bot und LM Studio auf demselben Rechner laufen.

### 5. Projekt installieren

```powershell
git clone DEINE_REPOSITORY_URL
cd Pixl-9000
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -e .
```

| Befehl | Erklärung |
|---|---|
| `git clone DEINE_REPOSITORY_URL` | Lädt das Projekt herunter |
| `cd Pixl-9000` | Wechselt in den Projektordner |
| `py -m venv .venv` | Erstellt eine isolierte Python-Umgebung im Ordner `.venv` |
| `.\.venv\Scripts\Activate.ps1` | Aktiviert diese Umgebung für das aktuelle Terminal. Der Prompt zeigt dann `(.venv)` |
| `py -m pip install -e .` | Installiert Pixl-9000 und seine Abhängigkeiten (u. a. `discord.py`, `aiohttp`, `tzdata`) im Entwicklungsmodus |

Lässt PowerShell das Aktivieren nicht zu, erlaube einmalig lokale Skripte:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

Für Entwicklung mit Tests und Linter zusätzlich: `py -m pip install -e ".[dev]"`.

### 6. Konfiguration

Die Einstellungen stehen in `config.json` im Datenordner. Standardmäßig ist das der Projektordner. Das Token steht nicht in dieser Datei, sondern in der `.env` (siehe [Bot-Token](#2-bot-token-einrichten)). Ändere die Datei mit einem Texteditor und starte den Bot danach neu. Die Datei muss gültiges JSON sein. Achte auf Kommas und Anführungszeichen.

| Schlüssel | Standard | Beschreibung |
|---|---|---|
| `discord_token` | leer | Bleibt leer. Das Token kommt aus der `.env` (Schlüssel `DISCORD_TOKEN`). Ein hier eingetragener Wert wird nur als Ausweichlösung genutzt |
| `lm_studio_url` | – | Pflicht. Chat-Endpunkt, z. B. `http://127.0.0.1:1234/v1/chat/completions` |
| `model` | – | Pflicht. Modellname exakt wie in LM Studio |
| `discord_server_id` | – | Pflicht. Server, auf dem die Slash-Commands synchronisiert werden. Wird beim ersten Start abgefragt, wenn es fehlt |
| `command` | `!ai` | Präfix für KI-Anfragen |
| `temperature` | `0.7` | Kreativität der Antworten. Höhere Werte sind abwechslungsreicher |
| `top_p` | `0.9` | Auswahl der wahrscheinlichsten Wörter. Muss über 0 und höchstens 1 liegen |
| `max_tokens` | `700` | Maximale Länge einer KI-Antwort in Tokens |
| `repeat_penalty` | `1.1` | Bestraft Wiederholungen. Muss größer als 0 sein |
| `request_timeout` | `180` | Zeitlimit für den LLM-Endpunkt in Sekunden |
| `message_chunk_size` | `1900` | Maximale Zeichenzahl je Discord-Nachricht (1 bis 2000) |
| `log_level` | `INFO` | Umfang der Terminal-Ausgabe. `INFO` zeigt Befehle, Serverlog-Einträge und Bot-Aktionen. `DEBUG` zeigt zusätzlich alle internen Meldungen der Bibliotheken. `WARNING` und `ERROR` zeigen nur Probleme |
| `timezone` | `Europe/Berlin` | Zeitzone für Erinnerungen, Geburtstage und geplante Nachrichten (IANA-Name) |
| `serverlog_channel_id` | – | Wird durch `/serverlog` gesetzt. Nicht manuell bearbeiten |

Ungültige Werte führen beim Start zu einer Fehlermeldung mit dem betroffenen Schlüssel.

Datenordner: Mit der Umgebungsvariable `PIXL_BASE_DIR` legst du einen anderen Ordner für `config.json`, Textdateien und Datendateien fest:

```powershell
[Environment]::SetEnvironmentVariable("PIXL_BASE_DIR", "D:\Pixl-9000-Daten", "User")
```

Der Ordner muss existieren und die `config.json` enthalten. Die `.env` mit dem Token gehört in denselben Ordner.

Textdateien im Datenordner:

| Datei | Zweck |
|---|---|
| `system_prompt.txt` | Beschreibt Persönlichkeit und Antwortstil von Pixl-9000 |
| `offline_replies.txt` | Antworten, die bei Fehlern des LLM-Servers zufällig gesendet werden. Eine Antwort pro Zeile |
| `empty_prompt_replies.txt` | Antworten auf eine leere Anfrage. Eine Antwort pro Zeile |
| `bot_guide.txt` | Befehlsreferenz für die KI. Abschnitte mit `[Stichworte: ...]` werden nur bei passenden Fragen an den Systemprompt angehängt |

Fehlt eine Textdatei, legt der Bot sie aus den Standardwerten der EXE neu an. Ist sie leer, verwendet er den Standardtext. Der Start bricht deswegen nicht ab.

Die Bedienungsanleitung für Benutzer liegt als eigenständige Seite unter `docs/bedienungsanleitung.html`. Sie enthält eine Suche und kann direkt im Browser geöffnet werden.

### 7. Starten

```powershell
.\.venv\Scripts\Activate.ps1
py -m pixl9000
```

Bei erfolgreichem Start zeigt die Konsole Log-Zeilen mit Zeitstempel und Stufe. Eine davon nennt die Anzahl der synchronisierten Befehle, z. B.:

```text
Server-Slash-Commands synchronisiert: 91
```

Den Bot beendest du mit `Strg + C` im Terminal.

Ist LM Studio nicht gestartet, meldet die Konsole, dass der LLM-Server nicht erreichbar ist. Der Bot läuft trotzdem weiter. KI-Anfragen erhalten dann eine Offline-Antwort.

## Fehlerbehebung beim Start

| Meldung oder Symptom | Ursache und Lösung |
|---|---|
| `No module named pixl9000` | Paket nicht installiert oder falsche Umgebung. `.venv` aktivieren und `py -m pip install -e .` ausführen |
| Fehler zu `discord_token` oder fehlenden Einstellungen | Kein Token gefunden. Die Zeile `DISCORD_TOKEN=...` in die `.env` im Basisordner eintragen. |
| Hinweis auf ungültiges JSON in `config.json` | Syntaxfehler, meist fehlendes Komma oder falsche Anführungszeichen |
| Intent-Fehler beim Start | Presence, Server Members oder Message Content im Developer Portal nicht aktiviert |
| Slash-Commands fehlen | Falsche `discord_server_id`, Bot nicht auf dem Server oder Einladung ohne Scope `applications.commands`. Discord-Oberfläche neu laden (`Strg + R`) |
| Moderationsbefehle melden fehlende Rechte | Rollenhierarchie prüfen oder die fehlende Berechtigung ergänzen |
| `LLM-Server nicht erreichbar` im Log | LM Studio nicht gestartet, falscher Port oder falsche `lm_studio_url`. Betrifft nur KI-Antworten |
| Warnungen zu PyNaCl oder davey | Betreffen nur Sprachaudio. Für alle Befehle nicht erforderlich |
| `Ausführung von Skripts ist deaktiviert` | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` ausführen (siehe Schritt 5) |





## Bedienung

### KI-Chat

Pixl-9000 antwortet auf drei Arten:

| Auslöser | Beispiel |
|---|---|
| Präfix `!ai` | `!ai Erkläre mir kurz den Unterschied zwischen TCP und UDP.` |
| Direkte Erwähnung | `@Pixl-9000 Erkläre mir kurz den Unterschied zwischen TCP und UDP.` |
| Gesprächsmodus | `/gespraech-starten`, danach ohne Präfix weiterschreiben |

Im Gesprächsmodus merkt sich der Bot den Verlauf des laufenden Gesprächs. Der Verlauf ist auf 12 Nachrichten und rund 3000 Tokens begrenzt; die ältesten Nachrichten fallen zuerst weg. Ein Gespräch endet mit `/gespraech-beenden` oder automatisch nach 30 Minuten ohne Nachricht. `/gespraech-status` zeigt den aktuellen Stand.

Nachrichten anderer Bots werden ignoriert. Eine leere Anfrage (nur `!ai`) beantwortet der Bot mit einer Antwort aus `empty_prompt_replies.txt`.

### Zeitangaben und Termine

- **Dauer:** `10m` (Minuten), `2h` (Stunden), `3d` (Tage), `1w` (Wochen)
- **Zeitpunkt** für geplante Nachrichten in lokaler Zeit (Zeitzone aus `timezone`): `24.12.2026 18:00` oder `2026-12-24 18:00`
- **Intervall** für Wiederholungen: `1d` oder `1w`. Der Wert `0` entfernt die Wiederholung.

### Umfragen, Auswahl und Verlosungen

- `/umfrage-erstellen` und `/poll` erwarten 2 bis 4 Optionen. Die Optionen trennst du mit einem senkrechten Strich, z. B. `Ja | Nein | Vielleicht`.
- `/choose` verwendet dasselbe Format und wählt zufällig eine Option.
- `/verlosung-erstellen` startet eine Verlosung mit Teilnahme-Button. Die Dauer legt fest, wann sie endet.

### Eigene Textbefehle

1. `/custom-add` legt einen Befehl an. Der Name wird ohne `!` angegeben, z. B. `regeln`.
2. `/custom-aktion` legt fest, was ausgelöst wird. Je nach Aktion werden Text, Titel, Farbe oder Rolle verwendet.
3. `/custom-abklingzeit` setzt die Wartezeit in Sekunden (0 bis 3600) pro Nutzer.
4. Ausgelöst wird der Befehl im Chat mit `!regeln`.

## Befehlsübersicht

Alle Befehle sind Slash-Commands. Sie erscheinen, wenn du im Discord-Chat `/` eingibst. `/help` zeigt die Befehle außerdem im Bot selbst.

Legende:

- **Parameter:** Angaben in Klammern mit „optional“ sind freiwillig. Alle übrigen Angaben sind Pflicht.
- **Berechtigung:** Das Discord-Recht, das ein Nutzer benötigt. „Jeder“ bedeutet ohne besondere Rechte. „Kanalbesitzer“ bezeichnet den Ersteller eines temporären Sprachkanals. „Teammitglied“ bezeichnet ein Mitglied der Support-Rolle.

### Moderation: Verwarnungen und Serverlog

| Befehl | Funktion | Parameter | Berechtigung |
|---|---|---|---|
| `/warn` | Verwarnt ein Mitglied und legt einen Fall mit Fallnummer an. | Mitglied, Grund | Mitglieder moderieren |
| `/warnings` | Zeigt die letzten 10 Verwarnungen eines Mitglieds. | Mitglied | Mitglieder moderieren |
| `/warn-remove` | Entfernt eine Verwarnung anhand ihrer Fallnummer. | Fallnummer (Zahl), Grund (optional) | Mitglieder moderieren |
| `/serverlog` | Richtet das Serverlog ein, zeigt seinen Status, sendet einen Test oder schaltet es aus. | Aktion (Einrichten, Status, Test oder Ausschalten), Kanal (für „Einrichten“) | Administrator |

### Moderation: Maßnahmen

| Befehl | Funktion | Parameter | Berechtigung |
|---|---|---|---|
| `/timeout` | Setzt ein Mitglied für eine Dauer in Timeout. | Mitglied, Dauer (z. B. `10m`, `2h`, `3d`), Grund | Mitglieder moderieren |
| `/untimeout` | Hebt einen laufenden Timeout auf. | Mitglied, Grund (optional) | Mitglieder moderieren |
| `/kick` | Entfernt ein Mitglied vom Server. Es kann mit einer neuen Einladung zurückkehren. | Mitglied, Grund | Mitglieder kicken |
| `/ban` | Sperrt ein Mitglied dauerhaft. | Mitglied, Grund | Mitglieder bannen |
| `/tempban` | Sperrt ein Mitglied für eine begrenzte Zeit. Danach wird es automatisch entbannt. | Mitglied, Dauer, Grund | Mitglieder bannen |
| `/unban` | Hebt einen Bann anhand der Benutzer-ID auf. | Benutzer-ID, Grund (optional) | Mitglieder bannen |
| `/role-add` | Vergibt eine Rolle an ein Mitglied. | Mitglied, Rolle, Grund (optional) | Rollen verwalten |
| `/role-remove` | Entfernt eine Rolle von einem Mitglied. | Mitglied, Rolle, Grund (optional, Standard: „Rolle entfernt“) | Rollen verwalten |

### Moderation: Kanäle

| Befehl | Funktion | Parameter | Berechtigung |
|---|---|---|---|
| `/slowmode` | Setzt den Slowmode im aktuellen Kanal. | Zeit in Sekunden | Kanäle verwalten |
| `/lock` | Sperrt den aktuellen Kanal für normale Mitglieder. | Grund (optional) | Kanäle verwalten |
| `/unlock` | Hebt die Sperre des aktuellen Kanals auf. | Grund (optional) | Kanäle verwalten |
| `/clear` | Löscht die angegebene Anzahl Nachrichten im aktuellen Kanal. | Anzahl | Nachrichten verwalten |

### Nutzerwerkzeuge

| Befehl | Funktion | Parameter | Berechtigung |
|---|---|---|---|
| `/avatar` | Zeigt den Avatar eines Mitglieds in voller Größe. | Mitglied (optional, Standard: du selbst) | Jeder |
| `/choose` | Wählt zufällig eine von mehreren Optionen. | Optionen (mindestens zwei, getrennt durch senkrechten Strich) | Jeder |
| `/poll` | Erstellt eine einfache Umfrage. | Frage, Option 1, Option 2, Option 3 (optional), Option 4 (optional) | Jeder |
| `/userinfo` | Zeigt Informationen zu einem Mitglied, u. a. Kontoerstellung, Beitritt und Rollen. | Mitglied (optional) | Jeder |
| `/serverinfo` | Zeigt Informationen zum Server. | – | Jeder |
| `/roleinfo` | Zeigt Informationen zu einer Rolle. | Rolle | Jeder |
| `/channelinfo` | Zeigt Informationen zu einem Kanal. | Kanal | Jeder |

### Willkommen

| Befehl | Funktion | Parameter | Berechtigung |
|---|---|---|---|
| `/welcome` | Konfiguriert Begrüßung, Abschied und Auto-Rolle. Die Aktion bestimmt, welche weiteren Angaben nötig sind. | Aktion, weitere Angaben je nach Aktion (z. B. Kanal, Text, Rolle) | Server verwalten |

### Erinnerungen

| Befehl | Funktion | Parameter | Berechtigung |
|---|---|---|---|
| `/remind` | Legt eine Erinnerung an. | Dauer (z. B. `10m`, `2h`), Text, Wiederholung (optional) | Jeder |
| `/reminders` | Listet die Erinnerungen mit ihren Nummern auf. | – | Jeder |
| `/reminder-delete` | Löscht eine Erinnerung. | Nummer | Jeder |
| `/remind-bearbeiten` | Ändert eine Erinnerung. | Nummer, zu ändernde Angaben | Jeder |
| `/remind-pause` | Pausiert eine Erinnerung. | Nummer | Jeder |
| `/remind-fortsetzen` | Setzt eine pausierte Erinnerung fort. | Nummer | Jeder |

### Eigene Textbefehle

| Befehl | Funktion | Parameter | Berechtigung |
|---|---|---|---|
| `/custom-add` | Legt einen eigenen Befehl an, der mit `!name` ausgelöst wird. | Name (ohne `!`), Antwort | Server verwalten |
| `/custom-edit` | Ändert die Antwort eines eigenen Befehls. | Name, Antwort | Server verwalten |
| `/custom-delete` | Löscht einen eigenen Befehl. | Name | Server verwalten |
| `/custom-list` | Zeigt alle eigenen Befehle. | – | Jeder |
| `/custom-aktion` | Legt fest, was der Befehl auslöst. | Name, Aktion, weitere Angaben je nach Aktion (z. B. Text, Titel, Farbe, Rolle) | Server verwalten |
| `/custom-abklingzeit` | Setzt die Wartezeit zwischen zwei Auslösungen pro Nutzer. | Name, Sekunden (0 bis 3600) | Server verwalten |

### Nachrichten

| Befehl | Funktion | Parameter | Berechtigung |
|---|---|---|---|
| `/say` | Sendet eine Nachricht im Namen des Bots. | Text, Kanal (optional) | Nachrichten verwalten |
| `/embed-send` | Sendet eine formatierte Nachricht (Embed). | Titel, Text, optional Farbe, Bild, Thumbnail und Kanal | Nachrichten verwalten |

### Geplante Nachrichten

| Befehl | Funktion | Parameter | Berechtigung |
|---|---|---|---|
| `/geplant-erstellen` | Plant eine Nachricht für einen festen Zeitpunkt. | Kanal, Zeitpunkt, Text, Intervall (optional), Titel (optional), als Embed (optional) | Nachrichten verwalten |
| `/geplant-liste` | Zeigt alle geplanten Nachrichten mit ihren Nummern. | – | Nachrichten verwalten |
| `/geplant-bearbeiten` | Ändert eine geplante Nachricht. Intervall `0` entfernt die Wiederholung. | Nummer, zu ändernde Angaben | Nachrichten verwalten |
| `/geplant-aktivieren` | Aktiviert eine pausierte geplante Nachricht. | Nummer | Nachrichten verwalten |
| `/geplant-pausieren` | Pausiert eine geplante Nachricht. | Nummer | Nachrichten verwalten |
| `/geplant-loeschen` | Löscht eine geplante Nachricht. | Nummer | Nachrichten verwalten |

### Umfragen

| Befehl | Funktion | Parameter | Berechtigung |
|---|---|---|---|
| `/umfrage-erstellen` | Erstellt eine Umfrage mit Schaltflächen zum Abstimmen. | Frage, Optionen (2 bis 4), Mehrfachauswahl (optional), Dauer (optional, z. B. `1h`) | Nachrichten verwalten |

### Geburtstage

| Befehl | Funktion | Parameter | Berechtigung |
|---|---|---|---|
| `/geburtstag-einrichten` | Richtet den Geburtstagskanal ein. | Kanal, Rolle (optional) | Server verwalten |
| `/geburtstag-setzen` | Speichert einen Geburtstag. | Tag (1 bis 31), Monat (1 bis 12), Jahr (optional) | Jeder |
| `/geburtstag-entfernen` | Entfernt einen gespeicherten Geburtstag. | Nutzer (optional) | Jeder |
| `/geburtstag-liste` | Zeigt die nächsten Geburtstage. | – | Jeder |

### Vorschläge

| Befehl | Funktion | Parameter | Berechtigung |
|---|---|---|---|
| `/vorschlag-einrichten` | Legt den Kanal fest, in dem Vorschläge erscheinen. | Kanal | Server verwalten |
| `/vorschlag` | Reicht einen Vorschlag ein. Er kann mit Buttons bewertet werden. | Text | Jeder |
| `/vorschlag-status` | Setzt den Status eines Vorschlags. | Nummer, Status, Begründung (optional) | Server verwalten |

### Starboard

| Befehl | Funktion | Parameter | Berechtigung |
|---|---|---|---|
| `/starboard-einrichten` | Richtet das Starboard ein. | Kanal, Schwelle (Anzahl Reaktionen), Emoji (optional) | Server verwalten |
| `/starboard-ausschliessen` | Schließt einen Kanal vom Starboard aus oder nimmt ihn wieder auf. | Kanal | Server verwalten |

### Verlosungen

| Befehl | Funktion | Parameter | Berechtigung |
|---|---|---|---|
| `/verlosung-erstellen` | Startet eine Verlosung mit Teilnahme-Button. | Preis, Anzahl Gewinner, Dauer (z. B. `1h`, `3d`), Kanal (optional) | Server verwalten |
| `/verlosung-beenden` | Beendet eine Verlosung vorzeitig und zieht die Gewinner. | Nummer | Server verwalten |
| `/verlosung-neu-ziehen` | Zieht für eine Verlosung neue Gewinner. | Nummer | Server verwalten |

### Statistik

| Befehl | Funktion | Parameter | Berechtigung |
|---|---|---|---|
| `/statistik-erstellen` | Erstellt einen Statistik-Sprachkanal, der regelmäßig aktualisiert wird. | Art (Auswahl, z. B. Mitglieder oder Bots) | Server verwalten |
| `/statistik-entfernen` | Entfernt einen Statistik-Kanal. | Nummer | Server verwalten |
| `/statistik-anzeigen` | Zeigt alle Statistik-Kanäle. | – | Jeder |

Der Online-Zähler berücksichtigt keine Bots. Gezählt werden nur menschliche Mitglieder.

### Auto-Clean

| Befehl | Funktion | Parameter | Berechtigung |
|---|---|---|---|
| `/autoclean-regel` | Löscht Nachrichten in einem Kanal automatisch, sobald sie ein bestimmtes Alter erreicht haben. | Kanal, Alter in Stunden, Bots einbeziehen (optional) | Server verwalten |
| `/autoclean-entfernen` | Entfernt eine Auto-Clean-Regel. | Nummer | Server verwalten |
| `/autoclean-liste` | Zeigt alle Auto-Clean-Regeln. | – | Server verwalten |

### Gesprächsmodus

| Befehl | Funktion | Parameter | Berechtigung |
|---|---|---|---|
| `/gespraech-starten` | Startet einen Gesprächsverlauf mit dem Bot. | – | Jeder |
| `/gespraech-beenden` | Beendet den Gesprächsverlauf. | – | Jeder |
| `/gespraech-status` | Zeigt den Stand des laufenden Gesprächs. | – | Jeder |

### Rollenmenüs

| Befehl | Funktion | Parameter | Berechtigung |
|---|---|---|---|
| `/rolemenu-create` | Erstellt ein Rollenmenü. | Titel, Beschreibung, Kanal, Modus (optional) | Rollen verwalten |
| `/rolemenu-role-set` | Fügt einem Menü eine Rolle hinzu oder ändert sie. | Menü, Rolle, Bezeichnung, Beschreibung (optional), Emoji (optional) | Rollen verwalten |
| `/rolemenu-role-remove` | Entfernt eine Rolle aus einem Menü. | Menü, Rolle | Rollen verwalten |
| `/rolemenu-publish` | Veröffentlicht oder aktualisiert ein Rollenmenü. | Menü | Rollen verwalten |
| `/rolemenu-list` | Zeigt alle Rollenmenüs. | – | Rollen verwalten |
| `/rolemenu-delete` | Löscht ein Rollenmenü. | Menü, veröffentlichte Nachricht löschen (optional) | Rollen verwalten |

### Temporäre Sprachkanäle

| Befehl | Funktion | Parameter | Berechtigung |
|---|---|---|---|
| `/tempvoice-setup` | Richtet den Erstellkanal ein. Wer ihm beitritt, erhält einen eigenen Sprachkanal. | Erstellkanal, Kategorie (optional), Standard-Limit (optional) | Kanäle verwalten |
| `/tempvoice-off` | Schaltet die temporären Sprachkanäle aus. | – | Kanäle verwalten |
| `/voice-name` | Benennt deinen temporären Sprachkanal um. | Name | Kanalbesitzer |
| `/voice-limit` | Setzt die Obergrenze der Teilnehmer. | Limit | Kanalbesitzer |
| `/voice-lock` | Sperrt deinen Kanal. | – | Kanalbesitzer |
| `/voice-unlock` | Öffnet deinen Kanal wieder. | – | Kanalbesitzer |
| `/voice-hide` | Blendet deinen Kanal aus. | – | Kanalbesitzer |
| `/voice-show` | Blendet deinen Kanal wieder ein. | – | Kanalbesitzer |
| `/voice-kick` | Wirft ein Mitglied aus deinem Kanal. | Mitglied | Kanalbesitzer |
| `/voice-transfer` | Übergibt deinen Kanal an ein anderes Mitglied. | Mitglied | Kanalbesitzer |

### Tickets

| Befehl | Funktion | Parameter | Berechtigung |
|---|---|---|---|
| `/ticket-setup` | Richtet das Ticket-System ein. | Panel-Kanal, Kategorie | Kanäle verwalten |
| `/ticket-panel` | Veröffentlicht das Ticket-Panel mit der Schaltfläche zum Öffnen eines Tickets. | – | Kanäle verwalten |
| `/ticket-rolle-hinzufuegen` | Fügt eine Support-Rolle hinzu. | Rolle | Kanäle verwalten |
| `/ticket-rolle-entfernen` | Entfernt eine Support-Rolle. | Rolle | Kanäle verwalten |
| `/ticket-hinzufuegen` | Fügt ein Mitglied dem aktuellen Ticket hinzu. | Mitglied | Teammitglied |
| `/ticket-entfernen` | Entfernt ein Mitglied aus dem aktuellen Ticket. | Mitglied | Teammitglied |
| `/ticket-uebergeben` | Übergibt das aktuelle Ticket an ein Teammitglied. | Teammitglied | Teammitglied |

### Status und Hilfe

| Befehl | Funktion | Parameter | Berechtigung |
|---|---|---|---|
| `/help` | Zeigt eine Übersicht der Befehle. | – | Jeder |
| `/bot-status` | Zeigt den Status des Bots. | – | Jeder |



## Datenhaltung und Datenschutz

Pixl-9000 speichert seine Bot-Daten lokal in der SQLite-Datenbank `pixl9000.db` im Datenordner. Die Datenbank entsteht bei der ersten Nutzung automatisch. Jedes Dokument ist dort als eine Zeile mit JSON-Inhalt abgelegt. Schreibvorgänge laufen in Transaktionen, damit ein Absturz keine halb geschriebenen Daten hinterlässt.

Beim ersten Start übernimmt der Bot vorhandene `*_data.json`-Dateien automatisch in die Datenbank, sofern dort noch kein Eintrag existiert. Die JSON-Dateien bleiben dabei unverändert liegen. Nach der Übernahme werden sie nicht mehr gelesen. Änderungen an ihnen wirken sich also nicht mehr aus. Vor bestimmten Änderungen, etwa an `config.json`, legt der Bot weiterhin eine Sicherungskopie `*.backup-<Zeitstempel>.json` an.

Die Datenbank, die Datendateien und die `.env` mit dem Token gehören nicht ins Repository. Die `.gitignore` des Projekts schließt sie aus. Die `config.json` ist dagegen im Repository enthalten, ohne Token. Textdateien wie `offline_replies.txt` bleiben normale Dateien.

| Datei | Inhalt |
|---|---|
| `config.json` | Einstellungen. `/serverlog` ergänzt `serverlog_channel_id` |
| `pixl9000.db` | Alle Bot-Daten (SQLite), darin je Dokument ein Eintrag wie `moderation_data.json`, `bot_data.json`, `polls_data.json` |
| `*_data.json` | Ursprüngliche Datendateien. Werden beim ersten Start übernommen und danach als Sicherung behalten |

### Datenschutz

- KI-Anfragen werden ausschließlich an den konfigurierten LM-Studio-Endpunkt gesendet. Es gibt keine Anbindung an externe KI-Dienste.
- Nutzereingaben werden nicht zum Training eines Modells verwendet.
- Gesprächsverläufe sind auf 12 Nachrichten und rund 3000 Tokens begrenzt und werden nach 30 Minuten Inaktivität entfernt.
- Moderationsdaten, Geburtstage, Erinnerungen und weitere Einträge bleiben bis zur Löschung gespeichert. Wo vorhanden, lassen sie sich über Befehle entfernen (z. B. `/geburtstag-entfernen`, `/reminder-delete`, `/geplant-loeschen`). Andere Daten löschst du direkt aus der Datenbank `pixl9000.db`, nachdem der Bot beendet wurde, z. B. mit DB Browser for SQLite.
- Discord verarbeitet Nachrichten im Rahmen seiner eigenen Dienste und Bedingungen.
- Wer den Bot betreibt, ist für eine datenschutzkonforme Nutzung auf dem eigenen Server verantwortlich, z. B. nach der DSGVO. Mitglieder sollten darüber informiert werden, welche Daten gespeichert werden.

## Fehlerverhalten

Pixl-9000 behandelt unter anderem folgende Fehler:

- LM-Studio-Endpunkt nicht erreichbar
- Zeitüberschreitung
- HTTP-Fehler
- ungültige Serverantwort
- leere Modellantwort
- allgemeine Netzwerkfehler
- unerwartete interne Fehler

In diesen Fällen sendet der Bot eine zufällig ausgewählte Offline-Antwort aus `offline_replies.txt`.

Technische Fehlerdetails werden nur in der lokalen Konsole ausgegeben und nicht an Discord-Nutzer gesendet. Speicherfehler bei Befehlen werden als allgemeine Meldung angezeigt; der Bot läuft danach weiter.

Der HTTP-Timeout beträgt standardmäßig 180 Sekunden (`request_timeout`).

## Bekannte Einschränkungen

- Keine Bildverarbeitung
- Slash-Commands werden nur auf dem Server synchronisiert, dessen ID in `discord_server_id` steht
- Keine automatische Erkennung des geladenen Modells
- Antworten werden nur anhand ihrer Zeichenlänge aufgeteilt. Markdown-Codeblöcke können dabei getrennt werden
- Der Standard-Endpunkt `127.0.0.1` funktioniert nur, wenn Bot und LM Studio auf demselben Rechner laufen

## Geplante Erweiterungen

- Zusammenfassung älterer Nachrichten im Gesprächsmodus
- Dauerhafter Betrieb auf einem separaten Server
- Zugriff auf den LM-Studio-Endpunkt über ein privates Netzwerk
- Weitere Discord-Befehle
- Bot-Banner und vervollständigte Anwendungsdarstellung

## Sicherheit

- Das Token gehört nur in die `.env`, niemals in den Quellcode. `.env` hat Vorrang vor `config.json`.
- **Wichtig:** `config.json` bleibt im Repository und darf kein Token enthalten. Das Token steht nur in der `.env`, die nicht ins Repository gehört.
- Ein versehentlich veröffentlichtes Token sofort über **Reset Token** zurücksetzen und den Bot neu starten. Das alte Token ist danach ungültig.
- Keine `.env`-Dateien mit Zugangsdaten veröffentlichen.
- Den LM-Studio-Endpunkt nicht ungeschützt ins öffentliche Internet stellen.
- Bei Netzwerkbetrieb den Zugriff auf vertrauenswürdige Geräte und Netze beschränken.
- Der Bot-Rolle nur die unter [Einrichtung](#3-bot-auf-den-server-einladen) genannten Berechtigungen geben. Administrator ist nicht nötig.
- Serverlog- und Ticket-Kanäle als private Kanäle einrichten.

Auszug aus der `.gitignore` des Projekts. Sie schließt Token, Daten und Build-Ausgaben aus:

```gitignore
.venv/
__pycache__/
*.pyc
.env
*_data.json
*.db
*.backup-*.json
dist/
build/
```

Die `config.json` dient im Repository als Vorlage. Sie enthält keinen Token. Beim Klonen fehlt nur die `.env`, und der Bot meldet das beim Start.

## Entwicklung

| Aufgabe | Befehl |
|---|---|
| Tests ausführen | `py -m pytest` |
| Linter ausführen | `py -m ruff check .` |
| Windows-Programm bauen | `py -m PyInstaller Pixl-9000.spec` |

Für den Build muss PyInstaller installiert sein (`py -m pip install pyinstaller`). Die Datei `Pixl-9000.spec` enthält die Build-Einstellungen und gehört ins Repository. Das Ergebnis liegt unter `dist\Pixl-9000.exe`. Die EXE liest `config.json` und `.env` aus dem Ordner neben der Datei, sofern `PIXL_BASE_DIR` nicht gesetzt ist. Die Textdateien (`system_prompt.txt`, `offline_replies.txt`, `empty_prompt_replies.txt`, `bot_guide.txt`) sind in der EXE enthalten. Fehlen sie im Datenordner, legt der Bot sie beim Start aus diesen Standardwerten an.

Projektstruktur:

```text
src/pixl9000/
├── core/            Einstellungen, Fehler, Zeit, Pfade, Logging
├── domain/          Fachregeln ohne Discord-Bezug
├── infrastructure/  Persistenz, Discord-Hilfsfunktionen, LLM-Anbindung
├── features/        Befehle (Cogs), je Funktionsbereich ein Ordner
├── application.py   Bot-Objekt, Start, Synchronisation der Befehle
└── __main__.py      Einstiegspunkt für `py -m pixl9000`
```

## Hinweise

Pixl-9000 ist ein unabhängiges Projekt und steht in keiner offiziellen Verbindung zu Discord oder LM Studio.

Die Antworten werden automatisch durch ein Sprachmodell erzeugt. Sie können falsch, unvollständig oder ungeeignet sein und sollten bei wichtigen Themen überprüft werden.

Fragen und Feedback: **PinkPixl@outlook.com**