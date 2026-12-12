# Mandantenbezug der Abfragen – verbindliche Liste

**Stand:** 08.12.2026 21:09 · **Offene Abfragen:** 172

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

**Bearbeitungsstand:** `offen` = noch nicht abgesichert · `erledigt` = abgesichert und getestet.
Eine abgesicherte Abfrage verschwindet beim nächsten Erzeugen von
selbst aus der Liste.

## Überblick je Arbeitspaket

| Arbeitspaket | Offene Abfragen | Betroffene Tabellen |
|---|---:|---|
| AP05 | 15 | cart_drafts, order_items, orders, pdf_files |
| AP07 | 19 | kb_bestellungen, kb_dokumente, kb_geloescht, kb_posten |
| AP09 | 10 | inventur_meldungen, inventur_posten, inventuren, rezept_zutaten, rezepte |
| AP10 | 122 | abhol_protokoll, anforderungen, belege, buchungen, gelernt, importe, konten, lieferanten, monate, positionen, positionen_gelesen, quellen, quellen_gesehen, quellen_versuche, regeln, uebersprungen, zuordnung |
| AP11 | 5 | time_entries, time_export_logs |
| AP12 | 1 | push_subscriptions |

| **Summe** | **172** | |

## AP05 – 15 Abfragen

| Datei | Zeile | Funktion | Tabelle | Abfrage | Stand |
|---|---:|---|---|---|---|
| `app.py` | 1824 | `get_orders` | `orders` | `SELECT * FROM orders").fetchall() con.close() rows = sorted(rows, key=order_created_sort_key, reverse=True) return rows ` | offen |
| `app.py` | 1866 | `get_open_order_product_quantities` | `order_items` | `SELECT oi.product_id, SUM(oi.quantity) AS total_quantity FROM order_items oi JOIN orders o ON o.id = oi.order_id WHERE o` | offen |
| `app.py` | 1937 | `get_order_items` | `order_items` | `SELECT * FROM order_items WHERE order_id=? AND deleted_at IS NULL ORDER BY category, product_name", (order_id,), ).fetch` | offen |
| `app.py` | 1983 | `get_cart_draft` | `cart_drafts` | `SELECT cart_json, updated_at FROM cart_drafts WHERE location_id=?", (location_id,)).fetchone() con.close() if not row: r` | offen |
| `app.py` | 2239 | `get_order_by_pdf_filename` | `orders` | `SELECT * FROM orders WHERE pdf_filename=?", (pdf_filename,)).fetchone() con.close() return row def store_pdf_file(filena` | offen |
| `app.py` | 2260 | `get_cached_pdf_file` | `pdf_files` | `SELECT pdf_data FROM pdf_files WHERE filename=?", (filename,)).fetchone() con.close() return bytes(row["pdf_data"]) if r` | offen |
| `app.py` | 2271 | `get_orders_by_ids` | `orders` | `SELECT * FROM orders WHERE id IN ({placeholders}) ORDER BY created_at, id", order_ids).fetchall() con.close() return row` | offen |
| `app.py` | 3588 | `bestellungen_vom_tag` | `orders` | `SELECT id, order_number, location, ordered_by, buyer_group, note, pdf_filename, order_image_filename, created_at FROM or` | offen |
| `app.py` | 3631 | `tageszusammenfassung_bauen` | `orders` | `SELECT pdf_data FROM orders WHERE id=?", (o["id"],)).fetchone() con.close() daten = r["pdf_data"] if r and r["pdf_data"]` | offen |
| `app.py` | 4351 | `bestell_positionen` | `order_items` | `SELECT * FROM order_items WHERE deleted_at IS NULL AND order_id IN ({placeholders})" if nur_offene: query += " AND compl` | offen |
| `app.py` | 4391 | `bestellungen_automatisch_erledigen` | `orders` | `SELECT o.id FROM orders o WHERE o.completed_at IS NULL AND EXISTS (SELECT 1 FROM order_items i WHERE i.order_id = o.id A` | offen |
| `app.py` | 4393 | `bestellungen_automatisch_erledigen` | `order_items` | `SELECT 1 FROM order_items i WHERE i.order_id = o.id AND i.deleted_at IS NULL) AND NOT EXISTS (SELECT 1 FROM order_items ` | offen |
| `app.py` | 4394 | `bestellungen_automatisch_erledigen` | `order_items` | `SELECT 1 FROM order_items i WHERE i.order_id = o.id AND i.deleted_at IS NULL AND i.completed_at IS NULL)` | offen |
| `app.py` | 9816 | `bh_einkauf_pruefen` | `order_items` | `SELECT DISTINCT source FROM order_items WHERE deleted_at IS NULL AND source != ''")] con.close() passend = [q for q in q` | offen |
| `app.py` | 9827 | `bh_einkauf_pruefen` | `orders` | `SELECT id, location, created_at FROM orders").fetchall() con.close() orders = [o for o in alle if von <= parse_order_cre` | offen |

## AP07 – 19 Abfragen

