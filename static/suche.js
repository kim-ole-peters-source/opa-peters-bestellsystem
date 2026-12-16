/* Gemeinsame Suche für alle Listen, die ohne Neuladen filtern.
   Dieselben Regeln stecken in app.py (suche_falten / suche_passt) –
   Änderungen bitte an beiden Stellen.

   Ein Suchbegriff gilt als Treffer, wenn er
     - irgendwo im Text steckt (auch mitten im Wort: "mehl" -> Weizenmehl, "5" -> 550)
     - zu den Anfangsbuchstaben passt ("ws5" -> Weizenmehl Sonnengold 550)
     - oder ein Wort trotz Tippfehler meint ("vanile" -> Vanille, "sonnegold" -> Sonnengold)
   Mehrere Begriffe müssen alle passen, die Reihenfolge ist egal. */
(function () {
  'use strict';

  function falten(text) {
    return String(text == null ? '' : text).toLowerCase()
      .replace(/ä/g, 'ae').replace(/ö/g, 'oe').replace(/ü/g, 'ue').replace(/ß/g, 'ss')
      .replace(/é|è/g, 'e').replace(/á|à/g, 'a').replace(/ç/g, 'c').replace(/ñ/g, 'n')
      .replace(/(\d)[.,](\d)/g, '$1$2')
      .replace(/[^a-z0-9]+/g, ' ')
      .trim();
  }

  function ziel(text) {
    var worte = falten(text).split(' ').filter(Boolean);
    var initialen = '';
    for (var i = 0; i < worte.length; i++) initialen += worte[i].charAt(0);
    return { worte: worte, kompakt: worte.join(''), initialen: initialen };
  }

  /* Levenshtein, bricht ab sobald der Abstand zu groß wird */
  function abstand(a, b, maximum) {
    if (Math.abs(a.length - b.length) > maximum) return maximum + 1;
    if (a === b) return 0;
    var vorher = [], j, i;
    for (j = 0; j <= b.length; j++) vorher[j] = j;
    for (i = 1; i <= a.length; i++) {
      var aktuell = [i], bester = i;
      for (j = 1; j <= b.length; j++) {
        var kosten = a.charAt(i - 1) === b.charAt(j - 1) ? 0 : 1;
        var wert = Math.min(vorher[j] + 1, aktuell[j - 1] + 1, vorher[j - 1] + kosten);
        aktuell[j] = wert;
        if (wert < bester) bester = wert;
      }
      if (bester > maximum) return maximum + 1;
      vorher = aktuell;
    }
    return vorher[b.length];
  }

  function hatZiffer(text) { return /\d/.test(text); }

  function tokenPasst(z, token) {
    if (!token) return true;
    if (z.kompakt.indexOf(token) !== -1) return true;
    if (token.length >= 2 && z.initialen.indexOf(token) !== -1) return true;
    if (token.length < 3 || hatZiffer(token)) return false;
    /* zwei Tippfehler erst bei langen Wörtern ("straciatela"),
       bei kurzen führt das sonst zu Unsinn ("frische" -> "Flasche") */
    var maximum = token.length >= 9 ? 2 : 1;
    var i;
    for (i = 0; i < z.worte.length; i++) {
      var wort = z.worte[i];
      if (wort.length < 3) continue;
      if (abstand(wort, token, maximum) <= maximum) return true;
      if (wort.length > token.length
        && abstand(wort.slice(0, token.length + maximum), token, maximum) <= maximum) return true;
    }
    /* Tippfehler in einem zusammengeschriebenen Suchbegriff
       ("weizemehlsonnengold" für "Weizenmehl Sonnengold").
       Erst ab 6 Zeichen und nur gleich lange Stücke – sonst findet
       "mehl" auch "Karamellsoße" und "kirsche" jedes "Dänische". */
    if (token.length >= 6) {
      var kompakt = z.kompakt, a = token.charAt(0), b = token.charAt(1), laenge = token.length;
      for (i = 0; i + laenge <= kompakt.length; i++) {
        var zeichen = kompakt.charAt(i);
        if (zeichen !== a && zeichen !== b) continue;
        /* hier nur ein Tippfehler erlaubt: mit zwei würde "kirsche"
           auch "Türkische" und "frische" auch "Flasche" finden */
        if (abstand(kompakt.substr(i, laenge), token, 1) <= 1) return true;
      }
    }
    return false;
  }

  function begriffe(anfrage) {
    return falten(anfrage).split(' ').filter(Boolean);
  }

  /* Ziel einmal pro Element berechnen und am Element merken –
     sonst wird bei jedem Tastendruck alles neu zerlegt. */
  function zielVon(element, attribut) {
    var roh = element.getAttribute(attribut || 'data-suche') || '';
    if (element.__opZielRoh !== roh) {
      element.__opZielRoh = roh;
      element.__opZiel = ziel(roh);
    }
    return element.__opZiel;
  }

  function passt(textOderZiel, anfrage) {
    var tokens = typeof anfrage === 'string' ? begriffe(anfrage) : anfrage;
    if (!tokens || !tokens.length) return true;
    var z = (textOderZiel && textOderZiel.kompakt !== undefined) ? textOderZiel : ziel(textOderZiel);
    for (var i = 0; i < tokens.length; i++) {
      if (!tokenPasst(z, tokens[i])) return false;
    }
    return true;
  }

  /* Vorschlagsliste unter dem Suchfeld, wie bei einer Suchmaschine.
     Zeigt die ersten Treffer, Pfeiltasten und Klick wählen aus.
     optionen: { feld, zeilen, attribut, titelWahl, unterWahl, maximal, beiAuswahl } */
  function vorschlag(optionen) {
    var feld = optionen.feld;
    if (!feld || feld.__opVorschlag) return null;
    feld.__opVorschlag = true;

    var huelle = document.createElement('span');
    huelle.className = 'op-suche-huelle';
    feld.parentNode.insertBefore(huelle, feld);
    huelle.appendChild(feld);

    var kasten = document.createElement('div');
    kasten.className = 'op-vorschlag';
    kasten.hidden = true;
    kasten.setAttribute('role', 'listbox');
    huelle.appendChild(kasten);

    feld.setAttribute('autocomplete', 'off');
    feld.setAttribute('role', 'combobox');
    feld.setAttribute('aria-expanded', 'false');
    feld.setAttribute('aria-autocomplete', 'list');

    var treffer = [], aktiv = -1, stumm = false;

    function textVon(zeile, wahl) {
      if (!wahl) return '';
      var e = zeile.querySelector(wahl);
      return e ? (e.textContent || '').replace(/\s+/g, ' ').trim() : '';
    }

    function zu() {
      kasten.hidden = true;
      kasten.innerHTML = '';
      feld.setAttribute('aria-expanded', 'false');
      treffer = [];
      aktiv = -1;
    }

    function markieren() {
      Array.prototype.forEach.call(kasten.children, function (kind, i) {
        kind.classList.toggle('ist-aktiv', i === aktiv);
        kind.setAttribute('aria-selected', i === aktiv ? 'true' : 'false');
      });
    }

    function waehlen(i) {
      var zeile = treffer[i];
      if (!zeile) return;
      var titel = textVon(zeile, optionen.titelWahl || 'b') || textVon(zeile, 'td');
      zu();
      if (optionen.beiAuswahl) {
        optionen.beiAuswahl(zeile, titel, feld);
      } else {
        if (titel) {
          feld.value = titel;
          stumm = true;   // die Liste soll nach der Auswahl zubleiben
          feld.dispatchEvent(new Event('input', { bubbles: true }));
          stumm = false;
        }
        if (zeile.scrollIntoView) zeile.scrollIntoView({ block: 'center' });
        zeile.classList.add('op-gefunden');
        setTimeout(function () { zeile.classList.remove('op-gefunden'); }, 1600);
      }
    }

    function aufbauen() {
      if (stumm) return;
      var tokens = begriffe(feld.value);
      if (!tokens.length) { zu(); return; }
      var alle = Array.prototype.slice.call(
        typeof optionen.zeilen === 'function' ? optionen.zeilen() : optionen.zeilen
      );
      var gefunden = [];
      for (var i = 0; i < alle.length && gefunden.length < (optionen.maximal || 8); i++) {
        if (passt(zielVon(alle[i], optionen.attribut), tokens)) gefunden.push(alle[i]);
      }
      treffer = gefunden;
      aktiv = -1;
      if (!treffer.length) { zu(); return; }
      kasten.innerHTML = '';
      treffer.forEach(function (zeile, i) {
        var eintrag = document.createElement('button');
        eintrag.type = 'button';
        eintrag.className = 'op-vorschlag-eintrag';
        eintrag.setAttribute('role', 'option');
        var titel = textVon(zeile, optionen.titelWahl || 'b') || textVon(zeile, 'b')
          || textVon(zeile, 'td') || (zeile.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 70) || '…';
        var unter = textVon(zeile, optionen.unterWahl || 'small');
        eintrag.innerHTML = '<b></b>' + (unter ? '<small></small>' : '');
        eintrag.querySelector('b').textContent = titel;
        if (unter) eintrag.querySelector('small').textContent = unter;
        eintrag.addEventListener('mousedown', function (e) { e.preventDefault(); waehlen(i); });
        eintrag.addEventListener('mouseenter', function () { aktiv = i; markieren(); });
        kasten.appendChild(eintrag);
      });
      kasten.hidden = false;
      feld.setAttribute('aria-expanded', 'true');
    }

    feld.addEventListener('input', aufbauen);
    feld.addEventListener('focus', aufbauen);
    feld.addEventListener('blur', function () { setTimeout(zu, 120); });
    feld.addEventListener('keydown', function (e) {
      if (kasten.hidden || !treffer.length) {
        if (e.key === 'Escape') { feld.value = ''; feld.dispatchEvent(new Event('input', { bubbles: true })); }
        return;
      }
      if (e.key === 'ArrowDown') { e.preventDefault(); aktiv = (aktiv + 1) % treffer.length; markieren(); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); aktiv = (aktiv <= 0 ? treffer.length : aktiv) - 1; markieren(); }
      else if (e.key === 'Enter') {
        if (aktiv >= 0) { e.preventDefault(); waehlen(aktiv); }
        else { zu(); }
      } else if (e.key === 'Escape') { e.preventDefault(); zu(); }
    });
    return { aufbauen: aufbauen, zu: zu };
  }

  /* Hängt eine Suche an eine Liste: filtert bei jedem Tastendruck.
     optionen: { feld, zeilen (Funktion oder NodeList), attribut,
                 gruppen, leer, zaehler, zusatz (Funktion -> bool) } */
  function verbinden(optionen) {
    var feld = optionen.feld;
    if (!feld) return function () {};
    function zeilenJetzt() {
      var z = optionen.zeilen;
      return Array.prototype.slice.call(typeof z === 'function' ? z() : z);
    }
    function filtern() {
      var tokens = begriffe(feld.value);
      var zeilen = zeilenJetzt();
      var sichtbar = 0;
      zeilen.forEach(function (zeile) {
        var ok = passt(zielVon(zeile, optionen.attribut), tokens)
          && (!optionen.zusatz || optionen.zusatz(zeile));
        zeile.hidden = !ok;
        if (ok) sichtbar += 1;
      });
      if (optionen.gruppen) {
        var wahl = optionen.zeilenWahl || '[data-suche]:not([hidden])';
        Array.prototype.forEach.call(
          typeof optionen.gruppen === 'function' ? optionen.gruppen() : optionen.gruppen,
          function (gruppe) {
            gruppe.hidden = tokens.length > 0 && !gruppe.querySelector(wahl);
            if (tokens.length && gruppe.tagName === 'DETAILS') gruppe.open = true;
          }
        );
      }
      if (optionen.leer) optionen.leer.hidden = sichtbar > 0 || !zeilen.length;
      if (optionen.zaehler) optionen.zaehler(sichtbar, zeilen.length, tokens.length > 0);
      /* Zwischenüberschriften (z. B. Datumszeilen) ohne sichtbare Zeile darunter ausblenden */
      if (optionen.ueberschriften) {
        var reihe = Array.prototype.slice.call(document.querySelectorAll(
          optionen.ueberschriften + ',' + (optionen.zeilenWahl || '[data-suche]')
        ));
        var offen = null;
        reihe.concat([null]).forEach(function (element) {
          var istKopf = element === null || element.matches(optionen.ueberschriften);
          if (istKopf) {
            if (offen) offen.kopf.hidden = tokens.length > 0 && !offen.treffer;
            offen = element ? { kopf: element, treffer: false } : null;
          } else if (offen && !element.hidden) {
            offen.treffer = true;
          }
        });
      }
    }
    feld.addEventListener('input', filtern);
    feld.addEventListener('search', filtern);
    if (optionen.vorschlaege !== false) {
      vorschlag({
        feld: feld,
        zeilen: optionen.zeilen,
        attribut: optionen.attribut,
        titelWahl: optionen.titelWahl,
        unterWahl: optionen.unterWahl,
        beiAuswahl: optionen.beiAuswahl
      });
    }
    if (feld.value) filtern();
    return filtern;
  }


  /* ---------------------------------------------------------------- Relevanz
     Ordnung (kleiner = besser):
       0 Name exakt · 1 Artikelnummer exakt · 2 Wortanfang im Namen · 3 mitten im Namen
       4 nur in weiteren Feldern (Nummer, Lieferant …) · 5 ähnlich (Tippfehler, Initialen)
     Innerhalb gleicher Stufe alphabetisch. Wörter mit Tippfehler stehen immer hinter echten Teilwort-Treffern. */
  function wortAnfang(z, token) {
    for (var i = 0; i < z.worte.length; i++) if (z.worte[i].indexOf(token) === 0) return true;
    return false;
  }

  function bewerten(name, extra, nummer, anfrage) {
    var tokens = typeof anfrage === 'string' ? begriffe(anfrage) : anfrage;
    if (!tokens.length) return 3;
    var zn = ziel(name), ze = ziel(extra || ''), alle = ziel((name || '') + ' ' + (extra || ''));
    var voll = tokens.join('');
    if (zn.kompakt === voll) return 0;
    if (nummer) {
      var nummern = String(nummer).split('|');
      for (var n = 0; n < nummern.length; n++) if (falten(nummern[n]).replace(/ /g, '') === voll) return 1;
    }
    var stufe = 2;
    for (var i = 0; i < tokens.length; i++) {
      var t = tokens[i], k;
      if (wortAnfang(zn, t)) k = 2;
      else if (zn.kompakt.indexOf(t) !== -1) k = 3;
      else if (ze.kompakt.indexOf(t) !== -1 || zn.kompakt.indexOf(t) === -1 && (zn.kompakt + ze.kompakt).indexOf(t) !== -1) k = 4;
      else if (tokenPasst(alle, t)) k = 5;
      else return -1;
      if (k > stufe) stufe = k;
    }
    return stufe;
  }

  /* Sortiert Einträge {name, extra, nummer} nach Relevanz; nicht passende fallen heraus.
     Ähnliche Treffer (Stufe 5) erscheinen nur, wenn es weniger als 5 echte Treffer gibt. */
  function rangliste(eintraege, anfrage) {
    var tokens = begriffe(anfrage), erg = [], echte = 0, i;
    for (i = 0; i < eintraege.length; i++) {
      var e = eintraege[i], r = bewerten(e.name, e.extra, e.nummer, tokens);
      if (r < 0) continue;
      if (r < 5) echte++;
      erg.push({ eintrag: e, rang: r, schluessel: falten(e.name) });
    }
    if (echte >= 5) erg = erg.filter(function (x) { return x.rang < 5; });
    erg.sort(function (a, b) {
      if (a.rang !== b.rang) return a.rang - b.rang;
      return a.schluessel < b.schluessel ? -1 : a.schluessel > b.schluessel ? 1 : 0;
    });
    return erg.map(function (x) { return x.eintrag; });
  }

  /* Markiert die gefundenen Teile im Originaltext (Umlaute: "ae" findet "ä"). Gibt DOM-Knoten zurück. */
  function hervorheben(text, anfrage, huelle) {
    text = String(text == null ? '' : text);
    var tokens = begriffe(anfrage), kompakt = '', abbild = [], i, j;
    for (i = 0; i < text.length; i++) {
      var f = falten(text.charAt(i)).replace(/ /g, '');
      for (j = 0; j < f.length; j++) { kompakt += f.charAt(j); abbild.push(i); }
    }
    var markiert = new Array(text.length);
    tokens.forEach(function (t) {
      var pos = kompakt.indexOf(t);
      if (pos === -1) return;
      for (var k = abbild[pos]; k <= abbild[pos + t.length - 1]; k++) markiert[k] = true;
    });
    var teil = '', an = false;
    function aus() {
      if (!teil) return;
      if (an) { var m = document.createElement('mark'); m.textContent = teil; huelle.appendChild(m); }
      else huelle.appendChild(document.createTextNode(teil));
      teil = '';
    }
    for (i = 0; i < text.length; i++) {
      var m2 = !!markiert[i];
      if (m2 !== an) { aus(); an = m2; }
      teil += text.charAt(i);
    }
    aus();
    return huelle;
  }

  /* ---------------------------------------------------------------- Durchsuchbare Auswahl
     Verwandelt ein <select> in ein Suchfeld mit Trefferliste. Das <select> bleibt (versteckt) die
     einzige Quelle des Wertes: übermittelt wird immer die echte ID, Freitext wird nie gespeichert.
     Pro <option> auswertbar:  data-suche (weitere durchsuchbare Wörter), data-info (Zusatzzeile),
     data-nummer (Artikelnummern, mit | getrennt).  Am <select>: data-fest = nie umbauen. */
  var PORTION = 60, SCHWELLE = 15, zaehler = 0;

  function auswahl(sel, opt) {
    opt = opt || {};
    if (!sel || sel.__opAuswahl || sel.multiple || sel.size > 1) return null;
    sel.__opAuswahl = true;

    var eintraege = [], leer = null;
    Array.prototype.forEach.call(sel.options, function (o) {
      if (o.value === '') { leer = o.textContent.trim(); return; }
      eintraege.push({
        wert: o.value, name: o.textContent.replace(/\s+/g, ' ').trim(),
        extra: o.getAttribute('data-suche') || '', info: [o.parentNode && o.parentNode.tagName === 'OPTGROUP' ? o.parentNode.label : '', o.getAttribute('data-info') || ''].filter(Boolean).join(' · '),
        nummer: o.getAttribute('data-nummer') || '', gesperrt: o.disabled
      });
    });

    var id = 'opa' + (++zaehler);
    var huelle = document.createElement('div'); huelle.className = 'op-auswahl';
    var feldHuelle = document.createElement('div'); feldHuelle.className = 'op-auswahl-feld';
    var feld = document.createElement('input');
    feld.type = 'text'; feld.className = 'op-auswahl-eingabe'; feld.id = id;
    feld.setAttribute('role', 'combobox'); feld.setAttribute('aria-expanded', 'false');
    feld.setAttribute('aria-autocomplete', 'list'); feld.setAttribute('aria-controls', id + '-liste');
    feld.setAttribute('autocomplete', 'off'); feld.setAttribute('autocapitalize', 'off'); feld.setAttribute('spellcheck', 'false');
    feld.setAttribute('enterkeyhint', 'done');
    feld.placeholder = opt.platzhalter || sel.getAttribute('data-platzhalter') || (leer && leer.indexOf('…') === -1 ? leer : 'Suchen …');
    if (sel.required) feld.required = true;
    if (sel.getAttribute('aria-label')) feld.setAttribute('aria-label', sel.getAttribute('aria-label'));
    if (sel.disabled) feld.disabled = true;
    var weg = document.createElement('button');
    weg.type = 'button'; weg.className = 'op-auswahl-weg'; weg.setAttribute('aria-label', 'Auswahl zurücksetzen'); weg.textContent = '×'; weg.hidden = true;
    var liste = document.createElement('div');
    liste.className = 'op-auswahl-liste'; liste.id = id + '-liste'; liste.setAttribute('role', 'listbox'); liste.hidden = true;
    var kopf = document.createElement('div'); kopf.className = 'op-auswahl-zahl'; kopf.setAttribute('aria-live', 'polite');
    var zeilen = document.createElement('div'); zeilen.className = 'op-auswahl-zeilen';
    liste.appendChild(kopf); liste.appendChild(zeilen);
    feldHuelle.appendChild(feld); feldHuelle.appendChild(weg);
    huelle.appendChild(feldHuelle); huelle.appendChild(liste);
    /* label[for]-Verknüpfung: das Label umschließt das select, daher Feld vor das select setzen */
    sel.parentNode.insertBefore(huelle, sel);
    sel.classList.add('op-auswahl-versteckt');
    sel.setAttribute('tabindex', '-1'); sel.setAttribute('aria-hidden', 'true');
    if (sel.required) sel.setAttribute('data-war-pflicht', '1'), sel.required = false;

    var treffer = [], gezeigt = 0, aktiv = -1, offen = false, merken = '';

    function gewaehlt() {
      for (var i = 0; i < eintraege.length; i++) if (eintraege[i].wert === sel.value) return eintraege[i];
      return null;
    }
    function gueltigkeit() {
      if (feld.disabled) { feld.setCustomValidity(''); return; }
      if (feld.value.trim() && !sel.value) feld.setCustomValidity('Bitte einen Eintrag aus der Liste wählen.');
      else if (!feld.value.trim() && sel.getAttribute('data-war-pflicht')) feld.setCustomValidity('Bitte einen Eintrag aus der Liste wählen.');
      else feld.setCustomValidity('');
    }
    function anzeigen() {
      var g = gewaehlt();
      feld.value = g ? g.name : '';
      merken = feld.value;
      weg.hidden = !g || feld.disabled;
      huelle.classList.toggle('hat-wert', !!g);
      gueltigkeit();
    }
    function zu() {
      liste.hidden = true; offen = false; aktiv = -1;
      feld.setAttribute('aria-expanded', 'false'); feld.removeAttribute('aria-activedescendant');
      /* ungültigen Freitext zurücksetzen: sichtbar ist immer, was gespeichert wird */
      if (feld.value.trim() && !sel.value) { feld.value = ''; }
      else if (sel.value && feld.value !== merken) anzeigen();
      gueltigkeit();
    }
    function setzen(wert) {
      var geaendert = sel.value !== wert;
      sel.value = wert;
      anzeigen();
      if (geaendert) { sel.dispatchEvent(new Event('input', { bubbles: true })); sel.dispatchEvent(new Event('change', { bubbles: true })); }
    }
    function markieren(scrollen) {
      var kinder = zeilen.querySelectorAll('.op-auswahl-eintrag');
      Array.prototype.forEach.call(kinder, function (k, i) {
        var ist = i === aktiv;
        k.classList.toggle('ist-aktiv', ist); k.setAttribute('aria-selected', ist ? 'true' : 'false');
        if (ist) { feld.setAttribute('aria-activedescendant', k.id); if (scrollen && k.scrollIntoView) k.scrollIntoView({ block: 'nearest' }); }
      });
    }
    function zeile(e, i, anfrage) {
      var b = document.createElement('div');
      b.className = 'op-auswahl-eintrag'; b.id = id + '-o' + i; b.setAttribute('role', 'option'); b.setAttribute('data-wert', e.wert);
      b.setAttribute('aria-selected', 'false');
      if (e.wert === sel.value) b.classList.add('ist-gewaehlt');
      var t = document.createElement('b'); hervorheben(e.name, anfrage, t); b.appendChild(t);
      if (e.info) { var u = document.createElement('small'); hervorheben(e.info, anfrage, u); b.appendChild(u); }
      b.addEventListener('mousedown', function (ev) { ev.preventDefault(); });
      b.addEventListener('click', function () { setzen(e.wert); zu(); });
      b.addEventListener('mouseenter', function () { aktiv = i; markieren(false); });
      return b;
    }
    function mehrLaden() {
      var bis = Math.min(treffer.length, gezeigt + PORTION), anfrage = feld.value;
      for (var i = gezeigt; i < bis; i++) zeilen.appendChild(zeile(treffer[i], i, anfrage));
      gezeigt = bis;
      kopf.textContent = (anfrage.trim() ? treffer.length + ' von ' + eintraege.length + ' Treffern' : eintraege.length + ' Einträge') +
        (gezeigt < treffer.length ? ' – weiter scrollen zeigt mehr' : '');
    }
    function aufbauen(ohneFilter) {
      var anfrage = ohneFilter ? '' : feld.value;
      var verfuegbar = eintraege.filter(function (e) { return !e.gesperrt; });
      treffer = begriffe(anfrage).length ? rangliste(verfuegbar, anfrage) : verfuegbar.slice().sort(function (a, b) {
        var x = falten(a.name), y = falten(b.name); return x < y ? -1 : x > y ? 1 : 0;
      });
      zeilen.innerHTML = ''; gezeigt = 0; aktiv = -1;
      if (!treffer.length) {
        kopf.textContent = '';
        var n = document.createElement('p'); n.className = 'op-auswahl-leer';
        n.textContent = 'Kein Treffer für „' + anfrage.trim() + '“. Anderen Suchbegriff versuchen.'; zeilen.appendChild(n);
      } else {
        mehrLaden();
        if (sel.value) {   /* gewählten Eintrag anspringen, wenn die Liste ohne Filter geöffnet wird */
          for (var i = 0; i < treffer.length && i < gezeigt; i++) if (treffer[i].wert === sel.value) { aktiv = i; break; }
        }
      }
      liste.hidden = false; offen = true; feld.setAttribute('aria-expanded', 'true');
      markieren(true);
    }
    liste.addEventListener('scroll', function () {
      if (gezeigt < treffer.length && liste.scrollTop + liste.clientHeight >= liste.scrollHeight - 80) { mehrLaden(); markieren(false); }
    });
    liste.addEventListener('mousedown', function (ev) { ev.preventDefault(); });

    feld.addEventListener('input', function () {
      if (sel.value) { sel.value = ''; sel.dispatchEvent(new Event('change', { bubbles: true })); huelle.classList.remove('hat-wert'); }
      weg.hidden = !feld.value;
      gueltigkeit();
      aufbauen(false);
      /* Treffer so zeigen, dass der erste vorgewählt ist – Enter wählt ihn */
      if (treffer.length) { aktiv = 0; markieren(false); }
    });
    feld.addEventListener('focus', function () { if (!feld.disabled) { feld.select(); if (!offen) aufbauen(!!sel.value || !feld.value.trim()); } });
    feld.addEventListener('click', function () { if (!offen && !feld.disabled) aufbauen(!!sel.value || !feld.value.trim()); });
    feld.addEventListener('blur', function () { setTimeout(function () { if (document.activeElement !== feld) zu(); }, 120); });
    feld.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        if (!offen) { aufbauen(!!sel.value || !feld.value.trim()); return; }
        var anz = zeilen.querySelectorAll('.op-auswahl-eintrag').length;
        if (!anz) return;
        if (e.key === 'ArrowDown') { aktiv = aktiv + 1; if (aktiv >= anz && gezeigt < treffer.length) mehrLaden(); anz = zeilen.querySelectorAll('.op-auswahl-eintrag').length; aktiv = aktiv % anz; }
        else aktiv = (aktiv <= 0 ? anz : aktiv) - 1;
        markieren(true);
      } else if (e.key === 'Enter') {
        if (offen) {
          e.preventDefault();               /* nie das Formular abschicken, solange die Liste offen ist */
          var wahl = aktiv >= 0 ? treffer[aktiv] : (treffer.length === 1 ? treffer[0] : null);
          if (wahl) { setzen(wahl.wert); zu(); }
        } else if (feld.value.trim() && !sel.value) { e.preventDefault(); }
      } else if (e.key === 'Escape') {
        if (offen) { e.preventDefault(); e.stopPropagation(); zu(); }
      } else if (e.key === 'Tab') { if (offen && aktiv >= 0 && feld.value.trim() && !sel.value && treffer[aktiv]) { setzen(treffer[aktiv].wert); } zu(); }
    });
    weg.addEventListener('click', function () { setzen(''); feld.focus(); aufbauen(true); });
    sel.addEventListener('change', function () { if (sel.value !== (gewaehlt() ? gewaehlt().wert : '')) return; if (document.activeElement !== feld) anzeigen(); });
    var form = sel.form;
    if (form) {
      form.addEventListener('reset', function () { setTimeout(anzeigen, 0); });
      form.addEventListener('submit', function (ev) {
        gueltigkeit();
        if (!feld.checkValidity() && !ev.defaultPrevented) { ev.preventDefault(); feld.reportValidity(); }
      }, true);
    }
    var lab = sel.closest('label');
    if (lab) lab.removeAttribute('for');
    anzeigen();
    return { setzen: setzen, neuLesen: function () { location.reload(); } };
  }

  /* Alle großen Auswahlmenüs der Seite umbauen. Kleine, feste Menüs (Status, Art …) bleiben unverändert:
     weniger als SCHWELLE Einträge oder data-fest. Mit data-suchwahl erzwingbar. */
  function auswahlAutomatisch(wurzel) {
    Array.prototype.forEach.call((wurzel || document).querySelectorAll('select'), function (sel) {
      if (sel.__opAuswahl || sel.hasAttribute('data-fest') || sel.hasAttribute('data-auto-submit') || (sel.hasAttribute('onchange') && !sel.hasAttribute('data-suchwahl'))) return;
      if (sel.closest('template')) return;
      var n = sel.options.length;
      if (!sel.hasAttribute('data-suchwahl') && Array.prototype.every.call(sel.options, function (o) { return /^[\d:.\s-]*$/.test(o.textContent); })) return;
      if (sel.hasAttribute('data-suchwahl') || n >= SCHWELLE) auswahl(sel);
    });
  }

  window.opSuche = {
    vorschlag: vorschlag,
    falten: falten,
    ziel: ziel,
    zielVon: zielVon,
    begriffe: begriffe,
    passt: passt,
    verbinden: verbinden,
    bewerten: bewerten,
    rangliste: rangliste,
    hervorheben: hervorheben,
    auswahl: auswahl,
    auswahlAutomatisch: auswahlAutomatisch
  };

  function start() {
    auswahlAutomatisch(document);
    /* nachträglich eingefügte Zeilen (z. B. „Zeile hinzufügen“) ebenfalls umbauen */
    if (window.MutationObserver && document.body) {
      new MutationObserver(function (liste) {
        liste.forEach(function (m) {
          Array.prototype.forEach.call(m.addedNodes, function (n) {
            if (n.nodeType === 1) { if (n.tagName === 'SELECT') auswahlAutomatisch(n.parentNode); else auswahlAutomatisch(n); }
          });
        });
      }).observe(document.body, { childList: true, subtree: true });
    }
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
