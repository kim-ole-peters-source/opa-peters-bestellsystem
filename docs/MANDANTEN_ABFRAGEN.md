# Mandantenbezug der Abfragen – verbindliche Liste

**Stand:** 08.12.2026 19:37 · **Offene Abfragen:** 213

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
| AP03 | 8 | cockpit_item_states, cockpit_messages |
| AP04 | 33 | categories, products, produkt_haendler |
| AP05 | 15 | cart_drafts, order_items, orders, pdf_files |
| AP07 | 19 | kb_bestellungen, kb_dokumente, kb_geloescht, kb_posten |
| AP09 | 10 | inventur_meldungen, inventur_posten, inventuren, rezept_zutaten, rezepte |
| AP10 | 122 | abhol_protokoll, anforderungen, belege, buchungen, gelernt, importe, konten, lieferanten, monate, positionen, positionen_gelesen, quellen, quellen_gesehen, quellen_versuche, regeln, uebersprungen, zuordnung |
| AP11 | 5 | time_entries, time_export_logs |
| AP12 | 1 | push_subscriptions |

| **Summe** | **213** | |

## AP03 – 8 Abfragen

| Datei | Zeile | Funktion | Tabelle | Abfrage | Stand |
|---|---:|---|---|---|---|
| `app.py` | 2003 | `get_cockpit_states` | `cockpit_item_states` | `SELECT item_type, item_id, state FROM cockpit_item_states WHERE location_id=?", (location_id,), ).fetchall() con.close()` | offen |
| `app.py` | 2015 | `get_cockpit_state_details` | `cockpit_item_states` | `SELECT item_type, item_id, state, completed_by, updated_at FROM cockpit_item_states WHERE location_id=?", (location_id,)` | offen |
| `app.py` | 2106 | `count_unread_messages` | `cockpit_messages` | `SELECT COUNT(*) AS count FROM cockpit_messages WHERE sender_role='location' AND read_by_admin_at IS NULL").fetchone() el` | offen |
| `app.py` | 2109 | `count_unread_messages` | `cockpit_messages` | `SELECT COUNT(*) AS count FROM cockpit_messages WHERE location_id=? AND sender_role='admin' AND read_by_location_at IS NU` | offen |
| `app.py` | 2127 | `cockpit_message_threads` | `cockpit_messages` | `SELECT * FROM cockpit_messages WHERE location_id=? ORDER BY id DESC", (location_id,), ).fetchall() else: rows = con.ex` | offen |
| `app.py` | 2131 | `cockpit_message_threads` | `cockpit_messages` | `SELECT * FROM cockpit_messages ORDER BY id DESC").fetchall() con.close() threads = {} for row in rows: key = message_thr` | offen |
| `app.py` | 2172 | `get_cockpit_messages` | `cockpit_messages` | `SELECT * FROM cockpit_messages WHERE location_id=? AND recipient_name=? COLLATE NOCASE ORDER BY id", (location_id, recip` | offen |
| `app.py` | 8063 | `show_task_report` | `cockpit_item_states` | `SELECT location_id, item_id, completed_by, updated_at FROM cockpit_item_states WHERE item_type='task' AND state='done' A` | offen |

## AP04 – 33 Abfragen