| Datei | Zeile | Funktion | Tabelle | Abfrage | Stand |
|---|---:|---|---|---|---|
| `kundenbestellungen.py` | 217 | `aufnehmen` | `kb_geloescht` | `SELECT geloescht_am FROM kb_geloescht WHERE quelle=? AND fremd_id=?", (quelle, fremd_id) ).fetchone() con.close() if weg` | offen |
| `kundenbestellungen.py` | 246 | `aufnehmen` | `kb_bestellungen` | `SELECT id FROM kb_bestellungen WHERE quelle=? AND fremd_id=?", (quelle, fremd_id) ).fetchone() if vorhanden: bestell_id ` | offen |
| `kundenbestellungen.py` | 320 | `liste` | `kb_bestellungen` | `SELECT * FROM kb_bestellungen{wo} ORDER BY eingegangen_am DESC, id DESC LIMIT ?", argumente + [grenze], ).fetchall() erg` | offen |
| `kundenbestellungen.py` | 328 | `liste` | `kb_posten` | `SELECT * FROM kb_posten WHERE bestellung_id=? ORDER BY id", (eintrag["id"],) ).fetchall() ] con.close() return ergebnis` | offen |
| `kundenbestellungen.py` | 337 | `details` | `kb_bestellungen` | `SELECT * FROM kb_bestellungen WHERE id=?", (bestell_id,)).fetchone() if not zeile: con.close() return None eintrag = dic` | offen |
| `kundenbestellungen.py` | 345 | `details` | `kb_posten` | `SELECT * FROM kb_posten WHERE bestellung_id=? ORDER BY id", (bestell_id,) ).fetchall() ] eintrag["dokumente"] = [ dict(d` | offen |
| `kundenbestellungen.py` | 351 | `details` | `kb_dokumente` | `SELECT * FROM kb_dokumente WHERE bestellung_id=? ORDER BY id", (bestell_id,) ).fetchall() ] con.close() return eintrag d` | offen |
| `kundenbestellungen.py` | 382 | `loeschen` | `kb_bestellungen` | `SELECT quelle, fremd_id, bestellnummer, kunde_name FROM kb_bestellungen WHERE id=?", (bestell_id,), ).fetchone() if not ` | offen |
| `kundenbestellungen.py` | 445 | `kalender` | `kb_bestellungen` | `SELECT id, bestellnummer, kunde_name, abholdatum, abholzeit, status, summe, quelle FROM kb_bestellungen WHERE abholdatum` | offen |
| `kundenbestellungen.py` | 466 | `ohne_termin` | `kb_bestellungen` | `SELECT id, bestellnummer, kunde_name, status, summe, eingegangen_am FROM kb_bestellungen WHERE (abholdatum IS NULL OR ab` | offen |
| `kundenbestellungen.py` | 483 | `kennzahlen` | `kb_bestellungen` | `SELECT COUNT(*) FROM kb_bestellungen WHERE status='offen'"), "heute": eins( "SELECT COUNT(*) FROM kb_bestellungen WHERE ` | offen |
| `kundenbestellungen.py` | 485 | `kennzahlen` | `kb_bestellungen` | `SELECT COUNT(*) FROM kb_bestellungen WHERE abholdatum=? AND status='offen'", (heute.isoformat(),), ), "morgen": eins(` | offen |
| `kundenbestellungen.py` | 489 | `kennzahlen` | `kb_bestellungen` | `SELECT COUNT(*) FROM kb_bestellungen WHERE abholdatum=? AND status='offen'", ((heute + timedelta(days=1)).isoformat(),),` | offen |
| `kundenbestellungen.py` | 493 | `kennzahlen` | `kb_bestellungen` | `SELECT COUNT(*) FROM kb_bestellungen WHERE abholdatum >= ? AND abholdatum <= ? AND status='offen'", (heute.isoformat(), ` | offen |
| `kundenbestellungen.py` | 496 | `kennzahlen` | `kb_bestellungen` | `SELECT SUM(summe) FROM kb_bestellungen WHERE status='offen'"), "ueberfaellig": eins( "SELECT COUNT(*) FROM kb_bestellung` | offen |
| `kundenbestellungen.py` | 498 | `kennzahlen` | `kb_bestellungen` | `SELECT COUNT(*) FROM kb_bestellungen WHERE abholdatum != '' AND abholdatum < ? AND status='offen'", (heute.isoformat(),)` | offen |
| `kundenbestellungen.py` | 502 | `kennzahlen` | `kb_bestellungen` | `SELECT COUNT(*) FROM kb_bestellungen WHERE (abholdatum IS NULL OR abholdatum='') AND status='offen'" ), } werte["quellen` | offen |
| `kundenbestellungen.py` | 508 | `kennzahlen` | `kb_bestellungen` | `SELECT quelle, COUNT(*) FROM kb_bestellungen WHERE status='offen' GROUP BY quelle" ).fetchall() } con.close() return wer` | offen |
| `kundenbestellungen.py` | 520 | `naechste_abholungen` | `kb_bestellungen` | `SELECT id, bestellnummer, kunde_name, abholdatum, abholzeit, summe, quelle FROM kb_bestellungen WHERE status='offen' AND` | offen |

## AP09 – 10 Abfragen

