#!/usr/bin/env python3
"""Vollständiger Sicherungs-/Migrations-/Downloadtest gegen eine lokale Testinstanz."""
import hashlib
import json
import os
import signal
import subprocess
import sys
import tarfile
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

HIER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HIER))
import lasttest as lt
import sicherung as sic
import update_helfer as helfer

PW = 'Test-Passwort-Schokolade-Karamell-2026!'
KW = 'Sorbet-Waffel-7Q!Kugelzeit'  # nur Testwert von lasttest
KW2 = 'Kirsche-7Q!Waffel-Mandel-Rosine'


def stop(p):
    p.send_signal(signal.SIGTERM)
    try:
        p.wait(30)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait()


def main():
    with tempfile.TemporaryDirectory(prefix='op-stream-web-') as tmp:
        daten = Path(tmp)/'daten'
        daten.mkdir()
        # Testmodus, lokale HTTP-Schnittstelle, keine E-Mail-Konten.
        lt.NOTZUGANG = ''
        extra = {'OP_MAIL_KONTEN_DATEI':'', 'SUCHE_INTERVALL':'3600', 'BENACHRICHTIGUNG_INTERVALL':'3600'}
        p = lt.starten(str(HIER), str(daten), extra)
        try:
            key = (daten/'ersteinrichtung.txt').read_text().strip()
            _, t, _ = lt.ruf('/admin/ersteinrichtung')
            lt.ruf('/admin/ersteinrichtung', {'schluessel':key,'name':'Test Betreiber','email':'chef@example.invalid','passwort':PW,'passwort2':PW,'op_merkmal':lt.merkmal(t)})
            _, t, _ = lt.ruf('/admin/login')
            _, _, k = lt.ruf('/admin/login', {'email':'chef@example.invalid','passwort':PW,'op_merkmal':lt.merkmal(t)})
            cookie = lt.cookie_von(k,'admin')
            assert cookie, 'Anmeldung'
            (daten/'uploads').mkdir(exist_ok=True)
            media = os.urandom(8*1024*1024)
            (daten/'uploads'/'test.bin').write_bytes(media)
            st,t,_ = lt.ruf('/admin/sicherung',cookie=cookie)
            assert st==200 and lt.merkmal(t), (st,t[:300])
            st,_,k = lt.ruf('/admin/sicherung/erzeugen', {'op_merkmal':lt.merkmal(t)},cookie=cookie)
            assert st in (302,303), st
            hist = json.loads((daten/'sicherungen'/'historie.json').read_text())
            e = max((e for e in hist if e['erfolg'] and e['art']=='manuell'),key=lambda e:e['zeit'])
            print('OK Anwendung erzeugt verschlüsselte vollständige Datensicherung',flush=True)
            _,t,_ = lt.ruf('/admin/sicherung',cookie=cookie)
            st,_,k = lt.ruf('/admin/sicherung/pruefen', {'id':e['id'],'op_merkmal':lt.merkmal(t)},cookie=cookie)
            assert st in (302,303), st
            url = urllib.parse.urlsplit(k['Location'])
            report = json.loads(urllib.parse.parse_qs(url.query)['bericht'][0])
            assert report['erfolg'], report['pruefungen']
            print('OK vollständige Wiederherstellungsprobe, Datenbankzählstände und Einstellungen',flush=True)
            _,t,_ = lt.ruf('/admin/sicherung',cookie=cookie)
            form={'id':e['id'],'op_merkmal':lt.merkmal(t),'kennwort':KW2,'bestaetigung':'falsch'}
            st,_,k=lt.ruf('/admin/sicherung/download',form,cookie=cookie)
            assert st in (302,303) and 'error=' in k['Location'], st
            _,t,_ = lt.ruf('/admin/sicherung',cookie=cookie)
            form.update({'bestaetigung':PW,'op_merkmal':lt.merkmal(t)})
            req=urllib.request.Request(lt.BASIS+'/admin/sicherung/download',data=urllib.parse.urlencode(form).encode(),headers={'Cookie':cookie})
            export=Path(tmp)/'test-download.verschluesselt'
            try:
                resp = lt.OEFFNER.open(req,timeout=60)
            except urllib.error.HTTPError as ex:
                raise AssertionError((ex.code,ex.headers.get('Location'))) from ex
            with resp, export.open('wb') as f:
                assert resp.status==200
                assert resp.headers['Content-Type']=='application/octet-stream'
                while block:=resp.read(1024*1024): f.write(block)
                assert f.tell()==int(resp.headers['Content-Length'])
            with sic.paket_lesbar(export,KW2) as source, tarfile.open(fileobj=source,mode='r:gz') as t:
                assert t.extractfile('daten/uploads/test.bin').read()==media
            print('OK geschützter HTTP-Download, falsches Adminpasswort abgewiesen, Datei vollständig lesbar',flush=True)
        finally:
            stop(p)
        os.environ.update({'DATA_DIR':str(daten),'SICHERUNG_KENNWORT':KW,'TEST_MODUS':'1','APP_SECRET':'lasttest-geheimnis','OP_MAIL_KONTEN_DATEI':''})
        stand=Path(tmp)/'stand.json'
        assert helfer.cmd_zaehlen(str(daten),str(stand))==0
        paketnam=Path(tmp)/'paket.json'
        # Tatsächlicher Update-Helfer als eigener Prozess (Vorlauf vor Installation).
        subprocess.run([sys.executable,str(HIER/'werkzeuge/update_helfer.py'),'sichern',str(paketnam)],cwd=HIER,check=True)
        paket=json.loads(paketnam.read_text())['pfad']
        subprocess.run([sys.executable,str(HIER/'werkzeuge/update_helfer.py'),'migrationsprobe',paket,str(stand)],cwd=HIER,check=True)
        print('OK tatsächlicher Update-Helfer: Backup, Restore, Start der Kopie, Datenbankintegrität und keine verlorenen Zeilen',flush=True)


if __name__=='__main__': main()
