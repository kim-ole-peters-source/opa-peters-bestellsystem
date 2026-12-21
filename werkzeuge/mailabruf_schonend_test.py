#!/usr/bin/env python3
"""Mailabruf schonend: bekannte Mails werden nicht erneut geladen, neueste zuerst, Grenze je Lauf. Ohne Netz.  python werkzeuge/mailabruf_schonend_test.py"""
import os
import sys, imaplib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import mailbasis as mb
mb.PAUSE_JE_NACHRICHT = 0
geholt = []
class F:
    def __init__(s,*a,**k): pass
    def login(s,*a): pass
    def select(s,*a,**k): return "OK", [b"1"]
    def search(s,*a): return "OK", [b"1 2 3 4 5"]
    def fetch(s,nr,was):
        if "HEADER" in was:
            return "OK",[(b"%s (RFC822.SIZE 100 BODY[HEADER.FIELDS (MESSAGE-ID)] {30}" % nr, b"Message-ID: <m%s@x>\r\n\r\n" % nr), b")"]
        geholt.append(nr); return "OK",[(b"1", b"Message-ID: <m%s@x>\r\n\r\ntext" % nr)]
    def logout(s): pass
imaplib.IMAP4_SSL = F
p = mb.ImapSmtpPostfach({"imap_host":"x","benutzer":"b","passwort":"p"})
r = list(p.abrufen("INBOX", bekannt=lambda mid: mid in ("<m2@x>","<m4@x>")))
print("geholt:", geholt, "OK" if geholt==[b"5",b"3",b"1"] else "FEHLER")
geholt.clear(); r = list(p.abrufen("INBOX", grenze=2)); print("grenze:", geholt, "OK" if geholt==[b"5",b"4"] else "FEHLER")
sys.exit(0 if geholt==[b"5",b"4"] else 1)