| Datei | Zeile | Funktion | Tabelle | Abfrage | Stand |
|---|---:|---|---|---|---|
| `app.py` | 3820 | `rezept_laden` | `rezepte` | `SELECT * FROM rezepte WHERE id=?", (rezept_id,)).fetchone() if not rezept: con.close() return None, [] zutaten = con.exe` | offen |
| `app.py` | 3825 | `rezept_laden` | `rezept_zutaten` | `SELECT z.*, p.name AS produkt_name, p.package_size, p.source, p.einkaufspreis, p.inhalt_menge, p.inhalt_einheit FROM rez` | offen |
| `app.py` | 3922 | `alle_rezepte_rechnen` | `rezepte` | `SELECT * FROM rezepte" + wo + " ORDER BY name COLLATE NOCASE").fetchall() con.close() standard = kalk_standardfaktor() e` | offen |
| `app.py` | 4607 | `inventur_holen` | `inventuren` | `SELECT * FROM inventuren WHERE id=?", (inventur_id,)).fetchone() con.close() return zeile def inventur_standort_ids(inve` | offen |
| `app.py` | 4619 | `inventur_offen_fuer` | `inventuren` | `SELECT * FROM inventuren WHERE status='offen' ORDER BY stichtag DESC, id DESC").fetchall() con.close() for z in zeilen: ` | offen |
| `app.py` | 4637 | `inventur_posten` | `inventuren` | `SELECT status FROM inventuren WHERE id=?", (inventur_id,)).fetchone() offen = not (status and status["status"] == "abges` | offen |
| `app.py` | 4661 | `inventur_menge_speichern` | `inventur_posten` | `SELECT id FROM inventur_posten WHERE inventur_id=? AND location_id=? AND product_id=?", (inventur_id, location_id, produ` | offen |
| `app.py` | 4684 | `inventur_zusammenfassung` | `inventur_meldungen` | `SELECT * FROM inventur_meldungen WHERE inventur_id=?", (inventur["id"],)).fetchall()} con.close() alle_posten = inventur` | offen |
| `app.py` | 5543 | `show_location_cockpit` | `inventur_meldungen` | `SELECT von, zeit FROM inventur_meldungen WHERE inventur_id=? AND location_id=?", (laufende_inventur["id"], buyer_key)).f` | offen |
| `app.py` | 11949 | `show_admin_inventur` | `inventuren` | `SELECT * FROM inventuren ORDER BY stichtag DESC, id DESC").fetchall() con.close() locations = get_locations() karten = [` | offen |

## AP10 – 122 Abfragen

