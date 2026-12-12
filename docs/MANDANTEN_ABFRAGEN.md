# Mandantenbezug der Abfragen – verbindliche Liste

**Stand:** 12.12.2026 18:09 · **Offene Abfragen:** 6 (zusätzlich 177 Buchhaltungs-Abfragen, die zentral über die Mandantenbindung abgesichert sind)

Automatisch erzeugt mit `python3 werkzeuge/mandanten_bericht.py`.
Nach jedem Arbeitspaket neu erzeugen, dann stimmt der Stand.

**Was hier steht:** jede Datenbankabfrage auf eine Tabelle, die einem
Unternehmen gehört, in deren Umgebung `unternehmen_id` nicht vorkommt.

**Was das bedeutet:** heute kann daraus nichts austreten, weil es nur
ein Unternehmen gibt. Vor dem zweiten Unternehmen muss diese Liste leer
sein – und zusätzlich müssen die unternehmensübergreifenden
Zugriffstests bestanden sein. Die Liste allein ist **kein**
Sicherheitsnachweis: dass eine Abfrage hier fehlt, heißt nur, dass sie
`unternehmen_id` erwähnt.

**Bearbeitungsstand:** `offen` = noch nicht abgesichert · `zentral abgesichert` = **nur** eine zentrale Sperre, KEINE erledigte Mandantentrennung (Freigabeblocker B-6): die Buchhaltungsdatei gehört genau einem Unternehmen, jede Adresse und jeder Hintergrundlauf wird für andere Unternehmen gesperrt (kein Zeilenfilter in der Abfrage; getestet in `werkzeuge/ap10test_web.py`, Gruppe T) · `erledigt` = abgesichert und getestet.
Eine abgesicherte Abfrage verschwindet beim nächsten Erzeugen von
selbst aus der Liste.

## Überblick je Arbeitspaket

| Arbeitspaket | Offene Abfragen | Betroffene Tabellen |
|---|---:|---|
| AP10 (zentral abgesichert) | 177 | abhol_protokoll, anforderungen, belege, buchungen, gelernt, importe, konten, lieferanten, monate, positionen, positionen_gelesen, quellen, quellen_gesehen, quellen_versuche, regeln, uebersprungen, zuordnung |
| AP11 | 5 | time_entries, time_export_logs |
| AP12 | 1 | push_subscriptions |

| **Summe** | **183** | |

## AP10 – 177 Abfragen

