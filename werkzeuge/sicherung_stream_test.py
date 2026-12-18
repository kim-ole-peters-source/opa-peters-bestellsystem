#!/usr/bin/env python3
"""Synthetische Kompatibilitäts- und Speicherregression. Keine Produktivdaten."""
import argparse
import hashlib
import io
import os
import resource
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sicherung as sic
import sicherung_datei as sd
from cryptography.fernet import InvalidToken

KW = 'synthetische-Probe-Lotus-Mandel-2026!'
KW2 = 'zweites-Probe-Kennwort-Karamell-2026!'


def digest(f):
    h = hashlib.sha256()
    while True:
        x = f.read(sd.BLOCK)
        if not x:
            return h.digest()
        h.update(x)


def small(tmp):
    p = tmp / 'paket.verschluesselt'
    for size in (0, 1, 15, 16, 17, 47, 48, 49, 786383, 786384, 786385, 1048575, 1048576, 1048577, 3000007):
        data = os.urandom(size)
        # Neue Datei mit bisheriger Bibliotheks-API entschlüsseln.
        with p.open('wb') as f:
            sd.verschluesseln(io.BytesIO(data), f, KW, sic._schluessel_aus_kennwort)
        assert sic.entschluesseln(p.read_bytes(), KW) == data, size
        # Alte Byte-Sicherung mit der neuen Datei-API entschlüsseln.
        p.write_bytes(sic.verschluesseln(data, KW))
        with sic.paket_lesbar(p, KW) as f:
            assert f.read() == data, size
    print('OK 30 bidirektionale Fernet-Kompatibilitätsprüfungen', flush=True)
    original = p.read_bytes()
    for i, bad in enumerate((original[:-1], original[:-4], original[:22], original+b'AAAA', b'\x1f\x8b'+original[2:], original[:100]+bytes([original[100]^1])+original[101:], original[:50]+b'!'+original[51:])):
        p.write_bytes(bad)
        try:
            with sic.paket_lesbar(p, KW):
                raise AssertionError(f'Nicht authentifizierte Datei freigegeben: {i}')
        except InvalidToken:
            pass
    p.write_bytes(original)
    try:
        with sic.paket_lesbar(p, KW2):
            raise AssertionError('Falsches Kennwort akzeptiert')
    except InvalidToken:
        pass
    print('OK 8 Authentifizierungs-/Manipulationsprüfungen; kein Klartext freigegeben', flush=True)


def large(tmp, mib):
    p = tmp / 'gross.verschluesselt'
    download = tmp / 'download.verschluesselt'
    # Ein tatsächliches großes verschlüsseltes Paket, kein Sparse-File als Ergebnis.
    # Daten werden reproduzierbar in Blöcken produziert, ohne große Byte-Arrays.
    h = hashlib.sha256()
    with tempfile.TemporaryFile(dir=tmp) as source:
        for i in range(mib):
            data = hashlib.shake_256(i.to_bytes(8, 'big')).digest(sd.BLOCK)
            h.update(data)
            source.write(data)
        source.seek(0)
        with p.open('wb') as f:
            sd.verschluesseln(source, f, KW, sic._schluessel_aus_kennwort)
    print(f'OK verschlüsselte Datei: {p.stat().st_size/1024**2:.1f} MiB', flush=True)
    with sic.paket_lesbar(p, KW) as f:
        assert digest(f) == h.digest()
        f.seek(0)
        with download.open('wb') as out:
            sd.verschluesseln(f, out, KW2, sic._schluessel_aus_kennwort)
    with sic.paket_lesbar(download, KW2) as f:
        assert digest(f) == h.digest()
    print(f'OK Wiederherstellung und erneute Verschlüsselung, SHA256 identisch, Spitzen-RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024:.1f} MiB', flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--mib', type=int, default=0)
    args = parser.parse_args()
    resource.setrlimit(resource.RLIMIT_AS, (512*1024**2, 512*1024**2))
    with tempfile.TemporaryDirectory(dir=os.getcwd()) as d:
        tmp = Path(d)
        small(tmp)
        if args.mib:
            large(tmp, args.mib)


if __name__ == '__main__':
    main()