| Datei | Zeile | Funktion | Tabelle | Abfrage | Stand |
|---|---:|---|---|---|---|
| `app.py` | 3517 | `bh_erinnerung_text` | `belege` | `SELECT COUNT(*) FROM belege WHERE substr(datum,1,7)=? AND status='neu'", (monat,)).fetchone()[0] z["unsicher"] = con.exe` | offen |
| `app.py` | 3518 | `bh_erinnerung_text` | `belege` | `SELECT COUNT(*) FROM belege WHERE status='unsicher'").fetchone()[0] z["portal"] = con.execute("SELECT COUNT(*) FROM bele` | offen |
| `app.py` | 3519 | `bh_erinnerung_text` | `belege` | `SELECT COUNT(*) FROM belege WHERE substr(datum,1,7)=? AND status='portal'", (monat,)).fetchone()[0] con.close() name = f` | offen |
| `app.py` | 3548 | `bh_monatserinnerung` | `monate` | `SELECT 1 FROM monate WHERE monat=? AND abgeschlossen_am IS NOT NULL AND abgeschlossen_am != ''", (vormonat,)).fetchone()` | offen |
| `app.py` | 3549 | `bh_monatserinnerung` | `belege` | `SELECT 1 FROM belege WHERE substr(datum,1,7)=? UNION SELECT 1 FROM buchungen WHERE substr(datum,1,7)=? LIMIT 1", (vormon` | offen |
| `app.py` | 3549 | `bh_monatserinnerung` | `buchungen` | `SELECT 1 FROM buchungen WHERE substr(datum,1,7)=? LIMIT 1", (vormonat, vormonat)).fetchone() if schon or abgeschlossen o` | offen |
| `app.py` | 9345 | `show_bh_beleg` | `belege` | `SELECT * FROM belege WHERE id=?", (bid,)).fetchone() if bid.isdigit() else None if not b: con.close() return self.send` | offen |
| `app.py` | 9349 | `show_bh_beleg` | `zuordnung` | `SELECT bu.* FROM zuordnung z JOIN buchungen bu ON bu.id=z.buchung_id WHERE z.beleg_id=?", (b["id"],)).fetchall() con.clo` | offen |
| `app.py` | 9414 | `show_bh_datei` | `belege` | `SELECT * FROM belege WHERE id=?", (bid,)).fetchone() if bid.isdigit() else None con.close() if not b: return self.send_e` | offen |
| `app.py` | 9459 | `handle_bh_beleg_upload` | `belege` | `SELECT * FROM belege WHERE id=?", (int(ersetzt),)).fetchone() if alt and alt["status"] == "portal": bh.beleg_aendern(int` | offen |
| `app.py` | 9498 | `handle_bh_beleg_speichern` | `belege` | `SELECT status FROM belege WHERE id=?", (int(bid),)).fetchone() con.close() bh.beleg_aendern(int(bid), felder) ganz = boo` | offen |
| `app.py` | 9548 | `show_bh_buchung` | `buchungen` | `SELECT * FROM buchungen WHERE id=?", (bid,)).fetchone() if bid.isdigit() else None if not bu: con.close() return self.` | offen |
| `app.py` | 9552 | `show_bh_buchung` | `zuordnung` | `SELECT b.* FROM zuordnung z JOIN belege b ON b.id=z.beleg_id WHERE z.buchung_id=?", (bu["id"],)).fetchall() kand = bh.ka` | offen |
| `app.py` | 9555 | `show_bh_buchung` | `konten` | `SELECT name FROM konten WHERE id=?", (bu["konto_id"],)).fetchone() con.close() monat = (bu["datum"] or "")[:7] zugeordne` | offen |
| `app.py` | 9664 | `handle_bh_konto_upload` | `buchungen` | `SELECT MAX(datum) FROM buchungen WHERE import_id=(SELECT MAX(id) FROM importe)").fetchone()[0] z.close() monat = (letzte` | offen |
| `app.py` | 9664 | `handle_bh_konto_upload` | `importe` | `SELECT MAX(id) FROM importe)").fetchone()[0] z.close() monat = (letzter or "")[:7] or bh.jetzt().strftime("%Y-%m") self.` | offen |
| `app.py` | 9741 | `bh_adresse_raten` | `belege` | `SELECT lieferant, mail_von FROM belege WHERE mail_von != '' ORDER BY id DESC").fetchall(): if woerter & bh._woerter(b["l` | offen |
| `app.py` | 9746 | `bh_adresse_raten` | `lieferanten` | `SELECT * FROM lieferanten WHERE muster LIKE '%@%'").fetchall(): if woerter & bh._woerter(r["name"]): return r["mus` | offen |
| `app.py` | 9770 | `bh_anfordern_html` | `anforderungen` | `SELECT * FROM anforderungen WHERE buchung_id=? ORDER BY id DESC", (bu["id"],)).fetchall() con.close() an = self.bh_adres` | offen |
| `app.py` | 9934 | `show_bh_einkauf` | `belege` | `SELECT * FROM belege WHERE art='ER' AND status NOT IN ('ignoriert','doppelt','portal') AND datum >= ? ORDER BY datum DES` | offen |
| `app.py` | 10787 | `bh_summen` | `buchungen` | `SELECT COALESCE(SUM(CASE WHEN betrag<0 THEN -betrag END),0) aus, COALESCE(SUM(CASE WHEN betrag>0 THEN betrag END),0) ein` | offen |
| `app.py` | 10802 | `bh_pruefpunkte` | `buchungen` | `SELECT * FROM buchungen WHERE substr(datum,1,7)=? AND status='offen' ORDER BY ABS(betrag) DESC", (monat,)).fetchall() vo` | offen |
| `app.py` | 10803 | `bh_pruefpunkte` | `buchungen` | `SELECT COUNT(*) FROM buchungen WHERE substr(datum,1,7)=? AND status='vorschlag'", (monat,)).fetchone()[0] unsicher = con` | offen |
| `app.py` | 10804 | `bh_pruefpunkte` | `belege` | `SELECT * FROM belege WHERE status='unsicher' ORDER BY id DESC").fetchall() portal = con.execute("SELECT COUNT(*) FROM be` | offen |
| `app.py` | 10805 | `bh_pruefpunkte` | `belege` | `SELECT COUNT(*) FROM belege WHERE status='portal'").fetchone()[0] neu = con.execute("SELECT COUNT(*) FROM belege WHERE s` | offen |
| `app.py` | 10806 | `bh_pruefpunkte` | `belege` | `SELECT COUNT(*) FROM belege WHERE status='neu' AND sicher=0 AND substr(datum,1,7)=?", (monat,)).fetchone()[0] konten = c` | offen |
| `app.py` | 10807 | `bh_pruefpunkte` | `konten` | `SELECT k.name, MAX(b.datum) bis FROM konten k LEFT JOIN buchungen b ON b.konto_id=k.id GROUP BY k.id").fetchall() # Ausg` | offen |
| `app.py` | 10813 | `bh_pruefpunkte` | `buchungen` | `SELECT gegenpartei, substr(datum,1,7) m, -SUM(betrag) s FROM buchungen WHERE betrag<0 AND substr(datum,1,7) IN (?,?,?,?)` | offen |
| `app.py` | 10815 | `bh_pruefpunkte` | `buchungen` | `SELECT DISTINCT gegenpartei FROM buchungen WHERE substr(datum,1,7) < ?", (monat,))} hat_vormonate = con.execute("SELECT ` | offen |
| `app.py` | 10816 | `bh_pruefpunkte` | `buchungen` | `SELECT 1 FROM buchungen WHERE substr(datum,1,7) < ? LIMIT 1", (monat,)).fetchone() neue = con.execute("SELECT gegenparte` | offen |
| `app.py` | 10817 | `bh_pruefpunkte` | `buchungen` | `SELECT gegenpartei, MIN(datum) d, SUM(betrag) s FROM buchungen WHERE substr(datum,1,7)=? AND betrag<0 GROUP BY gegenpart` | offen |
| `app.py` | 10863 | `show_bh_uebersicht` | `quellen` | `SELECT * FROM quellen ORDER BY name").fetchall() letzter = bh.einstellung(con, "letzter_lauf") adresse = bh.einstellung(` | offen |
| `app.py` | 10866 | `show_bh_uebersicht` | `monate` | `SELECT * FROM monate WHERE monat=?", (monat,)).fetchone() belege_monat = con.execute("SELECT COUNT(*) FROM belege WHERE ` | offen |
| `app.py` | 10867 | `show_bh_uebersicht` | `belege` | `SELECT COUNT(*) FROM belege WHERE substr(datum,1,7)=? AND status NOT IN ('ignoriert','doppelt','unsicher')", (monat,)).f` | offen |
| `app.py` | 10868 | `show_bh_uebersicht` | `belege` | `SELECT * FROM belege WHERE status NOT IN ('ignoriert','doppelt') ORDER BY id DESC LIMIT 6").fetchall() auto = con.execut` | offen |
| `app.py` | 10869 | `show_bh_uebersicht` | `zuordnung` | `SELECT COUNT(DISTINCT z.buchung_id) FROM zuordnung z JOIN buchungen b ON b.id=z.buchung_id WHERE substr(b.datum,1,7)=? A` | offen |
| `app.py` | 10970 | `show_bh_bank` | `konten` | `SELECT k.*, MAX(b.datum) bis FROM konten k LEFT JOIN buchungen b ON b.konto_id=k.id GROUP BY k.id ORDER BY k.name").fetc` | offen |
| `app.py` | 10972 | `show_bh_bank` | `buchungen` | `SELECT * FROM buchungen WHERE substr(datum,1,7)=? ORDER BY datum DESC, id DESC", (monat,)).fetchall() zuord = {} for r i` | offen |
| `app.py` | 10974 | `show_bh_bank` | `zuordnung` | `SELECT z.buchung_id, b.id, b.lieferant, b.rechnungsnr, b.art, b.bar, b.dauer FROM zuordnung z JOIN belege b ON b.id=z.be` | offen |
| `app.py` | 10976 | `show_bh_bank` | `belege` | `SELECT * FROM belege WHERE id IN (SELECT vorschlag_id FROM buchungen WHERE vorschlag_id IS NOT NULL)")} con.close() if s` | offen |
| `app.py` | 10976 | `show_bh_bank` | `buchungen` | `SELECT vorschlag_id FROM buchungen WHERE vorschlag_id IS NOT NULL)")} con.close() if suche: buchungen = suche_filter(buc` | offen |
| `app.py` | 11063 | `show_bh_belege` | `zuordnung` | `SELECT beleg_id FROM zuordnung")} unsicher = con.execute("SELECT * FROM belege WHERE status='unsicher' ORDER BY id DESC"` | offen |
| `app.py` | 11064 | `show_bh_belege` | `belege` | `SELECT * FROM belege WHERE status='unsicher' ORDER BY id DESC").fetchall() portal = con.execute("SELECT * FROM belege WH` | offen |
| `app.py` | 11065 | `show_bh_belege` | `belege` | `SELECT * FROM belege WHERE status='portal' ORDER BY id DESC").fetchall() im_monat = con.execute("SELECT * FROM belege WH` | offen |
| `app.py` | 11066 | `show_bh_belege` | `belege` | `SELECT * FROM belege WHERE substr(COALESCE(NULLIF(datum,''), erstellt),1,7)=? AND status NOT IN ('unsicher','portal') OR` | offen |
| `app.py` | 11067 | `show_bh_belege` | `belege` | `SELECT * FROM belege WHERE status IN ('ignoriert','doppelt') ORDER BY id DESC LIMIT 300").fetchall() zuletzt = con.execu` | offen |
| `app.py` | 11068 | `show_bh_belege` | `belege` | `SELECT * FROM belege WHERE status NOT IN ('ignoriert','doppelt') ORDER BY id DESC LIMIT 40").fetchall() uebersprungen = ` | offen |
| `app.py` | 11069 | `show_bh_belege` | `uebersprungen` | `SELECT * FROM uebersprungen WHERE uebernommen=0 ORDER BY id DESC LIMIT 200").fetchall() if filt == "ignoriert" else [] #` | offen |
| `app.py` | 11212 | `bh_lieferanten_daten` | `belege` | `SELECT * FROM belege WHERE art IN ('ER','GS') AND status NOT IN ('ignoriert','doppelt','unsicher','portal') AND substr(d` | offen |
| `app.py` | 11213 | `bh_lieferanten_daten` | `buchungen` | `SELECT * FROM buchungen WHERE status='offen' AND betrag<0 AND substr(datum,1,4)=?", (jahr,)).fetchall() belegt = {r["bel` | offen |
| `app.py` | 11214 | `bh_lieferanten_daten` | `zuordnung` | `SELECT beleg_id FROM zuordnung")} gelernt = {r["absender"]: r["urteil"] for r in con.execute("SELECT * FROM gelernt WHER` | offen |
| `app.py` | 11215 | `bh_lieferanten_daten` | `gelernt` | `SELECT * FROM gelernt WHERE titel='*'")} con.close() liste = {} for b in belege: key = bh.schluessel_text(b["liefe` | offen |
| `app.py` | 11339 | `show_bh_export` | `monate` | `SELECT * FROM monate WHERE monat=?", (monat,)).fetchone() abschluesse = {r["monat"]: r for r in con.execute("SELECT * FR` | offen |
| `app.py` | 11340 | `show_bh_export` | `monate` | `SELECT * FROM monate")} unsicher = con.execute("SELECT COUNT(*) FROM belege WHERE status='unsicher'").fetchone()[0] er =` | offen |
| `app.py` | 11341 | `show_bh_export` | `belege` | `SELECT COUNT(*) FROM belege WHERE status='unsicher'").fetchone()[0] er = con.execute("SELECT COUNT(*) FROM belege WHERE ` | offen |
| `app.py` | 11342 | `show_bh_export` | `belege` | `SELECT COUNT(*) FROM belege WHERE art IN ('ER','GS') AND status NOT IN ('ignoriert','doppelt','portal','unsicher') AND s` | offen |
| `app.py` | 11343 | `show_bh_export` | `belege` | `SELECT COUNT(*) FROM belege WHERE art='AR' AND status NOT IN ('ignoriert','doppelt','portal','unsicher') AND substr(datu` | offen |
| `app.py` | 11344 | `show_bh_export` | `konten` | `SELECT k.name, MAX(b.datum) bis FROM konten k LEFT JOIN buchungen b ON b.konto_id=k.id GROUP BY k.id").fetchall() nachtr` | offen |
| `app.py` | 11345 | `show_bh_export` | `belege` | `SELECT COUNT(*) FROM belege b JOIN monate m ON m.monat=substr(b.datum,1,7) WHERE b.erstellt > m.abgeschlossen_am AND b.s` | offen |
| `app.py` | 11401 | `show_bh_einstellungen` | `quellen` | `SELECT * FROM quellen ORDER BY name").fetchall() namen = bh.einstellung(con, "eigene_namen") domains = bh.einstellung(co` | offen |
| `app.py` | 11406 | `show_bh_einstellungen` | `gelernt` | `SELECT * FROM gelernt ORDER BY erstellt DESC").fetchall() regeln = con.execute("SELECT * FROM regeln ORDER BY name").fet` | offen |
| `app.py` | 11407 | `show_bh_einstellungen` | `regeln` | `SELECT * FROM regeln ORDER BY name").fetchall() importe = con.execute("SELECT i.*, k.name konto FROM importe i LEFT JOIN` | offen |
| `app.py` | 11408 | `show_bh_einstellungen` | `importe` | `SELECT i.*, k.name konto FROM importe i LEFT JOIN konten k ON k.id=i.konto_id ORDER BY i.id DESC LIMIT 5").fetchall() co` | offen |
| `app.py` | 11521 | `handle_bh_sammel` | `buchungen` | `SELECT * FROM buchungen WHERE id IN ({','.join('?' for _ in ids)}) AND status != 'zugeordnet'", ids).fetchall() vorhande` | offen |
| `app.py` | 11522 | `handle_bh_sammel` | `regeln` | `SELECT muster FROM regeln")} con.close() if aktion == "offen": con = bh.db() regel_ids = {r["regel_id"] for r` | offen |
| `app.py` | 11527 | `handle_bh_sammel` | `regeln` | `SELECT muster FROM regeln WHERE id IN ({','.join('?' for _ in regel_ids)})", list(regel_ids))] if regel_ids else [] con.` | offen |
| `app.py` | 11593 | `show_bh_uebersprungen_datei` | `uebersprungen` | `SELECT * FROM uebersprungen WHERE id=?", (eid,)).fetchone() if eid.isdigit() else None con.close() pfad = bh.uebersprung` | offen |
| `app.py` | 11651 | `show_bh_protokoll` | `quellen` | `SELECT id, name FROM quellen ORDER BY name").fetchall() if not qid.isdigit() and quellen: qid = str(quellen[0]["id"]) qu` | offen |
| `app.py` | 11655 | `show_bh_protokoll` | `abhol_protokoll` | `SELECT * FROM abhol_protokoll WHERE quelle_id=? ORDER BY id DESC LIMIT 1500", (int(qid) if qid.isdigit() else -1,)).fetc` | offen |
| `buchhaltung.py` | 581 | `lieferant_aus_absender` | `lieferanten` | `SELECT name FROM lieferanten WHERE muster=?", (muster,)).fetchone() if row: return row["name"] if name: name =` | offen |
| `buchhaltung.py` | 602 | `beleg_anlegen` | `belege` | `SELECT id FROM belege WHERE sha256=?", (sha,)).fetchone() if alt: return alt["id"], False, "schon vorhanden" endung = os` | offen |
| `buchhaltung.py` | 691 | `beleg_anlegen` | `belege` | `SELECT * FROM belege WHERE id=?", (beleg_id,)).fetchone() if b["rechnungsnr"] and b["betrag"] is not None: zwilling = co` | offen |
| `buchhaltung.py` | 694 | `beleg_anlegen` | `belege` | `SELECT id FROM belege WHERE id != ? AND rechnungsnr = ? AND betrag = ? AND status NOT IN ('doppelt', 'ignoriert', 'unsic` | offen |
| `buchhaltung.py` | 708 | `portal_hinweis_anlegen` | `belege` | `SELECT id FROM belege WHERE sha256=?", (schluessel,)).fetchone(): return False jetzt_t = jetzt_text() con.execute(` | offen |
| `buchhaltung.py` | 723 | `beleg_aendern` | `belege` | `SELECT * FROM belege WHERE id=?", (beleg_id,)).fetchone() if not alt: con.close() return False aenderungen = {k: v for k` | offen |
| `buchhaltung.py` | 820 | `quelle_testen` | `quellen` | `SELECT * FROM quellen WHERE id=?", (quelle_id,)).fetchone() con.close() if not quelle: return False, "Quelle nicht gefun` | offen |
| `buchhaltung.py` | 926 | `merken` | `belege` | `SELECT status FROM belege WHERE id=?", (beleg_id,)).fetchone() if st and st["status"] == "unsicher": bericht.append(("un` | offen |
| `buchhaltung.py` | 1090 | `portal_abholen` | `quellen` | `SELECT * FROM quellen WHERE id=?", (quelle_id,)).fetchone() if not quelle or not quelle["aktiv"]: con.close() return 0, ` | offen |
| `buchhaltung.py` | 1113 | `portal_abholen` | `quellen_gesehen` | `SELECT 1 FROM quellen_gesehen WHERE quelle_id=? AND ordner=? AND uidvalidity=? AND uid=?", schluessel).fetchone(): conti` | offen |
| `buchhaltung.py` | 1187 | `quelle_abholen` | `quellen` | `SELECT * FROM quellen WHERE id=?", (quelle_id,)).fetchone() if quelle and quelle["art"] in PORTALE: con.close() return p` | offen |
| `buchhaltung.py` | 1195 | `quelle_abholen` | `uebersprungen` | `SELECT COUNT(*) FROM uebersprungen").fetchone()[0] v = None try: v = imap_verbinden(quelle) start = quelle["start_datum"` | offen |
| `buchhaltung.py` | 1220 | `quelle_abholen` | `quellen_gesehen` | `SELECT 1 FROM quellen_gesehen WHERE quelle_id=? AND ordner=? AND uidvalidity=? AND uid=?", schluessel).fetchone(): conti` | offen |
| `buchhaltung.py` | 1284 | `quelle_abholen` | `quellen_versuche` | `SELECT versuche FROM quellen_versuche WHERE quelle_id=? AND ordner=? AND uidvalidity=? AND uid=?", schluessel).fetchone(` | offen |
| `buchhaltung.py` | 1297 | `quelle_abholen` | `uebersprungen` | `SELECT COUNT(*) FROM uebersprungen").fetchone()[0] - vorher_uebersprungen meldung = f"{zahlen['gelesen']} Mails gelesen ` | offen |
| `buchhaltung.py` | 1329 | `_protokoll_eintrag` | `abhol_protokoll` | `DELETE FROM abhol_protokoll WHERE id <= (SELECT MAX(id) - 5000 FROM abhol_protokoll)") def quelle_neu_durchsuchen(quelle` | offen |
| `buchhaltung.py` | 1346 | `uebersprungen_merken` | `uebersprungen` | `SELECT 1 FROM uebersprungen WHERE sha256=?", (sha,)).fetchone(): return ordner = os.path.join(BASIS, "uebersprungen") os` | offen |
| `buchhaltung.py` | 1357 | `uebersprungen_merken` | `uebersprungen` | `SELECT id, datei FROM uebersprungen WHERE erstellt < ?", (grenze,)).fetchall(): try: os.remove(os.path.join(ordner, alt[` | offen |
| `buchhaltung.py` | 1374 | `uebersprungen_uebernehmen` | `uebersprungen` | `SELECT * FROM uebersprungen WHERE id=?", (eintrag_id,)).fetchone() con.close() if not e: return None, "Nicht gefunden." ` | offen |
| `buchhaltung.py` | 1417 | `lauf` | `quellen` | `SELECT id FROM quellen WHERE aktiv=1" + (" AND id=?" if auftrag else ""), ((auftrag,) if auftrag else ())).fetchall()] c` | offen |
| `buchhaltung.py` | 1501 | `konto_finden_oder_anlegen` | `konten` | `SELECT id FROM konten WHERE iban=?", (iban,)).fetchone() if row: return row["id"] if name: row = con.execute("SELECT i` | offen |
| `buchhaltung.py` | 1505 | `konto_finden_oder_anlegen` | `konten` | `SELECT id FROM konten WHERE name=?", (name,)).fetchone() if row: if iban: con.execute("UPDATE konten SET iban=? WH` | offen |
| `buchhaltung.py` | 1744 | `bekannte_zuordnungen` | `zuordnung` | `SELECT bu.gegenpartei, bu.iban_gegen, b.lieferant FROM zuordnung z JOIN buchungen bu ON bu.id=z.buchung_id JOIN belege b` | offen |
| `buchhaltung.py` | 1758 | `kandidaten` | `zuordnung` | `SELECT beleg_id FROM zuordnung")} bekannt = bekannte_zuordnungen(con) liste = [] zeilen = con.execute("SELECT * FROM bel` | offen |
| `buchhaltung.py` | 1761 | `kandidaten` | `belege` | `SELECT * FROM belege WHERE status NOT IN ('ignoriert', 'doppelt', 'portal', 'unsicher') AND dauer=0").fetchall() for b i` | offen |
| `buchhaltung.py` | 1782 | `regel_passt` | `regeln` | `SELECT * FROM regeln").fetchall(): muster = schluessel_text(r["muster"]) if muster and muster in text: return r["id"]` | offen |
| `buchhaltung.py` | 1792 | `abgleichen` | `zuordnung` | `SELECT beleg_id FROM zuordnung")} belege = con.execute("SELECT * FROM belege WHERE status NOT IN ('ignoriert', 'doppelt'` | offen |
| `buchhaltung.py` | 1793 | `abgleichen` | `belege` | `SELECT * FROM belege WHERE status NOT IN ('ignoriert', 'doppelt', 'portal', 'unsicher')").fetchall() dauer = [b for b in` | offen |
| `buchhaltung.py` | 1798 | `abgleichen` | `buchungen` | `SELECT * FROM buchungen WHERE status IN ('offen', 'vorschlag')").fetchall(): regel = regel_passt(con, buchung) if regel:` | offen |
| `buchhaltung.py` | 1836 | `zuordnen` | `buchungen` | `SELECT betrag FROM buchungen WHERE id=?", (buchung_id,)).fetchone() if bu: con.execute("UPDATE belege SET betrag=? WHERE` | offen |
| `buchhaltung.py` | 1854 | `zuordnung_loesen` | `zuordnung` | `SELECT COUNT(*) FROM zuordnung WHERE buchung_id=?", (buchung_id,)).fetchone()[0] if not rest: con.execute("UPDATE buchun` | offen |
| `buchhaltung.py` | 1890 | `monats_zahlen` | `buchungen` | `SELECT status, COUNT(*) n FROM buchungen WHERE substr(datum,1,7)=? GROUP BY status", (monat,)).fetchall() con.close() z ` | offen |
| `buchhaltung.py` | 1900 | `monate_mit_daten` | `buchungen` | `SELECT DISTINCT substr(datum,1,7) FROM buchungen WHERE datum != ''")} monate \|= {r[0] for r in con.execute("SELECT DISTI` | offen |
| `buchhaltung.py` | 1901 | `monate_mit_daten` | `belege` | `SELECT DISTINCT substr(datum,1,7) FROM belege WHERE datum != ''")} con.close() monate.add(jetzt().strftime("%Y-%m")) ret` | offen |
| `buchhaltung.py` | 1934 | `monatsexport` | `konten` | `SELECT * FROM konten")} buchungen = con.execute("SELECT * FROM buchungen WHERE substr(datum,1,7)=? ORDER BY datum, id", ` | offen |
| `buchhaltung.py` | 1935 | `monatsexport` | `buchungen` | `SELECT * FROM buchungen WHERE substr(datum,1,7)=? ORDER BY datum, id", (monat,)).fetchall() zuord = {} for r in con.exec` | offen |
| `buchhaltung.py` | 1937 | `monatsexport` | `zuordnung` | `SELECT z.buchung_id, b.* FROM zuordnung z JOIN belege b ON b.id=z.beleg_id"): zuord.setdefault(r["buchung_id"], []).appe` | offen |
| `buchhaltung.py` | 1939 | `monatsexport` | `belege` | `SELECT * FROM belege WHERE bar=1 AND substr(datum,1,7)=? AND status NOT IN ('ignoriert','doppelt','portal','unsicher')",` | offen |
| `buchhaltung.py` | 1940 | `monatsexport` | `monate` | `SELECT * FROM monate WHERE monat=?", (monat,)).fetchone() schon = set(json.loads(abschluss["belege"])) if abschluss and ` | offen |
| `buchhaltung.py` | 1942 | `monatsexport` | `zuordnung` | `SELECT beleg_id FROM zuordnung")} offene_rechnungen = con.execute( "SELECT * FROM belege WHERE substr(datum,1,7)=? AND b` | offen |
| `buchhaltung.py` | 1944 | `monatsexport` | `belege` | `SELECT * FROM belege WHERE substr(datum,1,7)=? AND bar=0 AND dauer=0 AND status NOT IN ('ignoriert','doppelt','portal','` | offen |
| `buchhaltung.py` | 1946 | `monatsexport` | `belege` | `SELECT * FROM belege WHERE status='portal'").fetchall() con.close() puffer = io.BytesIO() wurzel = f"Buchhaltung_{monat}` | offen |
| `buchhaltung.py` | 2138 | `positionen` | `positionen_gelesen` | `SELECT * FROM positionen_gelesen WHERE beleg_id=?", (beleg_id,)).fetchone() if gelesen: zeilen = [dict(r) for r in con.e` | offen |
| `buchhaltung.py` | 2140 | `positionen` | `positionen` | `SELECT * FROM positionen WHERE beleg_id=? ORDER BY nr", (beleg_id,))] return zeilen, gelesen["herkunft"] b = con.execute` | offen |
| `buchhaltung.py` | 2142 | `positionen` | `belege` | `SELECT * FROM belege WHERE id=?", (beleg_id,)).fetchone() if not b: return [], "" liste, herkunft = [], "" xml_pfa` | offen |
| `buchhaltung.py` | 2163 | `positionen` | `positionen` | `SELECT * FROM positionen WHERE beleg_id=? ORDER BY nr", (beleg_id,))], herkunft finally: con.close() def namens_aehnlich` | offen |
| `buchhaltung.py` | 2191 | `preisentwicklung` | `positionen` | `SELECT p.*, b.lieferant, b.datum, b.id AS bid FROM positionen p JOIN belege b ON b.id=p.beleg_id WHERE b.status NOT IN (` | offen |
| `buchhaltung.py` | 2258 | `gelerntes_urteil` | `gelernt` | `SELECT urteil FROM gelernt WHERE absender=? AND titel=?", (a, t)).fetchone() if r: return r["urteil"], ("immer von diese` | offen |
| `buchhaltung.py` | 2268 | `lernen` | `belege` | `SELECT * FROM belege WHERE id=?", (beleg_id,)).fetchone() if not b: return absender = parseaddr(b["mail_von"] or "")[1].` | offen |
| `buchhaltung.py` | 2372 | `belege_neu_pruefen` | `zuordnung` | `SELECT beleg_id FROM zuordnung")} quellen = {r["id"]: r for r in con.execute("SELECT id, alles_ist_beleg FROM quellen")}` | offen |
| `buchhaltung.py` | 2373 | `belege_neu_pruefen` | `quellen` | `SELECT id, alles_ist_beleg FROM quellen")} for b in con.execute("SELECT * FROM belege WHERE status IN ('neu', 'unsicher'` | offen |
| `buchhaltung.py` | 2374 | `belege_neu_pruefen` | `belege` | `SELECT * FROM belege WHERE status IN ('neu', 'unsicher')").fetchall(): if b["id"] in belegt or b["xml_datei"] or (b["dat` | offen |
| `buchhaltung.py` | 2460 | `vorschau` | `belege` | `SELECT * FROM belege WHERE id=?", (beleg_id,)).fetchone() con.close() if not b: return None pfad = beleg_pfad(b) if not ` | offen |

