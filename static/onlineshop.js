/* OPA PETERS Onlineshop (AP06). Keine Bibliotheken. Alle Preise und Termine kommen vom Server; der Browser zeigt sie nur an. */
(function () {
  'use strict';
  var DATEN = JSON.parse(document.getElementById('op-daten').textContent);
  var KATALOG = DATEN.katalog || { produkte: [], rabatte: [] };
  var SCHLUESSEL = 'op_korb_v1';
  var WOCHENTAGE = ['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So'];
  var MONATE = ['Januar', 'Februar', 'März', 'April', 'Mai', 'Juni', 'Juli', 'August', 'September', 'Oktober', 'November', 'Dezember'];

  function $(s, w) { return (w || document).querySelector(s); }
  function el(tag, attr, kinder) {
    var e = document.createElement(tag);
    Object.keys(attr || {}).forEach(function (k) {
      if (k === 'text') e.textContent = attr[k];
      else if (k === 'html') e.innerHTML = attr[k];
      else if (k.slice(0, 2) === 'on') e.addEventListener(k.slice(2), attr[k]);
      else if (attr[k] !== false && attr[k] != null) e.setAttribute(k, attr[k] === true ? '' : attr[k]);
    });
    (kinder || []).forEach(function (c) { if (c) e.appendChild(typeof c === 'string' ? document.createTextNode(c) : c); });
    return e;
  }
  function euro(c) { return (c / 100).toLocaleString('de-DE', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + ' €'; }
  function iso(d) { return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); }
  function deDatum(s) { var d = new Date(s + 'T12:00:00'); return ['So', 'Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa'][d.getDay()] + ', ' + d.getDate() + '. ' + MONATE[d.getMonth()] + ' ' + d.getFullYear(); }
  function produkt(id) { return KATALOG.produkte.filter(function (p) { return p.id === id; })[0]; }

  /* ---------- Meldungen ---------- */
  function melde(text) {
    var m = $('#op-melder'); var d = el('div', { text: text }); m.appendChild(d);
    setTimeout(function () { d.remove(); }, 3200);
  }

  /* ---------- Warenkorb im Browser (nur Auswahl, keine Preise) ---------- */
  var korb = [];
  try { korb = JSON.parse(localStorage.getItem(SCHLUESSEL) || '[]'); if (!Array.isArray(korb)) korb = []; } catch (e) { korb = []; }
  korb = korb.filter(function (z) { return z && produkt(z.p); });
  function speichern() { try { localStorage.setItem(SCHLUESSEL, JSON.stringify(korb)); } catch (e) { /* privater Modus: Korb bleibt nur auf dieser Seite */ } zaehler(); }
  function gleich(a, b) { return a.p === b.p && (a.t || 0) === (b.t || 0) && JSON.stringify((a.o || []).slice().sort()) === JSON.stringify((b.o || []).slice().sort()); }
  function einlegen(zeile) {
    var treffer = korb.filter(function (z) { return gleich(z, zeile); })[0];
    var p = produkt(zeile.p);
    if (treffer) treffer.m = Math.min(p.max_menge, treffer.m + zeile.m); else korb.push(zeile);
    speichern();
  }
  function stueck() { return korb.reduce(function (s, z) { return s + z.m; }, 0); }
  function zaehler() { var z = $('#op-korb-zahl'); z.textContent = stueck(); z.hidden = stueck() === 0; }

  /* ---------- Server ---------- */
  function api(pfad, body) {
    var opt = body === undefined ? { method: 'GET', credentials: 'same-origin' }
      : { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    return fetch(pfad, opt).then(function (r) { return r.json().catch(function () { return { ok: false, fehler: 'Unerwartete Antwort.', code: 'intern' }; }); })
      .catch(function () { return { ok: false, fehler: 'Keine Verbindung. Bitte prüfe dein Internet und versuche es noch einmal.', code: 'netz' }; });
  }
  var preisTimer = null;
  function preisHolen(positionen, ziel) {
    clearTimeout(preisTimer);
    return new Promise(function (ok) { preisTimer = setTimeout(function () { api('/api/shop/preis', { positionen: positionen }).then(ok); }, 160); });
  }

  /* ---------- Korb-Fenster ---------- */
  var fenster = $('#op-korb'), schleier = $('#op-schleier'), inhalt = $('#op-korb-inhalt'), titel = $('#op-korb-titel');
  var ansicht = 'korb', letzteBerechnung = null, letzterFokus = null;
  function auf(a) {
    letzterFokus = document.activeElement; ansicht = a || 'korb';
    schleier.hidden = false; requestAnimationFrame(function () { schleier.classList.add('sichtbar'); fenster.classList.add('offen'); });
    fenster.setAttribute('aria-hidden', 'false'); document.body.classList.add('op-offen'); zeichne(); fenster.focus();
  }
  function zu() {
    fenster.classList.remove('offen'); schleier.classList.remove('sichtbar'); fenster.setAttribute('aria-hidden', 'true'); document.body.classList.remove('op-offen');
    setTimeout(function () { schleier.hidden = true; }, 220); if (letzterFokus && letzterFokus.focus) letzterFokus.focus();
  }
  $('#op-korb-auf').addEventListener('click', function () { auf('korb'); });
  $('#op-korb-zu').addEventListener('click', zu);
  schleier.addEventListener('click', zu);
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && fenster.classList.contains('offen')) zu(); });
  fenster.addEventListener('keydown', function (e) { // Fokus bleibt im Fenster
    if (e.key !== 'Tab') return;
    var f = fenster.querySelectorAll('button:not([disabled]), input:not([disabled]), select, textarea, a[href]');
    if (!f.length) return; var a = f[0], z = f[f.length - 1];
    if (e.shiftKey && document.activeElement === a) { z.focus(); e.preventDefault(); } else if (!e.shiftKey && document.activeElement === z) { a.focus(); e.preventDefault(); }
  });
  function zeichne() {
    fenster.classList.toggle('breit', ansicht === 'kasse');
    if (ansicht === 'kasse') return kasseZeichnen();
    if (ansicht === 'fertig') return;
    titel.textContent = 'Warenkorb'; inhalt.textContent = '';
    if (!korb.length) {
      inhalt.appendChild(el('p', { text: 'Dein Warenkorb ist noch leer.' }));
      inhalt.appendChild(el('a', { class: 'op-knopf hell', href: '/shop', text: 'Produkte ansehen' })); return;
    }
    inhalt.appendChild(el('p', { class: 'op-klein', text: 'Preise werden gerade geprüft …' }));
    korbPreise();
  }
  function korbPreise() {
    preisHolen(korb).then(function (r) {
      if (ansicht !== 'korb') return;
      inhalt.textContent = '';
      if (!r.ok) {
        inhalt.appendChild(el('div', { class: 'op-fehler', text: r.fehler }));
        if (r.code === 'produkt' || r.code === 'option' || r.code === 'pflicht' || r.code === 'miettage') {
          inhalt.appendChild(el('button', { class: 'op-knopf hell', type: 'button', text: 'Warenkorb leeren', onclick: function () { korb = []; speichern(); zeichne(); } }));
        }
        return;
      }
      letzteBerechnung = r;
      r.zeilen.forEach(function (z, i) {
        var opts = z.optionen.map(function (o) { return o.name; }); if (z.miettage) opts.push(z.miettage + (z.miettage === 1 ? ' Miettag' : ' Miettage'));
        var zeile = el('div', { class: 'op-zeile' }, [
          el('h3', { text: z.name }),
          el('div', { class: 'op-zeilen-preis' }, [z.rabatt_cent ? el('del', { text: euro(z.brutto_cent) }) : null, document.createTextNode(euro(z.summe_cent))]),
          opts.length ? el('p', { text: opts.join(' · ') }) : null,
          z.rabatt_cent ? el('p', { class: 'op-vorteil', text: (z.rabatt_text || 'Rabatt') + ': −' + euro(z.rabatt_cent) }) : null,
          z.anreiz ? el('p', { class: 'op-vorteil', text: z.anreiz }) : null,
          el('div', { class: 'op-zeile-werkzeug' }, [mengenwahl(korb[i], function () { speichern(); zeichne(); }),
            el('button', { class: 'op-text-knopf', type: 'button', text: 'Entfernen', onclick: function () { korb.splice(i, 1); speichern(); zeichne(); } })])]);
        inhalt.appendChild(zeile);
      });
      var summen = el('div', { class: 'op-summen' });
      if (r.rabatt_cent) { summen.appendChild(el('div', {}, [el('span', { text: 'Zwischensumme' }), el('span', { text: euro(r.brutto_cent) })])); summen.appendChild(el('div', {}, [el('span', { text: 'Rabatt' }), el('span', { text: '−' + euro(r.rabatt_cent) })])); }
      summen.appendChild(el('div', { class: 'gesamt' }, [el('span', { text: 'Gesamt' }), el('span', { text: euro(r.summe_cent) })]));
      inhalt.appendChild(summen);
      inhalt.appendChild(el('p', { class: 'op-klein', text: (KATALOG.hinweis_zahlung || '') }));
      inhalt.appendChild(el('button', { class: 'op-knopf voll', type: 'button', text: 'Weiter zur Abholung', onclick: function () { ansicht = 'kasse'; zeichne(); } }));
    });
  }
  function mengenwahl(zeile, geaendert) {
    var p = produkt(zeile.p); var aus = el('output', { text: String(zeile.m) });
    return el('div', { class: 'op-menge' }, [
      el('button', { type: 'button', 'aria-label': 'Eins weniger', text: '−', onclick: function () { if (zeile.m > p.min_menge) { zeile.m--; aus.textContent = zeile.m; geaendert(); } } }), aus,
      el('button', { type: 'button', 'aria-label': 'Eins mehr', text: '+', onclick: function () { if (zeile.m < p.max_menge) { zeile.m++; aus.textContent = zeile.m; geaendert(); } } })]);
  }

  /* ---------- Kasse ---------- */
  var kasse = null;
  function neueVorgangsnummer() {
    var a = new Uint8Array(16); (window.crypto || window.msCrypto).getRandomValues(a);
    return Array.prototype.map.call(a, function (b) { return b.toString(16).padStart(2, '0'); }).join('');
  }
  function zustandKasse() {
    if (!kasse) kasse = { vorgang: neueVorgangsnummer(), monat: null, tag: null, standort: '', marke: null, loesung: null, markeZeit: 0, kalender: null, senden: false };
    return kasse;
  }
  function holeMarke() {
    var k = zustandKasse(); k.marke = null; k.loesung = null;
    return api('/api/shop/marke').then(function (r) {
      if (!r.ok) return; k.marke = r.marke; k.markeZeit = Date.now(); k.minSek = r.min_sekunden || 5;
      rechne(r.marke, r.bits).then(function (l) { if (k.marke === r.marke) { k.loesung = l; knopfStand(); } });
    });
  }
  function nullbits(buf) { var b = new Uint8Array(buf), n = 0; for (var i = 0; i < b.length; i++) { if (b[i] === 0) { n += 8; continue; } n += Math.clz32(b[i]) - 24; break; } return n; }
  function rechne(marke, bits) {  // kleine Rechenaufgabe: schützt vor Massenbestellungen, kostet echte Kundschaft rund eine Sekunde
    var enc = new TextEncoder(), z = 0, st = 256;
    function runde() {
      var ps = [];
      for (var i = 0; i < st; i++) ps.push(crypto.subtle.digest('SHA-256', enc.encode(marke + ':' + (z + i))));
      return Promise.all(ps).then(function (rs) {
        for (var j = 0; j < rs.length; j++) if (nullbits(rs[j]) >= bits) return String(z + j);
        z += st; return new Promise(function (ok) { setTimeout(ok, 0); }).then(runde);
      });
    }
    return runde();
  }
  function knopfStand() {
    var b = $('#op-senden'); if (!b) return; var k = kasse;
    var alt = k.marke ? (Date.now() - k.markeZeit) / 1000 : 0;
    var zeitNoetig = !!($('#op-feld-zeit') && !$('#op-feld-zeit').hidden);
    var bereit = k.marke && k.loesung && alt >= (k.minSek || 5) && k.tag && !k.senden && (!zeitNoetig || k.zeit);
    b.disabled = !bereit; b.textContent = '';
    if (k.senden) { b.appendChild(el('span', { class: 'op-spinner' })); b.appendChild(document.createTextNode(' Wird gesendet …')); }
    else if (!k.tag) b.textContent = 'Bitte zuerst einen Abholtag wählen';
    else if (zeitNoetig && !k.zeit) b.textContent = 'Bitte eine Abholzeit wählen';
    else if (!k.loesung || alt < (k.minSek || 5)) { b.appendChild(el('span', { class: 'op-spinner' })); b.appendChild(document.createTextNode(' Sicherheitsprüfung …')); if (k.marke && k.loesung) setTimeout(knopfStand, 600); }
    else b.textContent = 'Verbindlich bestellen';
  }
  function kasseZeichnen() {
    var k = zustandKasse(); titel.textContent = 'Abholung & Bestellung'; inhalt.textContent = '';
    inhalt.appendChild(el('button', { class: 'op-text-knopf op-zurueck', type: 'button', text: '← zurück zum Warenkorb', onclick: function () { ansicht = 'korb'; zeichne(); } }));
    var fehlerBox = el('div', { id: 'op-kasse-fehler', 'aria-live': 'assertive' });
    inhalt.appendChild(fehlerBox);
    var anzeige = el('div', { id: 'op-kasse-summe' }); inhalt.appendChild(anzeige);
    preisHolen(korb).then(function (r) {
      if (!r.ok) { fehlerBox.appendChild(el('div', { class: 'op-fehler', text: r.fehler })); return; }
      letzteBerechnung = r;
      anzeige.appendChild(el('div', { class: 'op-summen' }, [el('div', { class: 'gesamt' }, [el('span', { text: 'Gesamt (' + stueck() + ' Stück)' }), el('span', { text: euro(r.summe_cent) })])]));
    });
    inhalt.appendChild(el('h3', { class: 'op-schritt', text: '1 · Abholtag wählen' }));
    var kal = el('div', { id: 'op-kal' }); inhalt.appendChild(kal);
    var kalInfo = el('div', { id: 'op-kal-info', class: 'op-klein', 'aria-live': 'polite' }); inhalt.appendChild(kalInfo);
    inhalt.appendChild(el('h3', { class: 'op-schritt', text: '2 · Deine Angaben' }));
    var f = el('div', { id: 'op-form' }); inhalt.appendChild(f);
    f.appendChild(el('label', { class: 'op-feld', id: 'op-feld-standort' }, [el('span', { text: 'Abholort' }), el('select', { id: 'op-standort', onchange: function (e) { k.standort = e.target.value; zeitenZeigen(); knopfStand(); } })]));
    f.appendChild(el('label', { class: 'op-feld', id: 'op-feld-zeit', hidden: true }, [el('span', { text: 'Abholzeit' }), el('select', { id: 'op-zeit', onchange: function (e) { k.zeit = e.target.value; knopfStand(); } })]));
    [['name', 'Name', 'text', 'name'], ['email', 'E-Mail', 'email', 'email'], ['telefon', 'Telefon (für Rückfragen)', 'tel', 'tel']].forEach(function (d) {
      f.appendChild(el('label', { class: 'op-feld' }, [el('span', { text: d[1] }), el('input', { id: 'op-' + d[0], type: d[2], autocomplete: d[3], maxlength: 200, required: true })]));
    });
    f.appendChild(el('label', { class: 'op-feld' }, [el('span', { text: 'Anmerkung (optional)' }), el('textarea', { id: 'op-anmerkung', maxlength: 500, rows: 3 })]));
    f.appendChild(el('div', { class: 'op-honig', 'aria-hidden': 'true' }, [el('label', {}, ['Bitte leer lassen', el('input', { id: 'op-website', type: 'text', name: 'website', tabindex: '-1', autocomplete: 'off' })])]));
    if (KATALOG.datenschutz_text) {
      var txt = KATALOG.datenschutz_link ? el('a', { href: KATALOG.datenschutz_link, target: '_blank', rel: 'noopener', text: KATALOG.datenschutz_text }) : document.createTextNode(KATALOG.datenschutz_text);
      f.appendChild(el('label', { class: 'op-haken' }, [el('input', { type: 'checkbox', id: 'op-datenschutz' }), el('span', {}, [txt])]));
    }
    f.appendChild(el('p', { class: 'op-klein', text: KATALOG.hinweis_zahlung || '' }));
    f.appendChild(el('button', { id: 'op-senden', class: 'op-knopf voll', type: 'button', disabled: true, text: 'Bitte zuerst einen Abholtag wählen', onclick: senden }));
    if (!k.marke || (Date.now() - k.markeZeit) > 90 * 60 * 1000) holeMarke(); else knopfStand();
    kalenderLaden(k.monat || iso(new Date()));
  }
  function kalenderLaden(monat) {
    var k = zustandKasse(), kal = $('#op-kal'); k.monat = monat;
    kal.textContent = ''; kal.appendChild(el('p', { class: 'op-klein', text: 'Kalender wird geladen …' }));
    api('/api/shop/termine', { positionen: korb, monat: monat }).then(function (r) {
      kal.textContent = '';
      if (!r.ok) { kal.appendChild(el('div', { class: 'op-fehler', text: r.fehler })); return; }
      k.kalender = r;
      var d0 = new Date(r.monat + 'T12:00:00'), heute = new Date(), erster = new Date(heute.getFullYear(), heute.getMonth(), 1);
      var vor = new Date(d0.getFullYear(), d0.getMonth() - 1, 1), nach = new Date(d0.getFullYear(), d0.getMonth() + 1, 1);
      var kopf = el('div', { class: 'op-kal-kopf' }, [
        el('button', { type: 'button', 'aria-label': 'Vorheriger Monat', text: '‹', disabled: vor < erster, onclick: function () { kalenderLaden(iso(vor)); } }),
        el('span', { text: MONATE[d0.getMonth()] + ' ' + d0.getFullYear() }),
        el('button', { type: 'button', 'aria-label': 'Nächster Monat', text: '›', onclick: function () { kalenderLaden(iso(nach)); } })]);
      var gitter = el('div', { class: 'op-kal-gitter' });
      WOCHENTAGE.forEach(function (w) { gitter.appendChild(el('div', { class: 'tag-name', text: w })); });
      var offset = (d0.getDay() + 6) % 7; for (var i = 0; i < offset; i++) gitter.appendChild(el('span', { class: 'leer' }));
      r.tage.forEach(function (t) {
        var n = parseInt(t.datum.slice(8), 10), cls = t.frei ? 'frei' : 'zu';
        if (!t.frei && t.alternativen && t.alternativen.length) cls += ' ausgebucht';
        if (k.tag === t.datum) cls += ' gewaehlt';
        gitter.appendChild(el('button', { type: 'button', class: cls, text: String(n), 'aria-label': deDatum(t.datum) + (t.frei ? '' : ' – nicht möglich'), 'aria-pressed': k.tag === t.datum ? 'true' : 'false',
          onclick: function () { tagKlick(t); } }));
      });
      kal.appendChild(el('div', { class: 'op-kal' }, [kopf, gitter]));
      var info = $('#op-kal-info');
      if (r.fruehester && !k.tag) info.textContent = 'Frühester möglicher Abholtag: ' + deDatum(r.fruehester) + '.';
      else if (!r.fruehester) info.textContent = 'Für diesen Warenkorb ist im Moment kein Abholtag frei. Bitte ruf uns an.';
      var sel = $('#op-standort'); sel.textContent = '';
      if (r.vitrine_standort) { sel.appendChild(el('option', { value: r.vitrine_standort, text: r.vitrine_standort + ' (Abholung 12:00 Uhr)' })); k.standort = r.vitrine_standort; sel.disabled = true; }
      else {
        sel.disabled = (r.standorte || []).length < 2; (r.standorte || []).forEach(function (s) { sel.appendChild(el('option', { value: s, text: s })); });
        if (!k.standort || (r.standorte || []).indexOf(k.standort) < 0) k.standort = (r.standorte || [])[0] || ''; sel.value = k.standort;
      }
      tagInfo();
    });
  }
  function zeitenZeigen() {
    var k = zustandKasse(), feld = $('#op-feld-zeit'), sel = $('#op-zeit'); if (!feld || !sel) return;
    var liste = null;
    if (k.kalender && k.kalender.zeiten && k.tag && k.standort && !k.kalender.vitrine_standort) {
      var d = new Date(k.tag + 'T12:00:00'); var wt = String((d.getDay() + 6) % 7);
      var je = k.kalender.zeiten[k.standort]; liste = je ? je[wt] : null;
    }
    sel.textContent = '';
    if (!liste || !liste.length) { feld.hidden = true; k.zeit = ''; return; }
    feld.hidden = false;
    sel.appendChild(el('option', { value: '', text: 'Bitte Uhrzeit wählen' }));
    liste.forEach(function (z) { sel.appendChild(el('option', { value: z, text: z + ' Uhr' })); });
    if (liste.indexOf(k.zeit) >= 0) sel.value = k.zeit; else k.zeit = '';
  }
  function tagInfo() {
    zeitenZeigen();
    var k = zustandKasse(), info = $('#op-kal-info'); if (!info || !k.tag || !k.kalender) return;
    var t = deDatum(k.tag), s = 'Abholung: ' + t + '.';
    if (k.kalender.rueckgabe_tage) {
      var d = new Date(k.tag + 'T12:00:00'); d.setDate(d.getDate() + k.kalender.rueckgabe_tage);
      s = 'Abholung: ' + t + ' um 12:00 Uhr. Rückgabe: ' + deDatum(iso(d)) + ' bis 11:00 Uhr.';
    }
    info.textContent = s;
  }
  function tagKlick(t) {
    var k = zustandKasse(), info = $('#op-kal-info');
    if (!t.frei) {
      info.textContent = '';
      info.appendChild(document.createTextNode((t.grund || 'An diesem Tag ist keine Abholung möglich.') + ' '));
      (t.alternativen || []).forEach(function (a) { info.appendChild(document.createTextNode('Frei wäre: ')); info.appendChild(el('a', { href: '/shop/' + a.slug, text: a.name })); info.appendChild(document.createTextNode('. ')); });
      return;
    }
    k.tag = t.datum; kalenderLaden(k.monat); knopfStand();
  }
  function wert(id) { var e = $('#' + id); return e ? e.value.trim() : ''; }
  function kasseFehler(text, alternativen) {
    var b = $('#op-kasse-fehler'); if (!b) return; b.textContent = ''; if (!text) return;
    var box = el('div', { class: 'op-fehler', text: text }); b.appendChild(box);
    (alternativen || []).forEach(function (a) { box.appendChild(document.createTextNode(' Stattdessen frei: ')); box.appendChild(el('a', { href: '/shop/' + a.slug, text: a.name })); });
    b.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }
  function senden() {
    var k = zustandKasse(); if (k.senden) return; kasseFehler('');
    var ds = $('#op-datenschutz'); if (ds && !ds.checked) { kasseFehler('Bitte den Datenschutzhinweis bestätigen.'); return; }
    if (!wert('op-name') || !wert('op-email') || !wert('op-telefon')) { kasseFehler('Bitte Name, E-Mail und Telefon ausfüllen.'); return; }
    k.senden = true; knopfStand();
    api('/api/shop/bestellen', { vorgang_id: k.vorgang, name: wert('op-name'), email: wert('op-email'), telefon: wert('op-telefon'), anmerkung: wert('op-anmerkung'),
      positionen: korb, abholdatum: k.tag, abholzeit: k.zeit || '', standort: k.standort, marke: k.marke, loesung: k.loesung, datenschutz: !!(ds && ds.checked), website: wert('op-website') }).then(function (r) {
      k.senden = false;
      if (r.ok) { fertig(r); return; }
      if (r.code === 'marke' || r.code === 'zu_schnell') { holeMarke().then(function () { kasseFehler(r.fehler + ' Es wird neu geprüft – bitte gleich noch einmal senden.'); }); }
      else if (r.code === 'zeit') { k.zeit = ''; kasseFehler(r.fehler); kalenderLaden(k.monat); }
      else if (r.code === 'datum' || r.code === 'ausgebucht') { k.tag = null; kasseFehler(r.fehler, r.alternativen); kalenderLaden(k.monat); }
      else kasseFehler(r.fehler || 'Das hat leider nicht geklappt.');
      knopfStand();
    });
  }
  function fertig(r) {
    ansicht = 'fertig'; titel.textContent = 'Danke für deine Bestellung'; inhalt.textContent = '';
    var zeilen = (r.zeilen || []).map(function (z) { return el('li', { text: z.menge + ' × ' + z.name }); });
    var rueck = r.rueckgabe ? el('p', { text: 'Rückgabe: ' + deDatum(r.rueckgabe.slice(0, 10)) + ' bis ' + r.rueckgabe.slice(11, 16) + ' Uhr.' }) : null;
    inhalt.appendChild(el('div', { class: 'op-bestaetigung' }, [
      el('p', { text: 'Wir haben deine Bestellung erhalten.' }), el('div', { class: 'nummer', text: r.bestellnummer }),
      el('p', { text: 'Abholung: ' + deDatum(r.abholdatum) + (r.abholzeit ? ' um ' + r.abholzeit + ' Uhr' : ' ab 12 Uhr') + ' · ' + r.standort }), rueck,
      el('ul', { style: 'list-style:none;padding:0' }, zeilen), el('p', { text: 'Gesamt: ' + euro(r.summe_cent) + ' – ' + (r.zahlart || '') }),
      el('p', { class: 'op-klein', text: 'Bitte notiere dir die Bestellnummer.' }),
      el('button', { class: 'op-knopf', type: 'button', text: 'Weiter einkaufen', onclick: function () { zu(); } })]));
    korb = []; speichern(); kasse = null; ansicht = 'fertig';
  }

  /* ---------- Produktseite ---------- */
  function konfigurator() {
    var wurzel = $('#op-konfig'); if (!wurzel) return;
    var p = produkt(parseInt($('.op-detail').getAttribute('data-produkt'), 10)); if (!p) return;
    var wahl = {}, menge = Math.max(1, p.min_menge), tage = 1;
    var preisBox = el('div', { class: 'op-summe', 'aria-live': 'polite' }), hinweise = el('div', {}), knopf;
    function auswahl() { var o = []; Object.keys(wahl).forEach(function (g) { o = o.concat(wahl[g]); }); return o; }
    function zeile() { return { p: p.id, m: menge, o: auswahl(), t: p.art === 'vitrine' ? tage : 0 }; }
    function vollstaendig() { return p.gruppen.every(function (g) { return !g.pflicht || (wahl[g.id] && wahl[g.id].length); }); }
    function neuRechnen() {
      hinweise.textContent = ''; knopf.disabled = !vollstaendig();
      if (!vollstaendig()) { preisBox.textContent = ''; preisBox.appendChild(el('span', { class: 'op-klein', text: 'Bitte wähle zuerst alle Pflichtangaben.' })); return; }
      preisHolen([zeile()]).then(function (r) {
        preisBox.textContent = ''; if (!r.ok) { preisBox.appendChild(el('span', { class: 'op-fehler', text: r.fehler })); knopf.disabled = true; return; }
        var z = r.zeilen[0];
        if (z.rabatt_cent) preisBox.appendChild(el('del', { text: euro(z.brutto_cent) }));
        preisBox.appendChild(el('strong', { text: euro(z.summe_cent) }));
        if (menge > 1) preisBox.appendChild(el('span', { class: 'op-klein', text: '(' + euro(z.einzel_cent) + ' je Stück)' }));
        if (z.rabatt_cent) hinweise.appendChild(el('div', { class: 'op-vorteil', text: (z.rabatt_text || 'Mengenrabatt') + ': du sparst ' + euro(z.rabatt_cent) + '.' }));
        if (z.anreiz) hinweise.appendChild(el('div', { class: 'op-vorteil', text: z.anreiz }));
      });
    }
    p.gruppen.forEach(function (g) {
      var fs = el('fieldset', {}, [el('legend', { text: g.titel + (g.pflicht ? '' : ' (optional)') })]), reihe = el('div', { class: 'op-wahl' });
      g.optionen.forEach(function (o) {
        var typ = g.typ === 'mehrfach' ? 'checkbox' : 'radio';
        var inp = el('input', { type: typ, name: 'g' + g.id, value: o.id, onchange: function () {
          if (typ === 'radio') wahl[g.id] = [o.id];
          else { wahl[g.id] = Array.prototype.map.call(fs.querySelectorAll('input:checked'), function (i) { return parseInt(i.value, 10); }); }
          neuRechnen(); } });
        reihe.appendChild(el('label', {}, [inp, el('span', {}, [o.name, o.aufpreis_cent ? el('small', { text: '+' + euro(o.aufpreis_cent) }) : null])]));
      });
      fs.appendChild(reihe); wurzel.appendChild(fs);
    });
    if (p.art === 'vitrine') {
      var fs2 = el('fieldset', {}, [el('legend', { text: 'Wie viele Miettage?' })]), r2 = el('div', { class: 'op-wahl' });
      [1, 2, 3].forEach(function (n) {
        r2.appendChild(el('label', {}, [el('input', { type: 'radio', name: 'tage', value: n, checked: n === 1, onchange: function () { tage = n; neuRechnen(); } }),
          el('span', {}, [n + (n === 1 ? ' Tag' : ' Tage'), n > 1 ? el('small', { text: '+' + euro(p.zusatztag_cent * (n - 1)) }) : null])]));
      });
      fs2.appendChild(r2); fs2.appendChild(el('p', { class: 'op-klein', text: 'Abholung am Veranstaltungstag um 12:00 Uhr, Rückgabe am Tag nach dem letzten Miettag bis 11:00 Uhr. Jeder weitere Tag kostet ' + euro(p.zusatztag_cent) + ' extra.' })); wurzel.appendChild(fs2);
    }
    if (p.max_menge > 1 || p.min_menge > 1) {
      var aus = el('output', { text: String(menge) });
      wurzel.appendChild(el('fieldset', {}, [el('legend', { text: 'Menge' }), el('div', { class: 'op-menge' }, [
        el('button', { type: 'button', 'aria-label': 'Eins weniger', text: '−', onclick: function () { if (menge > p.min_menge) { menge--; aus.textContent = menge; neuRechnen(); } } }), aus,
        el('button', { type: 'button', 'aria-label': 'Eins mehr', text: '+', onclick: function () { if (menge < p.max_menge) { menge++; aus.textContent = menge; neuRechnen(); } } })])]));
    }
    wurzel.appendChild(preisBox); wurzel.appendChild(hinweise);
    knopf = el('button', { class: 'op-knopf voll', type: 'button', text: 'In den Warenkorb', onclick: function () { einlegen(zeile()); melde(p.name + ' liegt im Warenkorb.'); auf('korb'); } });
    wurzel.appendChild(knopf);
    var rest = [];
    if (p.abholzeiten) rest.push('Abholzeiten: ' + p.abholzeiten);
    rest.push('Vorlauf: ' + p.vorlauf_tage + ' Tage vor Abholung bestellen.');
    wurzel.appendChild(el('p', { class: 'op-klein', text: rest.join(' · ') }));
    neuRechnen();
  }

  zaehler();
  konfigurator();
})();
