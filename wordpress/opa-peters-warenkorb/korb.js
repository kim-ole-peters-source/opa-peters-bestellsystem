/* Seitlicher Warenkorb. Alle Preise, Tage und Grenzen kommen fertig vom Server; hier wird nichts berechnet. */
(function () {
    'use strict';
    var d = document.querySelector('[data-opw]');
    if (!d || !d.showModal) { return; }                                                    // sonst bleibt die normale Warenkorbseite
    var q = function (s) { return d.querySelector(s); };
    var inhalt = q('[data-opw-inhalt]'), fuss = q('[data-opw-fuss]'), meldung = q('[data-opw-meldung]');
    var stand = null, laeuft = false, geaendert = false, kalender = null;                  // kalender: {key, monat, daten}

    function el(name, werte, kinder) {
        var e = document.createElement(name);
        Object.keys(werte || {}).forEach(function (k) {
            if (k === 'text') { e.textContent = werte[k]; } else if (k === 'klick') { e.addEventListener('click', werte[k]); }
            else if (werte[k] === true) { e.setAttribute(k, ''); } else if (werte[k] !== false && werte[k] !== '') { e.setAttribute(k, werte[k]); }
        });
        (kinder || []).forEach(function (k) { if (k) { e.appendChild(k); } });
        return e;
    }

    function rufen(was, daten) {
        return fetch(d.dataset.ajax.replace('%%endpoint%%', 'opw_' + was), { method: 'POST', credentials: 'same-origin', headers: { 'X-OPW': '1' }, body: new URLSearchParams(daten || {}) })
            .then(function (a) { if (!a.ok) { throw new Error(); } return a.json(); });
    }

    function aendern(was, daten) {
        if (laeuft) { return; }
        laeuft = true; geaendert = true;
        d.setAttribute('aria-busy', 'true');
        rufen(was, daten).then(function (s) { kalender = null; zeigen(s); }).catch(function () {
            meldung.textContent = 'Die Verbindung wurde unterbrochen. Bitte versuche es noch einmal.';
        }).then(function () { laeuft = false; d.removeAttribute('aria-busy'); });
    }

    function zeigen(s) {
        var fokus = document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.fokus : null;
        stand = s;
        meldung.textContent = s.meldung || '';
        q('[data-opw-kurz]').textContent = s.anzahl ? s.anzahl + ' Artikel' + (s.tage.length ? ' · Abholung ' + s.tage.join(' und ') : '') : '';
        document.querySelectorAll('[data-opw-anzahl], .op-korb-zahl, .op-korb .count').forEach(function (e) { e.textContent = s.anzahl; });
        inhalt.replaceChildren();
        fuss.replaceChildren();
        if (!s.zeilen.length) { inhalt.appendChild(el('p', { text: 'Dein Warenkorb ist noch leer.' })); fuss.appendChild(el('button', { type: 'button', class: 'opw-neben', text: 'Weiter einkaufen', klick: zu })); return; }
        inhalt.appendChild(el('div', { class: 'opw-termin' }, [
            el('strong', { text: s.wunschtag || s.tage.length ? 'Abholtag' : 'Wann möchtest du abholen?' }),
            el('button', { type: 'button', class: 'opw-tagknopf', 'data-fokus': 'tag', text: s.tage.length === 1 ? s.tage[0] + ' ändern' : s.tage.length ? 'Gemeinsamen Tag wählen' : 'Abholtag wählen', klick: function () { kalenderHolen('', ''); } })
        ]));
        if (kalender && !kalender.key) { inhalt.appendChild(kalenderBauen()); }
        s.zeilen.forEach(function (z, i) { inhalt.appendChild(zeile(z, i)); });
        if (s.hinweis) { fuss.appendChild(el('p', { class: 'opw-gruen', text: s.hinweis })); }
        if (s.rabatt) { fuss.appendChild(el('p', { class: 'opw-summe opw-gruen' }, [el('span', { text: 'Mengenrabatt' }), el('span', { text: s.rabatt })])); }
        fuss.appendChild(el('p', { class: 'opw-summe opw-gesamt' }, [el('span', { text: 'Gesamtsumme' }), el('span', { text: s.summe })]));
        if (s.bereit) { fuss.appendChild(d.dataset.istKasse === '1' ? el('button', { type: 'button', class: 'opw-knopf', text: 'Zurück zur Kasse', klick: zu }) : el('a', { class: 'opw-knopf', href: d.dataset.kasse, text: 'Weiter zur Kasse' })); }
        else { fuss.appendChild(el('button', { type: 'button', class: 'opw-knopf', disabled: true, text: s.tage.length ? 'Bitte die markierten Positionen prüfen' : 'Bitte zuerst einen Abholtag wählen' })); }
        fuss.appendChild(el('p', { class: 'opw-klein', text: 'Abholung in Schwarzenbek · Zahlung bei Abholung' }));
        if (d.open) { var f = fokus && d.querySelector('[data-fokus="' + fokus + '"]:not(:disabled)'); (f || q('#opw-titel')).focus({ preventScroll: true }); }
    }

    function zeile(z, i) {
        var menge = function (n) { return function () { aendern('aendern', { key: z.key, menge: n }); }; };
        var groesse = null;
        if (z.varianten.length > 1) {
            groesse = el('select', { 'aria-label': 'Größe von ' + z.name, 'data-fokus': 'groesse' + i }, z.varianten.map(function (v) { return el('option', { value: v.id, selected: v.id === z.variante, text: v.name + ' · ' + v.preis }); }));
            groesse.addEventListener('change', function () { aendern('aendern', { key: z.key, variante: groesse.value }); });
        } else if (z.varianten.length) { groesse = el('span', { class: 'opw-klein', text: z.varianten[0].name }); }
        return el('article', { class: 'opw-zeile' + (z.fehler ? ' opw-problem' : '') }, [
            z.bild ? el('img', { src: z.bild, alt: '', width: 80, height: 80 }) : el('span', { class: 'opw-ohnebild' }),
            el('div', { class: 'opw-mitte' }, [
                el('h3', {}, [el('a', { href: z.link, text: z.name })]), groesse, z.aktion ? el('p', { class: 'opw-klein opw-gruen', text: 'Aktion: ' + z.aktion }) : null,
                z.tag_text && (stand.mehrere || z.fehler) ? el('p', { class: 'opw-klein', text: 'Abholung ' + z.tag_text }) : null,
                z.fehler ? el('p', { class: 'opw-grund', text: z.fehler }) : null,
                z.naechster ? el('button', { type: 'button', class: 'opw-neben', text: 'Auf ' + z.naechster_text + ' verschieben', klick: function () { aendern('termin', { key: z.key, tag: z.naechster }); } }) : null,
                stand.mehrere ? el('button', { type: 'button', class: 'opw-neben', 'data-fokus': 'einzel' + i, 'aria-label': 'Anderer Abholtag für ' + z.name, text: 'Anderer Abholtag', klick: function () { kalenderHolen(z.key, z.tag.slice(0, 7)); } }) : null,
                kalender && kalender.key === z.key ? kalenderBauen() : null,
                el('div', { class: 'opw-menge' }, [
                    el('button', { type: 'button', 'data-fokus': 'minus' + i, 'aria-label': 'Weniger ' + z.name, disabled: z.menge < 2, text: '−', klick: menge(z.menge - 1) }), el('span', { 'aria-label': 'Menge', text: z.menge }),
                    el('button', { type: 'button', 'data-fokus': 'plus' + i, 'aria-label': 'Mehr ' + z.name, disabled: z.menge >= z.max, text: '+', klick: menge(z.menge + 1) }),
                    el('button', { type: 'button', class: 'opw-neben', 'aria-label': z.name + ' entfernen', text: 'Entfernen', klick: menge(0) })])
            ]),
            el('strong', { class: 'opw-preis', text: z.preis })
        ]);
    }

    function kalenderHolen(key, monat) {
        rufen('tage', { key: key, monat: monat }).then(function (a) {
            // Ist in diesem Monat nichts frei, gleich den nächsten zeigen (höchstens einmal)
            if (!monat && !Object.keys(a.tage).some(function (t) { return !a.tage[t]; })) { kalenderHolen(key, weiter(a.monat, 1)); return; }
            kalender = { key: key, daten: a };
            zeigen(Object.assign({}, stand, { meldung: '' }));
            var k = inhalt.querySelector('.opw-kalender');
            if (k) { k.scrollIntoView({ block: 'nearest' }); k.querySelector('h4').focus({ preventScroll: true }); }
        }).catch(function () { meldung.textContent = 'Die Abholtage konnten nicht geladen werden. Bitte versuche es noch einmal.'; });
    }

    function weiter(monat, n) { var t = monat.split('-').map(Number), x = new Date(Date.UTC(t[0], t[1] - 1 + n, 1)); return x.toISOString().slice(0, 7); }

    function kalenderBauen() {
        var a = kalender.daten, key = kalender.key, heute = new Date().toISOString().slice(0, 7), tage = Object.keys(a.tage), titel = new Date(a.monat + '-01T12:00:00Z').toLocaleDateString('de-DE', { month: 'long', year: 'numeric', timeZone: 'UTC' });
        var aktuell = key ? stand.zeilen.filter(function (z) { return z.key === key; }).map(function (z) { return z.tag; })[0] : stand.wunschtag;
        var felder = ['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So'].map(function (t) { return el('span', { class: 'opw-wt', 'aria-hidden': 'true', text: t }); });
        for (var i = 1; i < a.start; i++) { felder.push(el('span')); }
        tage.forEach(function (t) {
            var lang = new Date(t + 'T12:00:00Z').toLocaleDateString('de-DE', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' });
            felder.push(el('button', { type: 'button', disabled: !!a.tage[t], title: a.tage[t], 'aria-label': lang + (a.tage[t] ? ': ' + a.tage[t] : ''), 'aria-pressed': t === aktuell ? 'true' : false, 'data-tag': t, text: +t.slice(8), klick: function () { aendern('termin', { key: key, tag: t }); } }));
        });
        return el('div', { class: 'opw-kalender' }, [
            el('div', { class: 'opw-monat' }, [
                el('button', { type: 'button', 'aria-label': 'Voriger Monat', disabled: a.monat <= heute, text: '‹', klick: function () { kalenderHolen(key, weiter(a.monat, -1)); } }), el('h4', { tabindex: '-1', text: titel }),
                el('button', { type: 'button', 'aria-label': 'Nächster Monat', text: '›', klick: function () { kalenderHolen(key, weiter(a.monat, 1)); } })]),
            el('div', { class: 'opw-tage' }, felder), el('p', { class: 'opw-klein', text: 'Durchgestrichene Tage sind nicht möglich.' })]);
    }

    function auf() {
        if (!d.open) { d.showModal(); document.documentElement.classList.add('opw-offen'); }
        meldung.textContent = '';
        rufen('stand').then(zeigen).catch(function () { meldung.textContent = 'Der Warenkorb konnte nicht geladen werden.'; });
    }
    function zu() { d.close(); }

    d.addEventListener('close', function () { document.documentElement.classList.remove('opw-offen'); kalender = null; if (geaendert) { document.dispatchEvent(new CustomEvent('opw:geaendert')); } if (geaendert && d.dataset.istKasse === '1') { location.reload(); } });
    d.addEventListener('click', function (e) { if (e.target === d) { zu(); } });
    q('[data-opw-zu]').addEventListener('click', zu);
    document.addEventListener('click', function (e) {
        var k = e.target.closest ? e.target.closest('[data-opw-oeffnen], a[href="' + d.dataset.korb + '"]') : null;
        if (!k || d.contains(k) || e.ctrlKey || e.metaKey || e.shiftKey) { return; }
        e.preventDefault(); auf();
    });
    if (window.jQuery) { window.jQuery(document.body).on('added_to_cart', auf); } else { document.addEventListener('opk:hinzugefuegt', auf); }
    document.addEventListener('op-korb-geaendert', auf);                                    // vorhandene Bausteine der Webseite, die selbst in den Warenkorb legen

    // Kaufformulare und Kauflinks (Produktseiten, Sortenauswahl, Größen auf den Kacheln): ohne Neuladen hinzufügen und den Warenkorb öffnen
    var schickt = false;
    function hinein(daten, k, sonst) {
        if (schickt) { return; }
        schickt = true;
        daten.set('opw_direkt', '1');
        if (k) { k.setAttribute('aria-busy', 'true'); k.classList.add('opw-laedt'); }
        fetch(location.pathname, { method: 'POST', body: daten, credentials: 'same-origin' }).then(function (a) { return a.json(); }).then(function (a) {
            if (a.rein) { auf(); } else { sonst(); }                                        // nicht möglich: normal abschicken, dann zeigt die Seite den Grund
        }).catch(auf).then(function () {                                                    // ohne klare Antwort nie erneut senden: der Warenkorb zeigt, was wirklich drin ist
            schickt = false;
            if (k) { k.removeAttribute('aria-busy'); k.classList.remove('opw-laedt'); }
        });
    }
    document.addEventListener('submit', function (e) {
        var f = e.target, k = e.submitter;
        if (e.defaultPrevented || d.contains(f) || !window.fetch) { return; }
        var daten = new FormData(f);
        if (k && k.name) { daten.set(k.name, k.value); }
        if (!daten.get('add-to-cart')) { return; }
        e.preventDefault();
        hinein(daten, k, function () {
            if (k && k.name) { var i = document.createElement('input'); i.type = 'hidden'; i.name = k.name; i.value = k.value; f.appendChild(i); }
            HTMLFormElement.prototype.submit.call(f);
        });
    });
    document.addEventListener('click', function (e) {
        var k = e.target.closest ? e.target.closest('a[href*="add-to-cart="]') : null;
        if (!k || e.defaultPrevented || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || k.target === '_blank' || k.origin !== location.origin || k.classList.contains('ajax_add_to_cart') || !window.fetch) { return; }
        var daten = new FormData();
        new URL(k.href).searchParams.forEach(function (wert, name) { daten.append(name, wert); });
        if (!daten.get('add-to-cart')) { return; }
        e.preventDefault();
        hinein(daten, k, function () { location.href = k.href; });
    });
    // Doch neu geladen, auch nach einer Weiterleitung: Warenkorb statt Meldung
    var gelegt = d.dataset.auf === '1';
    document.querySelectorAll('.woocommerce-message').forEach(function (m) { if (m.querySelector('a[href="' + d.dataset.korb + '"]')) { m.remove(); gelegt = true; } });
    if (gelegt) { auf(); }
})();