## AP11 – 5 Abfragen

| Datei | Zeile | Funktion | Tabelle | Abfrage | Stand |
|---|---:|---|---|---|---|
| `app.py` | 2402 | `get_time_entries` | `time_entries` | `SELECT * FROM time_entries WHERE work_date LIKE ?" params = [f"{month}%"] if employee: q += " AND employee_name LIKE ?" ` | offen |
| `app.py` | 2433 | `time_entry_by_id` | `time_entries` | `SELECT * FROM time_entries WHERE id=?", (entry_id,)).fetchone() con.close() return row def find_duplicate_time_entry(emp` | offen |
| `app.py` | 2444 | `find_duplicate_time_entry` | `time_entries` | `SELECT * FROM time_entries WHERE work_date=? AND employee_name = ? COLLATE NOCASE` | offen |
| `app.py` | 2570 | `latest_time_export_log` | `time_export_logs` | `SELECT * FROM time_export_logs ORDER BY id DESC LIMIT 1").fetchone() con.close() return row def auto_time_export_attempt` | offen |
| `app.py` | 2577 | `auto_time_export_attempted` | `time_export_logs` | `SELECT id FROM time_export_logs WHERE export_month=? AND auto=1 LIMIT 1", (month,)).fetchone() con.close() return bool(r` | offen |

## AP12 – 1 Abfragen

| Datei | Zeile | Funktion | Tabelle | Abfrage | Stand |
|---|---:|---|---|---|---|
| `app.py` | 2671 | `push_subscription_rows` | `push_subscriptions` | `SELECT * FROM push_subscriptions" if enabled_only: q += " WHERE enabled=1" rows = con.execute(q).fetchall() con.close() ` | offen |

---

*Erzeugt von `werkzeuge/mandanten_bericht.py`. Nicht von Hand ändern –
die Datei wird beim nächsten Lauf überschrieben.*