| Datei | Zeile | Funktion | Tabelle | Abfrage | Stand |
|---|---:|---|---|---|---|
| `app.py` | 867 | `category_exists_in_products` | `products` | `SELECT category FROM products WHERE deleted_at IS NULL").fetchall() return any(product_has_category(row["category"], cat` | offen |
| `app.py` | 873 | `sync_category_metadata` | `categories` | `SELECT id, name, category_key, deleted_at FROM categories ORDER BY id").fetchall() seen_live = {} for row in rows: key =` | offen |
| `app.py` | 891 | `ensure_category_in_connection` | `categories` | `SELECT * FROM categories WHERE category_key=? ORDER BY deleted_at IS NULL DESC, id LIMIT 1", (key,)).fetchone() if row: ` | offen |
| `app.py` | 906 | `category_was_deleted` | `categories` | `SELECT deleted_at FROM categories WHERE category_key=? ORDER BY id LIMIT 1", (category_key(name),)).fetchone() return bo` | offen |
| `app.py` | 1096 | `init_db` | `products` | `SELECT DISTINCT category FROM products WHERE deleted_at IS NULL AND category IS NOT NULL AND TRIM(category) != ''").fetc` | offen |
| `app.py` | 1117 | `seed_demo_products` | `products` | `SELECT COUNT(*) FROM products WHERE deleted_at IS NULL").fetchone()[0] if count == 0: now = datetime.now().isoformat(tim` | offen |
| `app.py` | 1223 | `apply_category_visibility_for_location` | `products` | `SELECT id, category, visible_to FROM products WHERE deleted_at IS NULL").fetchall() for row in rows: visible = product_v` | offen |
| `app.py` | 1484 | `get_products` | `products` | `SELECT * FROM products" params = [] conditions = ["deleted_at IS NULL"] if active_only: conditions.append("active=1") if` | offen |
| `app.py` | 1519 | `get_source_names` | `products` | `SELECT DISTINCT source FROM products WHERE deleted_at IS NULL AND TRIM(source) != '' ORDER BY LOWER(source)" ).fetchall(` | offen |
| `app.py` | 1543 | `get_all_categories` | `categories` | `SELECT * FROM categories" conditions = [] if active_only: conditions.append("active=1") if not include_deleted: conditio` | offen |
| `app.py` | 1612 | `visible_category_names` | `products` | `SELECT category FROM products WHERE deleted_at IS NULL").fetchall() con.close() if not any(product_has_category(row["cat` | offen |
| `app.py` | 1645 | `get_product` | `products` | `SELECT * FROM products WHERE id=? AND deleted_at IS NULL", (product_id,)).fetchone() con.close() return row def get_cate` | offen |
| `app.py` | 3612 | `kalk_init` | `products` | `SELECT id, package_size FROM products WHERE inhalt_menge IS NULL").fetchall() for p in offen: menge, einheit = gebinde_a` | offen |
| `app.py` | 3812 | `preisliste_uebernehmen` | `products` | `SELECT id, name, artikelnummer, package_size, inhalt_menge, inhalt_einheit FROM products").fetchall() nach_nr, nach_name` | offen |
| `app.py` | 3893 | `hausnummer_erzeugen` | `products` | `SELECT 1 FROM products WHERE artikelnummer=?", (nummer,)).fetchone(): return nummer return HAUSNUMMER_PRAEFIX + uuid.uui` | offen |
| `app.py` | 3929 | `haendler_init` | `produkt_haendler` | `SELECT 1 FROM produkt_haendler WHERE product_id=?", (p["id"],)).fetchone() if not hat_zeile and (p["artikelnummer"] or p` | offen |
| `app.py` | 3946 | `haendler_zeilen` | `produkt_haendler` | `SELECT * FROM produkt_haendler WHERE product_id=? ORDER BY haendler COLLATE NOCASE", (product_id,) ).fetchall() con.clos` | offen |
| `app.py` | 3965 | `produkt_preis_neu_berechnen` | `produkt_haendler` | `SELECT * FROM produkt_haendler WHERE product_id=? AND einkaufspreis IS NOT NULL", (product_id,) ).fetchall() bester, bes` | offen |
| `app.py` | 3995 | `haendlerpreis_setzen` | `produkt_haendler` | `SELECT * FROM produkt_haendler WHERE haendler=? AND artikelnummer=?", (haendler, nummer)).fetchone() if not zeile:` | offen |
| `app.py` | 3998 | `haendlerpreis_setzen` | `produkt_haendler` | `SELECT * FROM produkt_haendler WHERE product_id=? AND haendler=?", (product_id, haendler)).fetchone() if zeile:` | offen |
| `app.py` | 4074 | `preisliste_pruefen` | `products` | `SELECT id, name, package_size, source, artikelnummer FROM products WHERE deleted_at IS NULL" ).fetchall() nach_haus = {p` | offen |
| `app.py` | 4082 | `preisliste_pruefen` | `produkt_haendler` | `SELECT artikelnummer, product_id FROM produkt_haendler WHERE haendler=?", (haendler,)) if z["artikelnummer"] } con.close` | offen |
| `app.py` | 4302 | `rename_category` | `products` | `SELECT id, category FROM products WHERE deleted_at IS NULL").fetchall(): categories = product_categories(row) if any(nor` | offen |
| `app.py` | 4313 | `rename_category` | `categories` | `SELECT id FROM categories WHERE name=? COLLATE NOCASE", (new_name,)).fetchone() old_row = con.execute("SELECT id FROM ca` | offen |
| `app.py` | 4314 | `rename_category` | `categories` | `SELECT id FROM categories WHERE name=? COLLATE NOCASE AND deleted_at IS NULL", (old_name,)).fetchone() if new_row and (n` | offen |
| `app.py` | 4517 | `inventur_menge_speichern` | `products` | `SELECT * FROM products WHERE id=?", (product_id,)).fetchone() if not produkt: con.close() return False alt = con.execute` | offen |
| `app.py` | 9815 | `show_kalk_rezept` | `products` | `SELECT id, name, package_size, einkaufspreis FROM products WHERE active=1 ORDER BY name COLLATE NOCASE" ).fetchall() con` | offen |
| `app.py` | 10243 | `handle_kalk_preise_speichern` | `products` | `SELECT einkaufspreis, inhalt_menge, inhalt_einheit, artikelnummer, preis_stand FROM products WHERE id=?", (pid,)).fetcho` | offen |
| `app.py` | 10254 | `handle_kalk_preise_speichern` | `products` | `SELECT source FROM products WHERE id=?", (pid,)).fetchone() haendlerpreis_setzen(con, pid, produkt["source"] if produkt ` | offen |
| `app.py` | 11855 | `handle_admin_inventur_status` | `products` | `UPDATE inventur_posten SET einkaufspreis=(SELECT einkaufspreis FROM products WHERE products.id=inventur_posten.product_i` | offen |
| `app.py` | 11857 | `handle_admin_inventur_status` | `products` | `SELECT einkaufspreis FROM products WHERE products.id=inventur_posten.product_id) IS NOT NULL", (int(iid),)) con.execute(` | offen |
| `app.py` | 12824 | `handle_delete_category` | `products` | `SELECT category FROM products WHERE deleted_at IS NULL").fetchall() product_count = sum(1 for row in product_rows if pro` | offen |
| `app.py` | 13175 | `handle_visibility` | `products` | `SELECT id, category, visible_to FROM products WHERE deleted_at IS NULL").fetchall() updated = 0 for row in rows: visible` | offen |

