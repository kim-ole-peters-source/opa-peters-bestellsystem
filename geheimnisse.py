"""Prüfung von Kennwörtern, die ausdrücklich auf dem Server konfiguriert werden.

Gilt für den Notfallzugang (``NOTZUGANG_PIN``), das Kennwort der gespeicherten
Sicherungspakete (``SICHERUNG_KENNWORT``) und das Kennwort beim Herunterladen
einer Sicherung. Nicht für Kennwörter, die Menschen im Alltag tippen – dort
gilt die Länge aus der Ersteinrichtung.

Ein schwacher Wert wird nicht „mit Warnung" angenommen, sondern **nicht
verwendet**: ein Notfallzugang mit „12345678" wäre kein Notfallzugang, sondern
eine unverschlossene Tür mit Schild.

Die Prüfung nennt nie den Wert selbst, nur den Grund.
"""

MIN_NOTFALL = 14
MIN_SICHERUNG = 14
MIN_DOWNLOAD = 12

# Wörter, die in Zugangsdaten dieses Betriebs nichts verloren haben
VERBOTENE_TEILE = (
    "passwort", "password", "admin", "geheim", "secret", "opapeters", "opa peters",
    "peters", "bestellung", "schwarzenbek", "buechen", "büchen", "eisdiele",
    "notfall", "notzugang", "zugang", "sicherung", "backup", "kennwort",
    "qwert", "asdf", "letmein", "welcome", "willkommen", "changeme", "test",
)
REIHEN = ("0123456789", "9876543210", "abcdefghijklmnopqrstuvwxyz",
          "zyxwvutsrqponmlkjihgfedcba", "qwertzuiop", "asdfghjkl", "yxcvbnm",
          "qwertyuiop", "1q2w3e4r5t")


def _hat_reihe(text, laenge=5):
    text = text.lower()
    for reihe in REIHEN:
        for i in range(len(reihe) - laenge + 1):
            if reihe[i:i + laenge] in text:
                return True
    return False


def schwaches_geheimnis(wert, mindestlaenge=MIN_NOTFALL):
    """Gibt den Grund zurück, warum ein Wert zu schwach ist, sonst ``""``.

    Eine Passphrase aus vier, fünf zufälligen Wörtern besteht diese Prüfung
    (zum Beispiel „Wiese Laterne Kupfer Morgen Nebel"); sie ist leichter zu
    merken als Zeichensalat und schwerer zu erraten als ein kurzes Wort.
    """
    wert = str(wert or "")
    if not wert.strip():
        return "leer"
    if wert != wert.strip():
        return "beginnt oder endet mit einem Leerzeichen"
    if len(wert) < mindestlaenge:
        return f"kürzer als {mindestlaenge} Zeichen"
    if len(set(wert)) < 8:
        return "enthält zu wenige verschiedene Zeichen"
    if wert.isdigit():
        return "besteht nur aus Ziffern"
    if _hat_reihe(wert):
        return "enthält eine Zeichenreihe wie 12345 oder abcde"
    kleinbuchstaben = wert.lower()
    for teil in VERBOTENE_TEILE:
        if teil in kleinbuchstaben:
            return "enthält ein leicht erratbares Wort"
    gruppen = sum([
        any(c.islower() for c in wert),
        any(c.isupper() for c in wert),
        any(c.isdigit() for c in wert),
        any(not c.isalnum() and not c.isspace() for c in wert),
        any(c.isspace() for c in wert),
    ])
    if gruppen < 2:
        return "besteht nur aus einer Art von Zeichen"
    return ""
