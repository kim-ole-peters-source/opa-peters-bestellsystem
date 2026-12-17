#!/usr/bin/env python3
"""Regressionstest ausschließlich mit synthetischen Schlüsseldateien."""
import hashlib
import io
import secrets
import sys
import tarfile
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sicherung as sic


def main():
    with tempfile.TemporaryDirectory() as d:
        local = Path(d) / "app_secret"
        local.write_bytes(b"synthetic-app-secret")
        mail = "/etc/opa-peters/mail.env"
        synthetic = b"FAKE_MAIL=synthetic-only"
        sic.schluessel_quellen_setzen([
            {"name": "app_secret", "pfad": str(local), "benoetigt": True},
            {"name": "mail.env", "pfad": mail, "benoetigt": False},
        ])
        pipe = {mail: synthetic}
        state = sic.schluessel_zustand(pipe)
        assert state[1]["vorhanden"]
        assert state[1]["fingerabdruck"] == hashlib.sha256(synthetic).hexdigest()[:8]
        assert sic.schluessel_zustand({mail: b"changed"})[1]["fingerabdruck"] != state[1]["fingerabdruck"]
        password = secrets.token_urlsafe(36)
        package, _, names = sic.schluessel_sicherung(password, geschuetzte_inhalte=pipe)
        assert names == ["app_secret", "mail.env"]
        assert synthetic not in package
        with tarfile.open(fileobj=io.BytesIO(sic.entschluesseln(package, password)), mode="r:gz") as t:
            assert t.extractfile("mail.env").read() == synthetic
            assert t.getmember("mail.env").mode == 0o600
            assert t.extractfile("app_secret").read() == local.read_bytes()
            assert synthetic not in t.extractfile("WIEDERHERSTELLUNG.txt").read()
        print("PASS: Schlüssel-Pipe, Fingerabdruck, verschlüsseltes Paket, Wiederherstellung und Dateirechte")


if __name__ == "__main__":
    main()