## AP05 – 15 Abfragen

| Datei | Zeile | Funktion | Tabelle | Abfrage | Stand |
|---|---:|---|---|---|---|
| `app.py` | 1798 | `get_orders` | `orders` | `SELECT * FROM orders").fetchall() con.close() rows = sorted(rows, key=order_created_sort_key, reverse=True) return rows ` | offen |
| `app.py` | 1840 | `get_open_order_product_quantities` | `order_items` | `SELECT oi.product_id, SUM(oi.quantity) AS total_quantity FROM order_items oi JOIN orders o ON o.id = oi.order_id WHERE o` | offen |
| `app.py` | 1911 | `get_order_items` | `order_items` | `SELECT * FROM order_items WHERE order_id=? AND deleted_at IS NULL ORDER BY category, product_name", (order_id,), ).fetch` | offen |
| `app.py` | 1957 | `get_cart_draft` | `cart_drafts` | `SELECT cart_json, updated_at FROM cart_drafts WHERE location_id=?", (location_id,)).fetchone() con.close() if not row: r` | offen |
| `app.py` | 2198 | `get_order_by_pdf_filename` | `orders` | `SELECT * FROM orders WHERE pdf_filename=?", (pdf_filename,)).fetchone() con.close() return row def store_pdf_file(filena` | offen |
| `app.py` | 2219 | `get_cached_pdf_file` | `pdf_files` | `SELECT pdf_data FROM pdf_files WHERE filename=?", (filename,)).fetchone() con.close() return bytes(row["pdf_data"]) if r` | offen |
| `app.py` | 2230 | `get_orders_by_ids` | `orders` | `SELECT * FROM orders WHERE id IN ({placeholders}) ORDER BY created_at, id", order_ids).fetchall() con.close() return row` | offen |
| `app.py` | 3401 | `bestellungen_vom_tag` | `orders` | `SELECT id, order_number, location, ordered_by, buyer_group, note, pdf_filename, order_image_filename, created_at FROM or` | offen |
| `app.py` | 3444 | `tageszusammenfassung_bauen` | `orders` | `SELECT pdf_data FROM orders WHERE id=?", (o["id"],)).fetchone() con.close() daten = r["pdf_data"] if r and r["pdf_data"]` | offen |
| `app.py` | 4211 | `bestell_positionen` | `order_items` | `SELECT * FROM order_items WHERE deleted_at IS NULL AND order_id IN ({placeholders})" if nur_offene: query += " AND compl` | offen |
| `app.py` | 4251 | `bestellungen_automatisch_erledigen` | `orders` | `SELECT o.id FROM orders o WHERE o.completed_at IS NULL AND EXISTS (SELECT 1 FROM order_items i WHERE i.order_id = o.id A` | offen |
| `app.py` | 4253 | `bestellungen_automatisch_erledigen` | `order_items` | `SELECT 1 FROM order_items i WHERE i.order_id = o.id AND i.deleted_at IS NULL) AND NOT EXISTS (SELECT 1 FROM order_items ` | offen |
| `app.py` | 4254 | `bestellungen_automatisch_erledigen` | `order_items` | `SELECT 1 FROM order_items i WHERE i.order_id = o.id AND i.deleted_at IS NULL AND i.completed_at IS NULL)` | offen |
| `app.py` | 9518 | `bh_einkauf_pruefen` | `order_items` | `SELECT DISTINCT source FROM order_items WHERE deleted_at IS NULL AND source != ''")] con.close() passend = [q for q in q` | offen |
| `app.py` | 9529 | `bh_einkauf_pruefen` | `orders` | `SELECT id, location, created_at FROM orders").fetchall() con.close() orders = [o for o in alle if von <= parse_order_cre` | offen |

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
| `app.py` | 3646 | `rezept_laden` | `rezepte` | `SELECT * FROM rezepte WHERE id=?", (rezept_id,)).fetchone() if not rezept: con.close() return None, [] zutaten = con.exe` | offen |
| `app.py` | 3651 | `rezept_laden` | `rezept_zutaten` | `SELECT z.*, p.name AS produkt_name, p.package_size, p.source, p.einkaufspreis, p.inhalt_menge, p.inhalt_einheit FROM rez` | offen |
| `app.py` | 3748 | `alle_rezepte_rechnen` | `rezepte` | `SELECT * FROM rezepte" + wo + " ORDER BY name COLLATE NOCASE").fetchall() con.close() standard = kalk_standardfaktor() e` | offen |
| `app.py` | 4467 | `inventur_holen` | `inventuren` | `SELECT * FROM inventuren WHERE id=?", (inventur_id,)).fetchone() con.close() return zeile def inventur_standort_ids(inve` | offen |
| `app.py` | 4479 | `inventur_offen_fuer` | `inventuren` | `SELECT * FROM inventuren WHERE status='offen' ORDER BY stichtag DESC, id DESC").fetchall() con.close() for z in zeilen: ` | offen |
| `app.py` | 4497 | `inventur_posten` | `inventuren` | `SELECT status FROM inventuren WHERE id=?", (inventur_id,)).fetchone() offen = not (status and status["status"] == "abges` | offen |
| `app.py` | 4521 | `inventur_menge_speichern` | `inventur_posten` | `SELECT id FROM inventur_posten WHERE inventur_id=? AND location_id=? AND product_id=?", (inventur_id, location_id, produ` | offen |
| `app.py` | 4544 | `inventur_zusammenfassung` | `inventur_meldungen` | `SELECT * FROM inventur_meldungen WHERE inventur_id=?", (inventur["id"],)).fetchall()} con.close() alle_posten = inventur` | offen |
| `app.py` | 5357 | `show_location_cockpit` | `inventur_meldungen` | `SELECT von, zeit FROM inventur_meldungen WHERE inventur_id=? AND location_id=?", (laufende_inventur["id"], buyer_key)).f` | offen |
| `app.py` | 11631 | `show_admin_inventur` | `inventuren` | `SELECT * FROM inventuren ORDER BY stichtag DESC, id DESC").fetchall() con.close() locations = get_locations() karten = [` | offen |