| Datei | Zeile | Funktion | Tabelle | Abfrage | Stand |
|---|---:|---|---|---|---|
| `app.py` | 3681 | `bh_erinnerung_text` | `belege` | `SELECT COUNT(*) FROM belege WHERE substr(datum,1,7)=? AND status='neu'", (monat,)).fetchone()[0] z["unsicher"] = con.exe` | zentral abgesichert |
| `app.py` | 3682 | `bh_erinnerung_text` | `belege` | `SELECT COUNT(*) FROM belege WHERE status='unsicher'").fetchone()[0] z["portal"] = con.execute("SELECT COUNT(*) FROM bele` | zentral abgesichert |
| `app.py` | 3683 | `bh_erinnerung_text` | `belege` | `SELECT COUNT(*) FROM belege WHERE substr(datum,1,7)=? AND status='portal'", (monat,)).fetchone()[0] con.close() name = f` | zentral abgesichert |
| `app.py` | 3712 | `bh_monatserinnerung` | `monate` | `SELECT 1 FROM monate WHERE monat=? AND abgeschlossen_am IS NOT NULL AND abgeschlossen_am != ''", (vormonat,)).fetchone()` | zentral abgesichert |
| `app.py` | 3713 | `bh_monatserinnerung` | `belege` | `SELECT 1 FROM belege WHERE substr(datum,1,7)=? UNION SELECT 1 FROM buchungen WHERE substr(datum,1,7)=? LIMIT 1", (vormon` | zentral abgesichert |
| `app.py` | 3713 | `bh_monatserinnerung` | `buchungen` | `SELECT 1 FROM buchungen WHERE substr(datum,1,7)=? LIMIT 1", (vormonat, vormonat)).fetchone() if schon or abgeschlossen o` | zentral abgesichert |
| `app.py` | 9647 | `show_bh_beleg` | `belege` | `SELECT * FROM belege WHERE id=?", (bid,)).fetchone() if bid.isdigit() else None if not b: con.close() return self.send` | zentral abgesichert |
| `app.py` | 9651 | `show_bh_beleg` | `zuordnung` | `SELECT bu.* FROM zuordnung z JOIN buchungen bu ON bu.id=z.buchung_id WHERE z.beleg_id=?", (b["id"],)).fetchall() con.clo` | zentral abgesichert |
| `app.py` | 9716 | `show_bh_datei` | `belege` | `SELECT * FROM belege WHERE id=?", (bid,)).fetchone() if bid.isdigit() else None con.close() if not b: return self.send_e` | zentral abgesichert |
| `app.py` | 9761 | `handle_bh_beleg_upload` | `belege` | `SELECT * FROM belege WHERE id=?", (int(ersetzt),)).fetchone() if alt and alt["status"] == "portal": bh.beleg_aendern(int` | zentral abgesichert |
| `app.py` | 9800 | `handle_bh_beleg_speichern` | `belege` | `SELECT status FROM belege WHERE id=?", (int(bid),)).fetchone() con.close() bh.beleg_aendern(int(bid), felder) ganz = boo` | zentral abgesichert |
| `app.py` | 9850 | `show_bh_buchung` | `buchungen` | `SELECT * FROM buchungen WHERE id=?", (bid,)).fetchone() if bid.isdigit() else None if not bu: con.close() return self.` | zentral abgesichert |
| `app.py` | 9854 | `show_bh_buchung` | `zuordnung` | `SELECT b.* FROM zuordnung z JOIN belege b ON b.id=z.beleg_id WHERE z.buchung_id=?", (bu["id"],)).fetchall() kand = bh.ka` | zentral abgesichert |
| `app.py` | 9857 | `show_bh_buchung` | `konten` | `SELECT name FROM konten WHERE id=?", (bu["konto_id"],)).fetchone() con.close() monat = (bu["datum"] or "")[:7] zugeordne` | zentral abgesichert |
| `app.py` | 9966 | `handle_bh_konto_upload` | `buchungen` | `SELECT MAX(datum) FROM buchungen WHERE import_id=(SELECT MAX(id) FROM importe)").fetchone()[0] z.close() monat = (letzte` | zentral abgesichert |
| `app.py` | 9966 | `handle_bh_konto_upload` | `importe` | `SELECT MAX(id) FROM importe)").fetchone()[0] z.close() monat = (letzter or "")[:7] or bh.jetzt().strftime("%Y-%m") self.` | zentral abgesichert |
| `app.py` | 10043 | `bh_adresse_raten` | `belege` | `SELECT lieferant, mail_von FROM belege WHERE mail_von != '' ORDER BY id DESC").fetchall(): if woerter & bh._woerter(b["l` | zentral abgesichert |
| `app.py` | 10048 | `bh_adresse_raten` | `lieferanten` | `SELECT * FROM lieferanten WHERE muster LIKE '%@%'").fetchall(): if woerter & bh._woerter(r["name"]): return r["mus` | zentral abgesichert |
| `app.py` | 10072 | `bh_anfordern_html` | `anforderungen` | `SELECT * FROM anforderungen WHERE buchung_id=? ORDER BY id DESC", (bu["id"],)).fetchall() con.close() an = self.bh_adres` | zentral abgesichert |
| `app.py` | 10236 | `show_bh_einkauf` | `belege` | `SELECT * FROM belege WHERE art='ER' AND status NOT IN ('ignoriert','doppelt','portal') AND datum >= ? ORDER BY datum DES` | zentral abgesichert |
| `app.py` | 11202 | `bh_summen` | `buchungen` | `SELECT COALESCE(SUM(CASE WHEN betrag<0 THEN -betrag END),0) aus, COALESCE(SUM(CASE WHEN betrag>0 THEN betrag END),0) ein` | zentral abgesichert |
| `app.py` | 11217 | `bh_pruefpunkte` | `buchungen` | `SELECT * FROM buchungen WHERE substr(datum,1,7)=? AND status='offen' ORDER BY ABS(betrag) DESC", (monat,)).fetchall() vo` | zentral abgesichert |
| `app.py` | 11218 | `bh_pruefpunkte` | `buchungen` | `SELECT COUNT(*) FROM buchungen WHERE substr(datum,1,7)=? AND status='vorschlag'", (monat,)).fetchone()[0] unsicher = con` | zentral abgesichert |
| `app.py` | 11219 | `bh_pruefpunkte` | `belege` | `SELECT * FROM belege WHERE status='unsicher' ORDER BY id DESC").fetchall() portal = con.execute("SELECT COUNT(*) FROM be` | zentral abgesichert |
| `app.py` | 11220 | `bh_pruefpunkte` | `belege` | `SELECT COUNT(*) FROM belege WHERE status='portal'").fetchone()[0] neu = con.execute("SELECT COUNT(*) FROM belege WHERE s` | zentral abgesichert |
| `app.py` | 11221 | `bh_pruefpunkte` | `belege` | `SELECT COUNT(*) FROM belege WHERE status='neu' AND sicher=0 AND substr(datum,1,7)=?", (monat,)).fetchone()[0] konten = c` | zentral abgesichert |
| `app.py` | 11222 | `bh_pruefpunkte` | `konten` | `SELECT k.name, MAX(b.datum) bis FROM konten k LEFT JOIN buchungen b ON b.konto_id=k.id GROUP BY k.id").fetchall() # Ausg` | zentral abgesichert |
| `app.py` | 11228 | `bh_pruefpunkte` | `buchungen` | `SELECT gegenpartei, substr(datum,1,7) m, -SUM(betrag) s FROM buchungen WHERE betrag<0 AND substr(datum,1,7) IN (?,?,?,?)` | zentral abgesichert |
| `app.py` | 11230 | `bh_pruefpunkte` | `buchungen` | `SELECT DISTINCT gegenpartei FROM buchungen WHERE substr(datum,1,7) < ?", (monat,))} hat_vormonate = con.execute("SELECT ` | zentral abgesichert |
| `app.py` | 11231 | `bh_pruefpunkte` | `buchungen` | `SELECT 1 FROM buchungen WHERE substr(datum,1,7) < ? LIMIT 1", (monat,)).fetchone() neue = con.execute("SELECT gegenparte` | zentral abgesichert |
| `app.py` | 11232 | `bh_pruefpunkte` | `buchungen` | `SELECT gegenpartei, MIN(datum) d, SUM(betrag) s FROM buchungen WHERE substr(datum,1,7)=? AND betrag<0 GROUP BY gegenpart` | zentral abgesichert |
| `app.py` | 11278 | `show_bh_uebersicht` | `quellen` | `SELECT * FROM quellen ORDER BY name").fetchall() letzter = bh.einstellung(con, "letzter_lauf") adresse = bh.einstellung(` | zentral abgesichert |
| `app.py` | 11281 | `show_bh_uebersicht` | `monate` | `SELECT * FROM monate WHERE monat=?", (monat,)).fetchone() belege_monat = con.execute("SELECT COUNT(*) FROM belege WHERE ` | zentral abgesichert |
| `app.py` | 11282 | `show_bh_uebersicht` | `belege` | `SELECT COUNT(*) FROM belege WHERE substr(datum,1,7)=? AND status NOT IN ('ignoriert','doppelt','unsicher')", (monat,)).f` | zentral abgesichert |
| `app.py` | 11283 | `show_bh_uebersicht` | `belege` | `SELECT * FROM belege WHERE status NOT IN ('ignoriert','doppelt') ORDER BY id DESC LIMIT 6").fetchall() auto = con.execut` | zentral abgesichert |
| `app.py` | 11284 | `show_bh_uebersicht` | `zuordnung` | `SELECT COUNT(DISTINCT z.buchung_id) FROM zuordnung z JOIN buchungen b ON b.id=z.buchung_id WHERE substr(b.datum,1,7)=? A` | zentral abgesichert |
| `app.py` | 11385 | `show_bh_bank` | `konten` | `SELECT k.*, MAX(b.datum) bis FROM konten k LEFT JOIN buchungen b ON b.konto_id=k.id GROUP BY k.id ORDER BY k.name").fetc` | zentral abgesichert |
| `app.py` | 11387 | `show_bh_bank` | `buchungen` | `SELECT * FROM buchungen WHERE substr(datum,1,7)=? ORDER BY datum DESC, id DESC", (monat,)).fetchall() zuord = {} for r i` | zentral abgesichert |
| `app.py` | 11389 | `show_bh_bank` | `zuordnung` | `SELECT z.buchung_id, b.id, b.lieferant, b.rechnungsnr, b.art, b.bar, b.dauer FROM zuordnung z JOIN belege b ON b.id=z.be` | zentral abgesichert |
| `app.py` | 11391 | `show_bh_bank` | `belege` | `SELECT * FROM belege WHERE id IN (SELECT vorschlag_id FROM buchungen WHERE vorschlag_id IS NOT NULL)")} con.close() if s` | zentral abgesichert |
| `app.py` | 11391 | `show_bh_bank` | `buchungen` | `SELECT vorschlag_id FROM buchungen WHERE vorschlag_id IS NOT NULL)")} con.close() if suche: buchungen = suche_filter(buc` | zentral abgesichert |
| `app.py` | 11478 | `show_bh_belege` | `zuordnung` | `SELECT beleg_id FROM zuordnung")} unsicher = con.execute("SELECT * FROM belege WHERE status='unsicher' ORDER BY id DESC"` | zentral abgesichert |
| `app.py` | 11479 | `show_bh_belege` | `belege` | `SELECT * FROM belege WHERE status='unsicher' ORDER BY id DESC").fetchall() portal = con.execute("SELECT * FROM belege WH` | zentral abgesichert |
| `app.py` | 11480 | `show_bh_belege` | `belege` | `SELECT * FROM belege WHERE status='portal' ORDER BY id DESC").fetchall() im_monat = con.execute("SELECT * FROM belege WH` | zentral abgesichert |
| `app.py` | 11481 | `show_bh_belege` | `belege` | `SELECT * FROM belege WHERE substr(COALESCE(NULLIF(datum,''), erstellt),1,7)=? AND status NOT IN ('unsicher','portal') OR` | zentral abgesichert |
| `app.py` | 11482 | `show_bh_belege` | `belege` | `SELECT * FROM belege WHERE status IN ('ignoriert','doppelt') ORDER BY id DESC LIMIT 300").fetchall() zuletzt = con.execu` | zentral abgesichert |
| `app.py` | 11483 | `show_bh_belege` | `belege` | `SELECT * FROM belege WHERE status NOT IN ('ignoriert','doppelt') ORDER BY id DESC LIMIT 40").fetchall() uebersprungen = ` | zentral abgesichert |
| `app.py` | 11484 | `show_bh_belege` | `uebersprungen` | `SELECT * FROM uebersprungen WHERE uebernommen=0 ORDER BY id DESC LIMIT 200").fetchall() if filt == "ignoriert" else [] #` | zentral abgesichert |
| `app.py` | 11627 | `bh_lieferanten_daten` | `belege` | `SELECT * FROM belege WHERE art IN ('ER','GS') AND status NOT IN ('ignoriert','doppelt','unsicher','portal') AND substr(d` | zentral abgesichert |
| `app.py` | 11628 | `bh_lieferanten_daten` | `buchungen` | `SELECT * FROM buchungen WHERE status='offen' AND betrag<0 AND substr(datum,1,4)=?", (jahr,)).fetchall() belegt = {r["bel` | zentral abgesichert |
| `app.py` | 11629 | `bh_lieferanten_daten` | `zuordnung` | `SELECT beleg_id FROM zuordnung")} gelernt = {r["absender"]: r["urteil"] for r in con.execute("SELECT * FROM gelernt WHER` | zentral abgesichert |
| `app.py` | 11630 | `bh_lieferanten_daten` | `gelernt` | `SELECT * FROM gelernt WHERE titel='*'")} con.close() liste = {} for b in belege: key = bh.schluessel_text(b["liefe` | zentral abgesichert |
| `app.py` | 11754 | `show_bh_export` | `monate` | `SELECT * FROM monate WHERE monat=?", (monat,)).fetchone() abschluesse = {r["monat"]: r for r in con.execute("SELECT * FR` | zentral abgesichert |
| `app.py` | 11755 | `show_bh_export` | `monate` | `SELECT * FROM monate")} unsicher = con.execute("SELECT COUNT(*) FROM belege WHERE status='unsicher'").fetchone()[0] er =` | zentral abgesichert |
| `app.py` | 11756 | `show_bh_export` | `belege` | `SELECT COUNT(*) FROM belege WHERE status='unsicher'").fetchone()[0] er = con.execute("SELECT COUNT(*) FROM belege WHERE ` | zentral abgesichert |
| `app.py` | 11757 | `show_bh_export` | `belege` | `SELECT COUNT(*) FROM belege WHERE art IN ('ER','GS') AND status NOT IN ('ignoriert','doppelt','portal','unsicher') AND s` | zentral abgesichert |
| `app.py` | 11758 | `show_bh_export` | `belege` | `SELECT COUNT(*) FROM belege WHERE art='AR' AND status NOT IN ('ignoriert','doppelt','portal','unsicher') AND substr(datu` | zentral abgesichert |
| `app.py` | 11759 | `show_bh_export` | `konten` | `SELECT k.name, MAX(b.datum) bis FROM konten k LEFT JOIN buchungen b ON b.konto_id=k.id GROUP BY k.id").fetchall() nachtr` | zentral abgesichert |
| `app.py` | 11760 | `show_bh_export` | `belege` | `SELECT COUNT(*) FROM belege b JOIN monate m ON m.monat=substr(b.datum,1,7) WHERE b.erstellt > m.abgeschlossen_am AND b.s` | zentral abgesichert |
| `app.py` | 11816 | `show_bh_einstellungen` | `quellen` | `SELECT * FROM quellen ORDER BY name").fetchall() namen = bh.einstellung(con, "eigene_namen") domains = bh.einstellung(co` | zentral abgesichert |
| `app.py` | 11821 | `show_bh_einstellungen` | `gelernt` | `SELECT * FROM gelernt ORDER BY erstellt DESC").fetchall() regeln = con.execute("SELECT * FROM regeln ORDER BY name").fet` | zentral abgesichert |
| `app.py` | 11822 | `show_bh_einstellungen` | `regeln` | `SELECT * FROM regeln ORDER BY name").fetchall() importe = con.execute("SELECT i.*, k.name konto FROM importe i LEFT JOIN` | zentral abgesichert |
| `app.py` | 11823 | `show_bh_einstellungen` | `importe` | `SELECT i.*, k.name konto FROM importe i LEFT JOIN konten k ON k.id=i.konto_id ORDER BY i.id DESC LIMIT 5").fetchall() co` | zentral abgesichert |
| `app.py` | 11936 | `handle_bh_sammel` | `buchungen` | `SELECT * FROM buchungen WHERE id IN ({','.join('?' for _ in ids)}) AND status != 'zugeordnet'", ids).fetchall() vorhande` | zentral abgesichert |
| `app.py` | 11937 | `handle_bh_sammel` | `regeln` | `SELECT muster FROM regeln")} con.close() if aktion == "offen": con = bh.db() regel_ids = {r["regel_id"] for r` | zentral abgesichert |
| `app.py` | 11942 | `handle_bh_sammel` | `regeln` | `SELECT muster FROM regeln WHERE id IN ({','.join('?' for _ in regel_ids)})", list(regel_ids))] if regel_ids else [] con.` | zentral abgesichert |
| `app.py` | 12008 | `show_bh_uebersprungen_datei` | `uebersprungen` | `SELECT * FROM uebersprungen WHERE id=?", (eid,)).fetchone() if eid.isdigit() else None con.close() pfad = bh.uebersprung` | zentral abgesichert |
| `app.py` | 12066 | `show_bh_protokoll` | `quellen` | `SELECT id, name FROM quellen ORDER BY name").fetchall() if not qid.isdigit() and quellen: qid = str(quellen[0]["id"]) qu` | zentral abgesichert |
| `app.py` | 12070 | `show_bh_protokoll` | `abhol_protokoll` | `SELECT * FROM abhol_protokoll WHERE quelle_id=? ORDER BY id DESC LIMIT 1500", (int(qid) if qid.isdigit() else -1,)).fetc` | zentral abgesichert |
| `belegabgleich.py` | 144 | `_betraege_nachtragen` | `zuordnung` | `SELECT DISTINCT buchung_id FROM zuordnung WHERE betrag IS NULL").fetchall(): zeile = con.execute("SELECT betrag FROM buc` | zentral abgesichert |
| `belegabgleich.py` | 145 | `_betraege_nachtragen` | `buchungen` | `SELECT betrag FROM buchungen WHERE id=?", (bu["buchung_id"],)).fetchone() if not zeile: continue rest = abs(zeile["betra` | zentral abgesichert |
| `belegabgleich.py` | 149 | `_betraege_nachtragen` | `zuordnung` | `SELECT z.beleg_id, b.betrag, b.dauer FROM zuordnung z JOIN belege b ON b.id=z.beleg_id WHERE z.buchung_id=? ORDER BY z.b` | zentral abgesichert |
| `belegabgleich.py` | 228 | `beleg_offen` | `zuordnung` | `SELECT COALESCE(SUM(COALESCE(betrag,0)+COALESCE(erlass,0)),0) FROM zuordnung WHERE beleg_id=?", (beleg["id"],)).fetchone` | zentral abgesichert |
| `belegabgleich.py` | 230 | `beleg_offen` | `zuordnung` | `SELECT COALESCE(SUM(COALESCE(betrag,0)+COALESCE(erlass,0)),0) FROM zuordnung WHERE beleg_id=? AND buchung_id != ?", (bel` | zentral abgesichert |
| `belegabgleich.py` | 237 | `buchung_rest` | `zuordnung` | `SELECT z.betrag, b.art FROM zuordnung z JOIN belege b ON b.id=z.beleg_id WHERE z.buchung_id=?", (bu["id"],)): belegt += ` | zentral abgesichert |
| `belegabgleich.py` | 246 | `buchung_zustand` | `zuordnung` | `SELECT COUNT(*) FROM zuordnung WHERE buchung_id=?", (bu["id"],)).fetchone()[0] if n: rest = buchung_rest(con, bu) dauer ` | zentral abgesichert |
| `belegabgleich.py` | 249 | `buchung_zustand` | `zuordnung` | `SELECT 1 FROM zuordnung z JOIN belege b ON b.id=z.beleg_id WHERE z.buchung_id=? AND b.dauer=1", (bu["id"],)).fetchone() ` | zentral abgesichert |
| `belegabgleich.py` | 383 | `_kontoauszug_importieren` | `buchungen` | `SELECT 1 FROM buchungen WHERE schluessel=?", (schluessel,)).fetchone(): doppelt += 1 continue` | zentral abgesichert |
| `belegabgleich.py` | 422 | `_konto` | `konten` | `SELECT COUNT(*) FROM konten").fetchone()[0] if not iban and not (name or "").strip() and vorhandene != 1: raise ImportHi` | zentral abgesichert |
| `belegabgleich.py` | 426 | `_konto` | `konten` | `SELECT id FROM konten LIMIT 1").fetchone()["id"] if iban: z = con.execute("SELECT id FROM konten WHERE iban=?", (iban,))` | zentral abgesichert |
| `belegabgleich.py` | 444 | `_sichtbar` | `belege` | `SELECT * FROM belege WHERE status NOT IN ('ignoriert','doppelt','portal','unsicher') AND bar=0").fetchall() def _passend` | zentral abgesichert |
| `belegabgleich.py` | 456 | `bekannte_bestaetigte` | `zuordnung` | `SELECT bu.gegenpartei, bu.iban_gegen, b.lieferant FROM zuordnung z JOIN buchungen bu ON bu.id=z.buchung_id JOIN belege b` | zentral abgesichert |
| `belegabgleich.py` | 528 | `bewertete_kandidaten` | `zuordnung` | `SELECT beleg_id FROM zuordnung WHERE buchung_id=?", (bu["id"],))} ergebnis = [] for b in belege: if b["dauer"] or b["id"` | zentral abgesichert |
| `belegabgleich.py` | 626 | `abgleichen` | `buchungen` | `SELECT * FROM buchungen WHERE status IN ('offen','vorschlag')" + (" AND id=?" if nur_buchung else "") for bu in con.exec` | zentral abgesichert |
| `belegabgleich.py` | 683 | `_zuordnen_intern` | `zuordnung` | `SELECT z.beleg_id, z.betrag, b.art FROM zuordnung z JOIN belege b ON b.id=z.beleg_id WHERE z.buchung_id=?", (bu["id"],))` | zentral abgesichert |
| `belegabgleich.py` | 692 | `_zuordnen_intern` | `zuordnung` | `SELECT buchung_id, betrag FROM zuordnung WHERE beleg_id=? AND buchung_id != ?", (b["id"], bu["id"])).fetchall() wo = ", ` | zentral abgesichert |
| `belegabgleich.py` | 699 | `_zuordnen_intern` | `zuordnung` | `SELECT betrag, erlass FROM zuordnung WHERE buchung_id=? AND beleg_id=?", (bu["id"], b["id"])).fetchone() con.execute(` | zentral abgesichert |
| `belegabgleich.py` | 725 | `zuordnen` | `buchungen` | `SELECT * FROM buchungen WHERE id=?", (buchung_id,)).fetchone() if not bu: raise AbgleichFehler("Diese Zahlung gibt es ni` | zentral abgesichert |
| `belegabgleich.py` | 732 | `zuordnen` | `belege` | `SELECT * FROM belege WHERE id=?", (int(bid),)).fetchone() if not b: raise AbgleichFehler("Ein ausgewählter Beleg existie` | zentral abgesichert |
| `belegabgleich.py` | 740 | `zuordnen` | `zuordnung` | `SELECT z.beleg_id, z.betrag, b.art FROM zuordnung z JOIN belege b ON b.id=z.beleg_id WHERE z.buchung_id=?", (buchung_id,` | zentral abgesichert |
| `belegabgleich.py` | 749 | `zuordnen` | `zuordnung` | `SELECT buchung_id, betrag FROM zuordnung WHERE beleg_id=? AND buchung_id != ?", (b["id"], buchung_id)).fetchall() wo = "` | zentral abgesichert |
| `belegabgleich.py` | 764 | `zuordnen` | `buchungen` | `SELECT * FROM buchungen WHERE id=?", (buchung_id,)).fetchone()) con.commit() except AbgleichFehler: con.rollback() raise` | zentral abgesichert |
| `belegabgleich.py` | 784 | `bestaetigen` | `buchungen` | `SELECT * FROM buchungen WHERE id=?", (buchung_id,)).fetchone() if not bu: raise AbgleichFehler("Diese Zahlung gibt es ni` | zentral abgesichert |
| `belegabgleich.py` | 794 | `bestaetigen` | `belege` | `SELECT * FROM belege WHERE id=?", (ids[0],)).fetchone() offen = beleg_offen(con, b, ausser_buchung=buchung_id) if offen ` | zentral abgesichert |
| `belegabgleich.py` | 810 | `loesen` | `zuordnung` | `SELECT * FROM zuordnung WHERE buchung_id=?" + (" AND beleg_id=?" if beleg_id else ""), (buchung_id, beleg_id) if beleg_i` | zentral abgesichert |
| `belegabgleich.py` | 818 | `loesen` | `zuordnung` | `SELECT 1 FROM zuordnung WHERE buchung_id=?", (buchung_id,)).fetchone(): con.execute("UPDATE buchungen SET status='offen'` | zentral abgesichert |
| `belegabgleich.py` | 853 | `ohne_beleg` | `buchungen` | `SELECT * FROM buchungen WHERE id=?", (buchung_id,)).fetchone() if not bu: raise AbgleichFehler("Diese Zahlung gibt es ni` | zentral abgesichert |
| `belegabgleich.py` | 856 | `ohne_beleg` | `zuordnung` | `SELECT * FROM zuordnung WHERE buchung_id=?", (buchung_id,)).fetchall(): _log(con, "geloest", buchung_id, z["beleg_id"], ` | zentral abgesichert |
| `belegabgleich.py` | 894 | `bewegungen` | `buchungen` | `SELECT bu.*, k.name AS konto_name FROM buchungen bu LEFT JOIN konten k ON k.id=bu.konto_id WHERE 1=1", [] if monat: sql ` | zentral abgesichert |
| `belegabgleich.py` | 946 | `dokument_verwendung` | `belege` | `SELECT * FROM belege WHERE doc_id=?", (doc_id,)).fetchall(): ergebnis["belege"].append(b) for z in con.execute("SELECT z` | zentral abgesichert |
| `belegabgleich.py` | 948 | `dokument_verwendung` | `zuordnung` | `SELECT z.*, bu.datum, bu.gegenpartei, bu.betrag AS bbetrag FROM zuordnung z JOIN buchungen bu ON bu.id=z.buchung_id WHER` | zentral abgesichert |
| `belegabgleich.py` | 975 | `archiv_lage` | `belege` | `SELECT COUNT(*) FROM belege WHERE datei != '' AND datei NOT LIKE 'doc:%'").fetchone()[0] uebernommen = con.execute("SELE` | zentral abgesichert |
| `belegabgleich.py` | 976 | `archiv_lage` | `belege` | `SELECT COUNT(*) FROM belege WHERE datei != '' AND datei NOT LIKE 'doc:%' AND doc_id IS NOT NULL").fetchone()[0] neu = co` | zentral abgesichert |
| `belegabgleich.py` | 977 | `archiv_lage` | `belege` | `SELECT COUNT(*) FROM belege WHERE datei LIKE 'doc:%'").fetchone()[0] return {"alt_gesamt": alle, "alt_uebernommen": uebe` | zentral abgesichert |
| `belegabgleich.py` | 991 | `archiv_uebernehmen` | `belege` | `SELECT * FROM belege WHERE datei != '' AND datei NOT LIKE 'doc:%' ORDER BY id").fetchall(): if b["doc_id"]: bilanz["scho` | zentral abgesichert |
| `belegabgleich.py` | 1042 | `rechnungen_abgleichen` | `belege` | `SELECT doc_id FROM belege WHERE doc_id IS NOT NULL")} shas = {r["sha256"] for r in con.execute("SELECT sha256 FROM beleg` | zentral abgesichert |
| `belegabgleich.py` | 1043 | `rechnungen_abgleichen` | `belege` | `SELECT sha256 FROM belege")} finally: con.close() for r in rechnungen: if r["dokument_id"] in bekannt: continue` | zentral abgesichert |
| `belegabgleich.py` | 1111 | `monat_zahlen` | `buchungen` | `SELECT * FROM buchungen WHERE substr(datum,1,7)=?", [monat] if konto_id: sql += " AND konto_id=?" par.append(int(konto` | zentral abgesichert |
| `belegabgleich.py` | 1132 | `monat_status` | `monate` | `SELECT * FROM monate WHERE monat=?", (monat,)).fetchone() finally: con.close() markiert = (m["markiert"] if m else "") o` | zentral abgesichert |
| `belegabgleich.py` | 1165 | `monat_markieren` | `monate` | `SELECT markiert FROM monate WHERE monat=?", (monat,)).fetchone() con.execute(` | zentral abgesichert |
| `belegabgleich.py` | 1209 | `steuerberater_paket` | `konten` | `SELECT * FROM konten")} buchungen = con.execute("SELECT * FROM buchungen WHERE substr(datum,1,7)=? ORDER BY datum, id", ` | zentral abgesichert |
| `belegabgleich.py` | 1210 | `steuerberater_paket` | `buchungen` | `SELECT * FROM buchungen WHERE substr(datum,1,7)=? ORDER BY datum, id", (monat,)).fetchall() vollstaendig = zahlen["fehle` | zentral abgesichert |
| `belegabgleich.py` | 1243 | `steuerberater_paket` | `zuordnung` | `SELECT z.*, b.lieferant, b.rechnungsnr, b.betrag AS belegbetrag, b.datum AS belegdatum, b.art AS belegart, b.dauer, b.id` | zentral abgesichert |
| `belegabgleich.py` | 1244 | `steuerberater_paket` | `buchungen` | `SELECT id FROM buchungen WHERE substr(datum,1,7)=?)", (monat,)).fetchall(): zuordnungen.setdefault(zu["buchung_id"], [])` | zentral abgesichert |
| `belegabgleich.py` | 1249 | `steuerberater_paket` | `belege` | `SELECT * FROM belege WHERE id=?", (bid,)).fetchone() pfad = bh.beleg_pfad(b) if not pfad: fehlende` | zentral abgesichert |
| `belegabgleich.py` | 1294 | `steuerberater_paket` | `zuordnung` | `SELECT betrag, erlass FROM zuordnung WHERE beleg_id=?", (zu["beleg_id"],))) if offen_beleg: diff.a` | zentral abgesichert |
| `belegabgleich.py` | 1350 | `steuerberater_paket` | `belege` | `SELECT * FROM belege WHERE id=?", (bid,)).fetchone() alle = con.execute("SELECT z.*, bu.datum AS bdatum, bu.gegenpartei ` | zentral abgesichert |
| `belegabgleich.py` | 1351 | `steuerberater_paket` | `zuordnung` | `SELECT z.*, bu.datum AS bdatum, bu.gegenpartei AS bpartner FROM zuordnung z JOIN buchungen bu ON bu.id=z.buchung_id WHER` | zentral abgesichert |
| `belegabgleich.py` | 1454 | `_doc_ids` | `belege` | `SELECT doc_id FROM belege WHERE id IN ({','.join('?' * len(beleg_ids))}) AND doc_id IS NOT NULL", beleg_ids)] finally: c` | zentral abgesichert |
| `belegabgleich.py` | 1495 | `ablehnen` | `buchungen` | `SELECT * FROM buchungen WHERE id=?", (buchung_id,)).fetchone() if not bu: raise AbgleichFehler("Diese Zahlung gibt es ni` | zentral abgesichert |
| `belegabgleich.py` | 1516 | `notiz_speichern` | `buchungen` | `SELECT notiz FROM buchungen WHERE id=?", (buchung_id,)).fetchone() if not alt: raise AbgleichFehler("Diese Zahlung gibt ` | zentral abgesichert |
| `belegabgleich.py` | 1548 | `kontoauszuege` | `konten` | `SELECT id, name FROM konten")} liste = [] for d in con.execute("SELECT * FROM bank_dateien ORDER BY id DESC").fetchall()` | zentral abgesichert |
| `buchhaltung.py` | 247 | `init` | `belege` | `SELECT (SELECT COUNT(*) FROM belege) + (SELECT COUNT(*) FROM buchungen)").fetchone()[0] con.close() if not vorhanden: # ` | zentral abgesichert |
| `buchhaltung.py` | 247 | `init` | `buchungen` | `SELECT COUNT(*) FROM buchungen)").fetchone()[0] con.close() if not vorhanden: # AP10: nie mehr vorhandene Dokumente lösc` | zentral abgesichert |
| `buchhaltung.py` | 587 | `lieferant_aus_absender` | `lieferanten` | `SELECT name FROM lieferanten WHERE muster=?", (muster,)).fetchone() if row: return row["name"] if name: name =` | zentral abgesichert |
| `buchhaltung.py` | 608 | `beleg_anlegen` | `belege` | `SELECT id FROM belege WHERE sha256=?", (sha,)).fetchone() if alt: return alt["id"], False, "schon vorhanden" endung = os` | zentral abgesichert |
| `buchhaltung.py` | 688 | `beleg_anlegen` | `belege` | `SELECT * FROM belege WHERE id=?", (beleg_id,)).fetchone() if b["rechnungsnr"] and b["betrag"] is not None: zwilling = co` | zentral abgesichert |
| `buchhaltung.py` | 691 | `beleg_anlegen` | `belege` | `SELECT id FROM belege WHERE id != ? AND rechnungsnr = ? AND betrag = ? AND status NOT IN ('doppelt', 'ignoriert', 'unsic` | zentral abgesichert |
| `buchhaltung.py` | 705 | `portal_hinweis_anlegen` | `belege` | `SELECT id FROM belege WHERE sha256=?", (schluessel,)).fetchone(): return False jetzt_t = jetzt_text() con.execute(` | zentral abgesichert |
| `buchhaltung.py` | 720 | `beleg_aendern` | `belege` | `SELECT * FROM belege WHERE id=?", (beleg_id,)).fetchone() if not alt: con.close() return False aenderungen = {k: v for k` | zentral abgesichert |
| `buchhaltung.py` | 858 | `quelle_testen` | `quellen` | `SELECT * FROM quellen WHERE id=?", (quelle_id,)).fetchone() con.close() if not quelle: return False, "Quelle nicht gefun` | zentral abgesichert |
| `buchhaltung.py` | 964 | `merken` | `belege` | `SELECT status FROM belege WHERE id=?", (beleg_id,)).fetchone() if st and st["status"] == "unsicher": bericht.append(("un` | zentral abgesichert |
| `buchhaltung.py` | 1128 | `portal_abholen` | `quellen` | `SELECT * FROM quellen WHERE id=?", (quelle_id,)).fetchone() if not quelle or not quelle["aktiv"]: con.close() return 0, ` | zentral abgesichert |
| `buchhaltung.py` | 1151 | `portal_abholen` | `quellen_gesehen` | `SELECT 1 FROM quellen_gesehen WHERE quelle_id=? AND ordner=? AND uidvalidity=? AND uid=?", schluessel).fetchone(): conti` | zentral abgesichert |
| `buchhaltung.py` | 1225 | `quelle_abholen` | `quellen` | `SELECT * FROM quellen WHERE id=?", (quelle_id,)).fetchone() if quelle and quelle["art"] in PORTALE: con.close() return p` | zentral abgesichert |
| `buchhaltung.py` | 1233 | `quelle_abholen` | `uebersprungen` | `SELECT COUNT(*) FROM uebersprungen").fetchone()[0] v = None try: v = imap_verbinden(quelle) start = quelle["start_datum"` | zentral abgesichert |
| `buchhaltung.py` | 1258 | `quelle_abholen` | `quellen_gesehen` | `SELECT 1 FROM quellen_gesehen WHERE quelle_id=? AND ordner=? AND uidvalidity=? AND uid=?", schluessel).fetchone(): conti` | zentral abgesichert |
| `buchhaltung.py` | 1322 | `quelle_abholen` | `quellen_versuche` | `SELECT versuche FROM quellen_versuche WHERE quelle_id=? AND ordner=? AND uidvalidity=? AND uid=?", schluessel).fetchone(` | zentral abgesichert |
| `buchhaltung.py` | 1335 | `quelle_abholen` | `uebersprungen` | `SELECT COUNT(*) FROM uebersprungen").fetchone()[0] - vorher_uebersprungen meldung = f"{zahlen['gelesen']} Mails gelesen ` | zentral abgesichert |
| `buchhaltung.py` | 1367 | `_protokoll_eintrag` | `abhol_protokoll` | `DELETE FROM abhol_protokoll WHERE id <= (SELECT MAX(id) - 5000 FROM abhol_protokoll)") def quelle_neu_durchsuchen(quelle` | zentral abgesichert |
| `buchhaltung.py` | 1384 | `uebersprungen_merken` | `uebersprungen` | `SELECT 1 FROM uebersprungen WHERE sha256=?", (sha,)).fetchone(): return ordner = os.path.join(BASIS, "uebersprungen") os` | zentral abgesichert |
| `buchhaltung.py` | 1395 | `uebersprungen_merken` | `uebersprungen` | `SELECT id, datei FROM uebersprungen WHERE erstellt < ?", (grenze,)).fetchall(): try: os.remove(os.path.join(ordner, alt[` | zentral abgesichert |
| `buchhaltung.py` | 1412 | `uebersprungen_uebernehmen` | `uebersprungen` | `SELECT * FROM uebersprungen WHERE id=?", (eintrag_id,)).fetchone() con.close() if not e: return None, "Nicht gefunden." ` | zentral abgesichert |
| `buchhaltung.py` | 1455 | `lauf` | `quellen` | `SELECT id FROM quellen WHERE aktiv=1" + (" AND id=?" if auftrag else ""), ((auftrag,) if auftrag else ())).fetchall()] c` | zentral abgesichert |
| `buchhaltung.py` | 1539 | `konto_finden_oder_anlegen` | `konten` | `SELECT id FROM konten WHERE iban=?", (iban,)).fetchone() if row: return row["id"] if name: row = con.execute("SELECT i` | zentral abgesichert |
| `buchhaltung.py` | 1543 | `konto_finden_oder_anlegen` | `konten` | `SELECT id FROM konten WHERE name=?", (name,)).fetchone() if row: if iban: con.execute("UPDATE konten SET iban=? WH` | zentral abgesichert |
| `buchhaltung.py` | 1804 | `_bekannte_zuordnungen_alt` | `zuordnung` | `SELECT bu.gegenpartei, bu.iban_gegen, b.lieferant FROM zuordnung z JOIN buchungen bu ON bu.id=z.buchung_id JOIN belege b` | zentral abgesichert |
| `buchhaltung.py` | 1818 | `kandidaten` | `zuordnung` | `SELECT beleg_id FROM zuordnung")} bekannt = bekannte_zuordnungen(con) liste = [] zeilen = con.execute("SELECT * FROM bel` | zentral abgesichert |
| `buchhaltung.py` | 1821 | `kandidaten` | `belege` | `SELECT * FROM belege WHERE status NOT IN ('ignoriert', 'doppelt', 'portal', 'unsicher') AND dauer=0").fetchall() for b i` | zentral abgesichert |
| `buchhaltung.py` | 1842 | `regel_passt` | `regeln` | `SELECT * FROM regeln").fetchall(): muster = schluessel_text(r["muster"]) if muster and muster in text: return r["id"]` | zentral abgesichert |
| `buchhaltung.py` | 1857 | `_abgleichen_alt` | `zuordnung` | `SELECT beleg_id FROM zuordnung")} belege = con.execute("SELECT * FROM belege WHERE status NOT IN ('ignoriert', 'doppelt'` | zentral abgesichert |
| `buchhaltung.py` | 1858 | `_abgleichen_alt` | `belege` | `SELECT * FROM belege WHERE status NOT IN ('ignoriert', 'doppelt', 'portal', 'unsicher')").fetchall() dauer = [b for b in` | zentral abgesichert |
| `buchhaltung.py` | 1863 | `_abgleichen_alt` | `buchungen` | `SELECT * FROM buchungen WHERE status IN ('offen', 'vorschlag')").fetchall(): regel = regel_passt(con, buchung) if regel:` | zentral abgesichert |
| `buchhaltung.py` | 1907 | `_zuordnen_alt` | `buchungen` | `SELECT betrag FROM buchungen WHERE id=?", (buchung_id,)).fetchone() if bu: con.execute("UPDATE belege SET betrag=? WHERE` | zentral abgesichert |
| `buchhaltung.py` | 1930 | `_zuordnung_loesen_alt` | `zuordnung` | `SELECT COUNT(*) FROM zuordnung WHERE buchung_id=?", (buchung_id,)).fetchone()[0] if not rest: con.execute("UPDATE buchun` | zentral abgesichert |
| `buchhaltung.py` | 1971 | `monats_zahlen` | `buchungen` | `SELECT status, COUNT(*) n FROM buchungen WHERE substr(datum,1,7)=? GROUP BY status", (monat,)).fetchall() con.close() z ` | zentral abgesichert |
| `buchhaltung.py` | 1981 | `monate_mit_daten` | `buchungen` | `SELECT DISTINCT substr(datum,1,7) FROM buchungen WHERE datum != ''")} monate \|= {r[0] for r in con.execute("SELECT DISTI` | zentral abgesichert |
| `buchhaltung.py` | 1982 | `monate_mit_daten` | `belege` | `SELECT DISTINCT substr(datum,1,7) FROM belege WHERE datum != ''")} con.close() monate.add(jetzt().strftime("%Y-%m")) ret` | zentral abgesichert |
| `buchhaltung.py` | 2015 | `monatsexport` | `konten` | `SELECT * FROM konten")} buchungen = con.execute("SELECT * FROM buchungen WHERE substr(datum,1,7)=? ORDER BY datum, id", ` | zentral abgesichert |
| `buchhaltung.py` | 2016 | `monatsexport` | `buchungen` | `SELECT * FROM buchungen WHERE substr(datum,1,7)=? ORDER BY datum, id", (monat,)).fetchall() zuord = {} for r in con.exec` | zentral abgesichert |
| `buchhaltung.py` | 2018 | `monatsexport` | `zuordnung` | `SELECT z.buchung_id, b.* FROM zuordnung z JOIN belege b ON b.id=z.beleg_id"): zuord.setdefault(r["buchung_id"], []).appe` | zentral abgesichert |
| `buchhaltung.py` | 2020 | `monatsexport` | `belege` | `SELECT * FROM belege WHERE bar=1 AND substr(datum,1,7)=? AND status NOT IN ('ignoriert','doppelt','portal','unsicher')",` | zentral abgesichert |
| `buchhaltung.py` | 2021 | `monatsexport` | `monate` | `SELECT * FROM monate WHERE monat=?", (monat,)).fetchone() schon = set(json.loads(abschluss["belege"])) if abschluss and ` | zentral abgesichert |
| `buchhaltung.py` | 2023 | `monatsexport` | `zuordnung` | `SELECT beleg_id FROM zuordnung")} offene_rechnungen = con.execute( "SELECT * FROM belege WHERE substr(datum,1,7)=? AND b` | zentral abgesichert |
| `buchhaltung.py` | 2025 | `monatsexport` | `belege` | `SELECT * FROM belege WHERE substr(datum,1,7)=? AND bar=0 AND dauer=0 AND status NOT IN ('ignoriert','doppelt','portal','` | zentral abgesichert |
| `buchhaltung.py` | 2027 | `monatsexport` | `belege` | `SELECT * FROM belege WHERE status='portal'").fetchall() con.close() puffer = io.BytesIO() wurzel = f"Buchhaltung_{monat}` | zentral abgesichert |
| `buchhaltung.py` | 2219 | `positionen` | `positionen_gelesen` | `SELECT * FROM positionen_gelesen WHERE beleg_id=?", (beleg_id,)).fetchone() if gelesen: zeilen = [dict(r) for r in con.e` | zentral abgesichert |
| `buchhaltung.py` | 2221 | `positionen` | `positionen` | `SELECT * FROM positionen WHERE beleg_id=? ORDER BY nr", (beleg_id,))] return zeilen, gelesen["herkunft"] b = con.execute` | zentral abgesichert |
| `buchhaltung.py` | 2223 | `positionen` | `belege` | `SELECT * FROM belege WHERE id=?", (beleg_id,)).fetchone() if not b: return [], "" liste, herkunft = [], "" xml_pfa` | zentral abgesichert |
| `buchhaltung.py` | 2244 | `positionen` | `positionen` | `SELECT * FROM positionen WHERE beleg_id=? ORDER BY nr", (beleg_id,))], herkunft finally: con.close() def namens_aehnlich` | zentral abgesichert |
| `buchhaltung.py` | 2272 | `preisentwicklung` | `positionen` | `SELECT p.*, b.lieferant, b.datum, b.id AS bid FROM positionen p JOIN belege b ON b.id=p.beleg_id WHERE b.status NOT IN (` | zentral abgesichert |
| `buchhaltung.py` | 2339 | `gelerntes_urteil` | `gelernt` | `SELECT urteil FROM gelernt WHERE absender=? AND titel=?", (a, t)).fetchone() if r: return r["urteil"], ("immer von diese` | zentral abgesichert |
| `buchhaltung.py` | 2349 | `lernen` | `belege` | `SELECT * FROM belege WHERE id=?", (beleg_id,)).fetchone() if not b: return absender = parseaddr(b["mail_von"] or "")[1].` | zentral abgesichert |
| `buchhaltung.py` | 2453 | `belege_neu_pruefen` | `zuordnung` | `SELECT beleg_id FROM zuordnung")} quellen = {r["id"]: r for r in con.execute("SELECT id, alles_ist_beleg FROM quellen")}` | zentral abgesichert |
| `buchhaltung.py` | 2454 | `belege_neu_pruefen` | `quellen` | `SELECT id, alles_ist_beleg FROM quellen")} for b in con.execute("SELECT * FROM belege WHERE status IN ('neu', 'unsicher'` | zentral abgesichert |
| `buchhaltung.py` | 2455 | `belege_neu_pruefen` | `belege` | `SELECT * FROM belege WHERE status IN ('neu', 'unsicher')").fetchall(): if b["id"] in belegt or b["xml_datei"] or (b["dat` | zentral abgesichert |
| `buchhaltung.py` | 2547 | `vorschau` | `belege` | `SELECT * FROM belege WHERE id=?", (beleg_id,)).fetchone() con.close() if not b: return None pfad = beleg_pfad(b) if not ` | zentral abgesichert |

