# ADR 0007: Kein interner Event-Bus für den Modlog

## Status

Akzeptiert. Entscheidung gegen einen Event-Bus für jetzt.

## Kontext

Moderationsaktionen (Verwarnung, Ban, Timeout, Löschung) sollen im Serverlog erscheinen. Die Spezifikation nennt einen internen Ereignismechanismus als Option. Die Serverlog-Ausgabe hängt an den Moderations- und Ereignis-Cogs.

## Betrachtete Optionen

1. Interner Event-Bus, an den Features Ereignisse senden und Logger abonnieren
2. Direkte Aufrufe eines zentralen Serverlog-Helfers aus den Cogs
3. Zusätzlich Audit-Log-Auswertung für externe Aktionen (Moderator im Discord-Menü)

## Entscheidung

Option 2, ergänzt um Option 3 für externe Aktionen. Es gibt vorerst keinen Event-Bus. Der Serverlog wird über einen zentralen Helfer geschrieben. Die Ereignisse aus `features/moderation/events.py` werfen Discord-Events (Mitglied tritt bei, Rolle geändert) in den Log. Externe Moderationsaktionen werden über das Audit-Log erkannt.

Aktionen des Bots werden in `internal_actions` mit `was_recent` markiert, damit ihr Audit-Log-Eintrag nicht doppelt geloggt wird.

## Begründung

Ein Event-Bus erzeugt indirekte Abhängigkeiten, die bei dem aktuellen Umfang nicht nötig sind. Der direkte Aufruf ist leichter zu lesen und zu testen.

## Konsequenzen

Positiv:
- Ablauf einer Aktion ist im Code direkt nachvollziehbar
- Keine zusätzliche Infrastruktur

Negativ:
- Jedes neue Feature muss seinen Logeintrag selbst auslösen
- Ein Wechsel auf einen Event-Bus erfordert Änderungen in mehreren Cogs, sobald die Anzahl der Logquellen wächst
