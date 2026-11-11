"""Fehlerhierarchie von Pixl-9000."""


class PixlError(Exception):
    """Basisklasse aller Pixl-9000-Fehler."""


class ConfigError(PixlError):
    """Konfiguration fehlt oder ist ungültig."""


class ValidationError(PixlError, ValueError):
    """Eingabe verletzt eine fachliche Regel."""


class PermissionDeniedError(PixlError):
    """Aktion ist nicht erlaubt."""


class NotFoundError(PixlError):
    """Angeforderter Datensatz existiert nicht."""


class ConflictError(PixlError):
    """Aktion kollidiert mit dem aktuellen Zustand."""


class PersistenceError(PixlError):
    """Daten konnten nicht gelesen oder geschrieben werden."""


class ExternalServiceError(PixlError):
    """Externer Dienst, z. B. LM Studio, ist nicht erreichbar."""