## AP11 – 5 Abfragen

| Datei | Zeile | Funktion | Tabelle | Abfrage | Stand |
|---|---:|---|---|---|---|
| `app.py` | 2546 | `get_time_entries` | `time_entries` | `SELECT * FROM time_entries WHERE work_date LIKE ?" params = [f"{month}%"] if employee: q += " AND employee_name LIKE ?" ` | offen |
| `app.py` | 2577 | `time_entry_by_id` | `time_entries` | `SELECT * FROM time_entries WHERE id=?", (entry_id,)).fetchone() con.close() return row def find_duplicate_time_entry(emp` | offen |
| `app.py` | 2588 | `find_duplicate_time_entry` | `time_entries` | `SELECT * FROM time_entries WHERE work_date=? AND employee_name = ? COLLATE NOCASE` | offen |
| `app.py` | 2714 | `latest_time_export_log` | `time_export_logs` | `SELECT * FROM time_export_logs ORDER BY id DESC LIMIT 1").fetchone() con.close() return row def auto_time_export_attempt` | offen |
| `app.py` | 2721 | `auto_time_export_attempted` | `time_export_logs` | `SELECT id FROM time_export_logs WHERE export_month=? AND auto=1 LIMIT 1", (month,)).fetchone() con.close() return bool(r` | offen |

## AP12 – 1 Abfragen

| Datei | Zeile | Funktion | Tabelle | Abfrage | Stand |
|---|---:|---|---|---|---|
| `app.py` | 2815 | `push_subscription_rows` | `push_subscriptions` | `SELECT * FROM push_subscriptions" if enabled_only: q += " WHERE enabled=1" rows = con.execute(q).fetchall() con.close() ` | offen |

---

*Erzeugt von `werkzeuge/mandanten_bericht.py`. Nicht von Hand ändern –
die Datei wird beim nächsten Lauf überschrieben.*