## AP10 – 122 Abfragen

| Datei | Zeile | Funktion | Tabelle | Abfrage | Stand |
|---|---:|---|---|---|---|
| `app.py` | 3330 | `bh_erinnerung_text` | `belege` | `SELECT COUNT(*) FROM belege WHERE substr(datum,1,7)=? AND status='neu'", (monat,)).fetchone()[0] z["unsicher"] = con.exe` | offen |
| `app.py` | 3331 | `bh_erinnerung_text` | `belege` | `SELECT COUNT(*) FROM belege WHERE status='unsicher'").fetchone()[0] z["portal"] = con.execute("SELECT COUNT(*) FROM bele` | offen |
| `app.py` | 3332 | `bh_erinnerung_text` | `belege` | `SELECT COUNT(*) FROM belege WHERE substr(datum,1,7)=? AND status='portal'", (monat,)).fetchone()[0] con.close() name = f` | offen |
| `app.py` | 3361 | `bh_monatserinnerung` | `monate` | `SELECT 1 FROM monate WHERE monat=? AND abgeschlossen_am IS NOT NULL AND abgeschlossen_am != ''", (vormonat,)).fetchone()` | offen |
| `app.py` | 3362 | `bh_monatserinnerung` | `belege` | `SELECT 1 FROM belege WHERE substr(datum,1,7)=? UNION SELECT 1 FROM buchungen WHERE substr(datum,1,7)=? LIMIT 1", (vormon` | offen |
| `app.py` | 3362 | `bh_monatserinnerung` | `buchungen` | `SELECT 1 FROM buchungen WHERE substr(datum,1,7)=? LIMIT 1", (vormonat, vormonat)).fetchone() if schon or abgeschlossen o` | offen |
| `app.py` | 9047 | `show_bh_beleg` | `belege` | `SELECT * FROM belege WHERE id=?", (bid,)).fetchone() if bid.isdigit() else None if not b: con.close() return self.send` | offen |
| `app.py` | 9051 | `show_bh_beleg` | `zuordnung` | `SELECT bu.* FROM zuordnung z JOIN buchungen bu ON bu.id=z.buchung_id WHERE z.beleg_id=?", (b["id"],)).fetchall() con.clo` | offen |
| `app.py` | 9116 | `show_bh_datei` | `belege` | `SELECT * FROM belege WHERE id=?", (bid,)).fetchone() if bid.isdigit() else None con.close() if not b: return self.send_e` | offen |
| `app.py` | 9161 | `handle_bh_beleg_upload` | `belege` | `SELECT * FROM belege WHERE id=?", (int(ersetzt),)).fetchone() if alt and alt["status"] == "portal": bh.beleg_aendern(int` | offen |
| `app.py` | 9200 | `handle_bh_beleg_speichern` | `belege` | `SELECT status FROM belege WHERE id=?", (int(bid),)).fetchone() con.close() bh.beleg_aendern(int(bid), felder) ganz = boo` | offen |
| `app.py` | 9250 | `show_bh_buchung` | `buchungen` | `SELECT * FROM buchungen WHERE id=?", (bid,)).fetchone() if bid.isdigit() else None if not bu: con.close() return self.` | offen |
| `app.py` | 9254 | `show_bh_buchung` | `zuordnung` | `SELECT b.* FROM zuordnung z JOIN belege b ON b.id=z.beleg_id WHERE z.buchung_id=?", (bu["id"],)).fetchall() kand = bh.ka` | offen |
| `app.py` | 9257 | `show_bh_buchung` | `konten` | `SELECT name FROM konten WHERE id=?", (bu["konto_id"],)).fetchone() con.close() monat = (bu["datum"] or "")[:7] zugeordne` | offen |
| `app.py` | 9366 | `handle_bh_konto_upload` | `buchungen` | `SELECT MAX(datum) FROM buchungen WHERE import_id=(SELECT MAX(id) FROM importe)").fetchone()[0] z.close() monat = (letzte` | offen |
| `app.py` | 9366 | `handle_bh_konto_upload` | `importe` | `SELECT MAX(id) FROM importe)").fetchone()[0] z.close() monat = (letzter or "")[:7] or bh.jetzt().strftime("%Y-%m") self.` | offen |
| `app.py` | 9443 | `bh_adresse_raten` | `belege` | `SELECT lieferant, mail_von FROM belege WHERE mail_von != '' ORDER BY id DESC").fetchall(): if woerter & bh._woerter(b["l` | offen |
| `app.py` | 9448 | `bh_adresse_raten` | `lieferanten` | `SELECT * FROM lieferanten WHERE muster LIKE '%@%'").fetchall(): if woerter & bh._woerter(r["name"]): return r["mus` | offen |
| `app.py` | 9472 | `bh_anfordern_html` | `anforderungen` | `SELECT * FROM anforderungen WHERE buchung_id=? ORDER BY id DESC", (bu["id"],)).fetchall() con.close() an = self.bh_adres` | offen |
| `app.py` | 9636 | `show_bh_einkauf` | `belege` | `SELECT * FROM belege WHERE art='ER' AND status NOT IN ('ignoriert','doppelt','portal') AND datum >= ? ORDER BY datum DES` | offen |
| `app.py` | 10469 | `bh_summen` | `buchungen` | `SELECT COALESCE(SUM(CASE WHEN betrag<0 THEN -betrag END),0) aus, COALESCE(SUM(CASE WHEN betrag>0 THEN betrag END),0) ein` | offen |
| `app.py` | 10484 | `bh_pruefpunkte` | `buchungen` | `SELECT * FROM buchungen WHERE substr(datum,1,7)=? AND status='offen' ORDER BY ABS(betrag) DESC", (monat,)).fetchall() vo` | offen |
| `app.py` | 10485 | `bh_pruefpunkte` | `buchungen` | `SELECT COUNT(*) FROM buchungen WHERE substr(datum,1,7)=? AND status='vorschlag'", (monat,)).fetchone()[0] unsicher = con` | offen |
| `app.py` | 10486 | `bh_pruefpunkte` | `belege` | `SELECT * FROM belege WHERE status='unsicher' ORDER BY id DESC").fetchall() portal = con.execute("SELECT COUNT(*) FROM be` | offen |
| `app.py` | 10487 | `bh_pruefpunkte` | `belege` | `SELECT COUNT(*) FROM belege WHERE status='portal'").fetchone()[0] neu = con.execute("SELECT COUNT(*) FROM belege WHERE s` | offen |
| `app.py` | 10488 | `bh_pruefpunkte` | `belege` | `SELECT COUNT(*) FROM belege WHERE status='neu' AND sicher=0 AND substr(datum,1,7)=?", (monat,)).fetchone()[0] konten = c` | offen |
| `app.py` | 10489 | `bh_pruefpunkte` | `konten` | `SELECT k.name, MAX(b.datum) bis FROM konten k LEFT JOIN buchungen b ON b.konto_id=k.id GROUP BY k.id").fetchall() # Ausg` | offen |
| `app.py` | 10495 | `bh_pruefpunkte` | `buchungen` | `SELECT gegenpartei, substr(datum,1,7) m, -SUM(betrag) s FROM buchungen WHERE betrag<0 AND substr(datum,1,7) IN (?,?,?,?)` | offen |
| `app.py` | 10497 | `bh_pruefpunkte` | `buchungen` | `SELECT DISTINCT gegenpartei FROM buchungen WHERE substr(datum,1,7) < ?", (monat,))} hat_vormonate = con.execute("SELECT ` | offen |
| `app.py` | 10498 | `bh_pruefpunkte` | `buchungen` | `SELECT 1 FROM buchungen WHERE substr(datum,1,7) < ? LIMIT 1", (monat,)).fetchone() neue = con.execute("SELECT gegenparte` | offen |
| `app.py` | 10499 | `bh_pruefpunkte` | `buchungen` | `SELECT gegenpartei, MIN(datum) d, SUM(betrag) s FROM buchungen WHERE substr(datum,1,7)=? AND betrag<0 GROUP BY gegenpart` | offen |
| `app.py` | 10545 | `show_bh_uebersicht` | `quellen` | `SELECT * FROM quellen ORDER BY name").fetchall() letzter = bh.einstellung(con, "letzter_lauf") adresse = bh.einstellung(` | offen |
| `app.py` | 10548 | `show_bh_uebersicht` | `monate` | `SELECT * FROM monate WHERE monat=?", (monat,)).fetchone() belege_monat = con.execute("SELECT COUNT(*) FROM belege WHERE ` | offen |
| `app.py` | 10549 | `show_bh_uebersicht` | `belege` | `SELECT COUNT(*) FROM belege WHERE substr(datum,1,7)=? AND status NOT IN ('ignoriert','doppelt','unsicher')", (monat,)).f` | offen |
| `app.py` | 10550 | `show_bh_uebersicht` | `belege` | `SELECT * FROM belege WHERE status NOT IN ('ignoriert','doppelt') ORDER BY id DESC LIMIT 6").fetchall() auto = con.execut` | offen |
| `app.py` | 10551 | `show_bh_uebersicht` | `zuordnung` | `SELECT COUNT(DISTINCT z.buchung_id) FROM zuordnung z JOIN buchungen b ON b.id=z.buchung_id WHERE substr(b.datum,1,7)=? A` | offen |
| `app.py` | 10652 | `show_bh_bank` | `konten` | `SELECT k.*, MAX(b.datum) bis FROM konten k LEFT JOIN buchungen b ON b.konto_id=k.id GROUP BY k.id ORDER BY k.name").fetc` | offen |
| `app.py` | 10654 | `show_bh_bank` | `buchungen` | `SELECT * FROM buchungen WHERE substr(datum,1,7)=? ORDER BY datum DESC, id DESC", (monat,)).fetchall() zuord = {} for r i` | offen |
| `app.py` | 10656 | `show_bh_bank` | `zuordnung` | `SELECT z.buchung_id, b.id, b.lieferant, b.rechnungsnr, b.art, b.bar, b.dauer FROM zuordnung z JOIN belege b ON b.id=z.be` | offen |
| `app.py` | 10658 | `show_bh_bank` | `belege` | `SELECT * FROM belege WHERE id IN (SELECT vorschlag_id FROM buchungen WHERE vorschlag_id IS NOT NULL)")} con.close() if s` | offen |
| `app.py` | 10658 | `show_bh_bank` | `buchungen` | `SELECT vorschlag_id FROM buchungen WHERE vorschlag_id IS NOT NULL)")} con.close() if suche: buchungen = suche_filter(buc` | offen |
| `app.py` | 10745 | `show_bh_belege` | `zuordnung` | `SELECT beleg_id FROM zuordnung")} unsicher = con.execute("SELECT * FROM belege WHERE status='unsicher' ORDER BY id DESC"` | offen |
| `app.py` | 10746 | `show_bh_belege` | `belege` | `SELECT * FROM belege WHERE status='unsicher' ORDER BY id DESC").fetchall() portal = con.execute("SELECT * FROM belege WH` | offen |
| `app.py` | 10747 | `show_bh_belege` | `belege` | `SELECT * FROM belege WHERE status='portal' ORDER BY id DESC").fetchall() im_monat = con.execute("SELECT * FROM belege WH` | offen |
| `app.py` | 10748 | `show_bh_belege` | `belege` | `SELECT * FROM belege WHERE substr(COALESCE(NULLIF(datum,''), erstellt),1,7)=? AND status NOT IN ('unsicher','portal') OR` | offen |
| `app.py` | 10749 | `show_bh_belege` | `belege` | `SELECT * FROM belege WHERE status IN ('ignoriert','doppelt') ORDER BY id DESC LIMIT 300").fetchall() zuletzt = con.execu` | offen |
| `app.py` | 10750 | `show_bh_belege` | `belege` | `SELECT * FROM belege WHERE status NOT IN ('ignoriert','doppelt') ORDER BY id DESC LIMIT 40").fetchall() uebersprungen = ` | offen |
| `app.py` | 10751 | `show_bh_belege` | `uebersprungen` | `SELECT * FROM uebersprungen WHERE uebernommen=0 ORDER BY id DESC LIMIT 200").fetchall() if filt == "ignoriert" else [] #` | offen |
| `app.py` | 10894 | `bh_lieferanten_daten` | `belege` | `SELECT * FROM belege WHERE art IN ('ER','GS') AND status NOT IN ('ignoriert','doppelt','unsicher','portal') AND substr(d` | offen |
| `app.py` | 10895 | `bh_lieferanten_daten` | `buchungen` | `SELECT * FROM buchungen WHERE status='offen' AND betrag<0 AND substr(datum,1,4)=?", (jahr,)).fetchall() belegt = {r["bel` | offen |
| `app.py` | 10896 | `bh_lieferanten_daten` | `zuordnung` | `SELECT beleg_id FROM zuordnung")} gelernt = {r["absender"]: r["urteil"] for r in con.execute("SELECT * FROM gelernt WHER` | offen |
| `app.py` | 10897 | `bh_lieferanten_daten` | `gelernt` | `SELECT * FROM gelernt WHERE titel='*'")} con.close() liste = {} for b in belege: key = bh.schluessel_text(b["liefe` | offen |
| `app.py` | 11021 | `show_bh_export` | `monate` | `SELECT * FROM monate WHERE monat=?", (monat,)).fetchone() abschluesse = {r["monat"]: r for r in con.execute("SELECT * FR` | offen |
| `app.py` | 11022 | `show_bh_export` | `monate` | `SELECT * FROM monate")} unsicher = con.execute("SELECT COUNT(*) FROM belege WHERE status='unsicher'").fetchone()[0] er =` | offen |
| `app.py` | 11023 | `show_bh_export` | `belege` | `SELECT COUNT(*) FROM belege WHERE status='unsicher'").fetchone()[0] er = con.execute("SELECT COUNT(*) FROM belege WHERE ` | offen |
| `app.py` | 11024 | `show_bh_export` | `belege` | `SELECT COUNT(*) FROM belege WHERE art IN ('ER','GS') AND status NOT IN ('ignoriert','doppelt','portal','unsicher') AND s` | offen |
| `app.py` | 11025 | `show_bh_export` | `belege` | `SELECT COUNT(*) FROM belege WHERE art='AR' AND status NOT IN ('ignoriert','doppelt','portal','unsicher') AND substr(datu` | offen |
| `app.py` | 11026 | `show_bh_export` | `konten` | `SELECT k.name, MAX(b.datum) bis FROM konten k LEFT JOIN buchungen b ON b.konto_id=k.id GROUP BY k.id").fetchall() nachtr` | offen |
| `app.py` | 11027 | `show_bh_export` | `belege` | `SELECT COUNT(*) FROM belege b JOIN monate m ON m.monat=substr(b.datum,1,7) WHERE b.erstellt > m.abgeschlossen_am AND b.s` | offen |
| `app.py` | 11083 | `show_bh_einstellungen` | `quellen` | `SELECT * FROM quellen ORDER BY name").fetchall() namen = bh.einstellung(con, "eigene_namen") domains = bh.einstellung(co` | offen |
| `app.py` | 11088 | `show_bh_einstellungen` | `gelernt` | `SELECT * FROM gelernt ORDER BY erstellt DESC").fetchall() regeln = con.execute("SELECT * FROM regeln ORDER BY name").fet` | offen |
| `app.py` | 11089 | `show_bh_einstellungen` | `regeln` | `SELECT * FROM regeln ORDER BY name").fetchall() importe = con.execute("SELECT i.*, k.name konto FROM importe i LEFT JOIN` | offen |
| `app.py` | 11090 | `show_bh_einstellungen` | `importe` | `SELECT i.*, k.name konto FROM importe i LEFT JOIN konten k ON k.id=i.konto_id ORDER BY i.id DESC LIMIT 5").fetchall() co` | offen |
| `app.py` | 11203 | `handle_bh_sammel` | `buchungen` | `SELECT * FROM buchungen WHERE id IN ({','.join('?' for _ in ids)}) AND status != 'zugeordnet'", ids).fetchall() vorhande` | offen |
| `app.py` | 11204 | `handle_bh_sammel` | `regeln` | `SELECT muster FROM regeln")} con.close() if aktion == "offen": con = bh.db() regel_ids = {r["regel_id"] for r` | offen |
| `app.py` | 11209 | `handle_bh_sammel` | `regeln` | `SELECT muster FROM regeln WHERE id IN ({','.join('?' for _ in regel_ids)})", list(regel_ids))] if regel_ids else [] con.` | offen |
| `app.py` | 11275 | `show_bh_uebersprungen_datei` | `uebersprungen` | `SELECT * FROM uebersprungen WHERE id=?", (eid,)).fetchone() if eid.isdigit() else None con.close() pfad = bh.uebersprung` | offen |
| `app.py` | 11333 | `show_bh_protokoll` | `quellen` | `SELECT id, name FROM quellen ORDER BY name").fetchall() if not qid.isdigit() and quellen: qid = str(quellen[0]["id"]) qu` | offen |
| `app.py` | 11337 | `show_bh_protokoll` | `abhol_protokoll` | `SELECT * FROM abhol_protokoll WHERE quelle_id=? ORDER BY id DESC LIMIT 1500", (int(qid) if qid.isdigit() else -1,)).fetc` | offen |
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
| `app.py` | 2361 | `get_time_entries` | `time_entries` | `SELECT * FROM time_entries WHERE work_date LIKE ?" params = [f"{month}%"] if employee: q += " AND employee_name LIKE ?" ` | offen |
| `app.py` | 2392 | `time_entry_by_id` | `time_entries` | `SELECT * FROM time_entries WHERE id=?", (entry_id,)).fetchone() con.close() return row def find_duplicate_time_entry(emp` | offen |
| `app.py` | 2403 | `find_duplicate_time_entry` | `time_entries` | `SELECT * FROM time_entries WHERE work_date=? AND employee_name = ? COLLATE NOCASE` | offen |
| `app.py` | 2529 | `latest_time_export_log` | `time_export_logs` | `SELECT * FROM time_export_logs ORDER BY id DESC LIMIT 1").fetchone() con.close() return row def auto_time_export_attempt` | offen |
| `app.py` | 2536 | `auto_time_export_attempted` | `time_export_logs` | `SELECT id FROM time_export_logs WHERE export_month=? AND auto=1 LIMIT 1", (month,)).fetchone() con.close() return bool(r` | offen |

## AP12 – 1 Abfragen

| Datei | Zeile | Funktion | Tabelle | Abfrage | Stand |
|---|---:|---|---|---|---|
| `app.py` | 2630 | `push_subscription_rows` | `push_subscriptions` | `SELECT * FROM push_subscriptions" if enabled_only: q += " WHERE enabled=1" rows = con.execute(q).fetchall() con.close() ` | offen |

---

*Erzeugt von `werkzeuge/mandanten_bericht.py`. Nicht von Hand ändern –
die Datei wird beim nächsten Lauf überschrieben.*
