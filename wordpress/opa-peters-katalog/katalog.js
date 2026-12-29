/* Schnellauswahl, Personenfilter und Wunschtermin. Abholtage kommen fertig vom Server (Warenkorb-Plugin). Ohne JavaScript führen alle Knöpfe zur Produktseite. */
(function () {
    'use strict';
    var euro = function (cent) { return (cent / 100).toLocaleString('de-DE', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + ' €'; };
    var personen = function (g) { return g.von ? (g.von === g.bis ? g.von : g.von + '–' + g.bis) + (g.bis === 1 ? ' Person' : ' Personen') : ''; };

    var kurz = function (t) { return new Date(t + 'T12:00:00Z').toLocaleDateString('de-DE', { weekday: 'short', day: '2-digit', month: '2-digit', year: 'numeric', timeZone: 'UTC' }).replace(' ', '\u00a0'); };

    function einrichten(wurzel) {
        var q = function (s) { return wurzel.querySelector(s); };
        var dialog = q('dialog'), status = q('[data-opkat-status]'), feld = q('[data-opkat-personen]'), zurueck = q('[data-opkat-zurueck]');
        var menge = q('[data-opkat-menge]'), kaufen = q('[data-opkat-kaufen]'), fehler = q('[data-opkat-fehler]');
        var kacheln = Array.prototype.map.call(wurzel.querySelectorAll('[data-opkat-produkt]'), function (k) { return { el: k, p: JSON.parse(k.dataset.opkatProdukt) }; });
        var produkt = null, groesse = null, laeuft = false, ausloeser = null;
        var termin = null, tagfeld = q('[data-opkat-tag]'), abfrage = 0;                       // termin: Antwort des Servers oder null
        var passt = function (g, n) { return g.von > 0 && n >= g.von && n <= g.bis; };

        function filtern(meldung) {
            var n = feld ? parseInt(feld.value, 10) || 0 : 0, wunsch = termin ? termin.wunsch : '', treffer = 0;
            kacheln.forEach(function (k) {
                var passend = n > 0 ? k.p.groessen.filter(function (g) { return passt(g, n); }) : [];
                var text = k.el.querySelector('[data-opkat-passt]'), frueh = k.el.querySelector('[data-opkat-frueh]');
                var tag = termin && !wunsch ? termin.frueh[k.p.id] : undefined;
                k.el.hidden = (n > 0 && !passend.length) || (wunsch !== '' && termin.frei.indexOf(k.p.id) < 0);
                text.hidden = !passend.length;
                text.textContent = passend.length ? 'Passt für ' + n + ': ' + passend.map(function (g) { return g.name || k.p.name; }).join(', ') : '';
                frueh.hidden = tag === undefined || !k.el.querySelector('.opkat-knopf');
                frueh.textContent = frueh.hidden ? '' : tag ? 'Frühestens abholbar: ' + kurz(tag) : 'Zurzeit kein freier Abholtag';
                if (!k.el.hidden) { treffer++; }
            });
            if (zurueck) { zurueck.hidden = !n; }
            var t = '';
            if (wunsch) {
                t = treffer ? treffer + (treffer === 1 ? ' Produkt' : ' Produkte') + ' am ' + kurz(wunsch) + ' abholbar' + (n ? ' und mit passender Größe' : '') + '.' + (treffer < kacheln.length ? ' Die übrigen sind ausgeblendet.' : '')
                    : 'Am ' + kurz(wunsch) + ' ist hier nichts ' + (n ? 'Passendes ' : '') + 'abholbar. Wähle einen anderen Tag oder lösche den Wunschtermin.';
            } else if (n) {
                t = treffer ? treffer + (treffer === 1 ? ' Produkt' : ' Produkte') + ' mit passender Größe. Du kannst den Filter jederzeit zurücksetzen.'
                    : 'Für diese Personenzahl gibt es keine einzelne passende Größe. Setze den Filter zurück, um alle Produkte zu sehen.';
            }
            status.textContent = (typeof meldung === 'string' && meldung ? meldung + ' ' : '') + t;
        }

        // Der Wunschtermin gehört zum Besucher, die Seite kann aus dem Zwischenspeicher kommen: deshalb immer einzeln abfragen
        function terminHolen(neu) {
            if (!wurzel.dataset.termin) { return; }
            var nummer = ++abfrage, daten = new URLSearchParams();
            if (wurzel.dataset.aktion) { daten.set('aktion', wurzel.dataset.aktion); }
            if (neu !== undefined) { daten.set('setzen', '1'); daten.set('tag', neu); }
            fetch(wurzel.dataset.termin, { method: 'POST', body: daten, credentials: 'same-origin', headers: { 'X-OPW': '1' } }).then(function (a) {
                if (!a.ok) { throw new Error(); }
                return a.json();
            }).then(function (a) {
                if (nummer !== abfrage || !a || typeof a.wunsch !== 'string') { return; }
                termin = a;
                if (tagfeld) {
                    tagfeld.min = a.von; tagfeld.max = a.bis;
                    if (neu !== undefined || document.activeElement !== tagfeld) { tagfeld.value = a.wunsch; }
                    q('[data-opkat-tag-weg]').hidden = !a.wunsch;
                    q('[data-opkat-termin]').hidden = false;
                }
                var gekauft = neu === undefined && status.querySelector('a') ? Array.prototype.slice.call(status.childNodes) : null;
                filtern(a.meldung);
                if (gekauft) { status.replaceChildren.apply(status, gekauft); }              // die Kaufmeldung nicht überschreiben
                if (neu !== undefined) { document.dispatchEvent(new CustomEvent('opk:termin', { detail: wurzel })); }
            }).catch(function () {
                if (nummer !== abfrage || neu === undefined) { return; }                    // ohne Antwort bleibt die Übersicht wie ohne Wunschtermin
                tagfeld.value = termin ? termin.wunsch : '';
                status.textContent = 'Die Verbindung wurde unterbrochen. Der Wunschtermin wurde nicht geändert.';
            });
        }

        function anzeigen() {
            var n = parseInt(menge.value, 10), gueltig = groesse && n >= groesse.min && n <= groesse.max && String(n) === menge.value;
            kaufen.disabled = laeuft || !gueltig;
            kaufen.textContent = laeuft ? 'Einen Moment …' : !groesse ? 'Bitte Größe wählen' : 'In den Warenkorb' + (gueltig ? ' · ' + euro(groesse.cent * n) : '');
        }

        function oeffnen(k) {
            produkt = k.p;
            ausloeser = document.activeElement;
            var da = produkt.groessen.filter(function (g) { return g.da; }), gruppe = q('[data-opkat-groessen]'), kasten = gruppe.querySelector('div');
            var wunsch = feld ? parseInt(feld.value, 10) || 0 : 0, vorschlag = da.filter(function (g) { return passt(g, wunsch); });
            groesse = da.length === 1 ? da[0] : null;                                  // Größe nie ungefragt festlegen
            q('[data-opkat-name]').textContent = produkt.name;
            q('[data-opkat-details]').href = produkt.link;
            var bild = k.el.querySelector('.opkat-bild img');
            q('[data-opkat-bild]').replaceChildren.apply(q('[data-opkat-bild]'), bild ? [bild.cloneNode()] : []);
            gruppe.hidden = produkt.groessen.length === 1 && !produkt.groessen[0].name;
            q('[data-opkat-hinweis]').hidden = !produkt.groessen.some(function (g) { return g.von; });
            kasten.replaceChildren.apply(kasten, produkt.groessen.map(function (g) {
                var l = document.createElement('label'), i = document.createElement('input');
                i.type = 'radio'; i.name = 'opkat-groesse'; i.value = g.id; i.disabled = !g.da; i.checked = g === groesse;
                i.addEventListener('change', function () { groesse = g; grenzen(); });
                l.appendChild(i);
                [['strong', g.name], ['span', personen(g)], ['b', euro(g.cent)], ['em', !g.da ? 'nicht verfügbar' : vorschlag.indexOf(g) >= 0 ? 'passt für ' + wunsch : '']].forEach(function (t) {
                    if (t[1]) { var e = document.createElement(t[0]); e.textContent = t[1]; l.appendChild(e); }
                });
                return l;
            }));
            if (termin) {
                var tag = termin.wunsch || termin.frueh[produkt.id];
                q('[data-opkat-terminsatz]').textContent = termin.wunsch ? 'Abholung am ' + kurz(tag) + ', änderbar im Warenkorb.' : (tag ? 'Frühestens abholbar: ' + kurz(tag) + '. ' : '') + 'Den Abholtag wählst du im Warenkorb.';
            }
            menge.value = '1';
            fehler.textContent = '';
            grenzen();
            dialog.showModal();
            document.documentElement.classList.add('opkat-offen');
            q('[data-opkat-name]').focus();
        }

        function grenzen() {
            if (groesse) {
                menge.min = groesse.min; menge.max = groesse.max;
                if (parseInt(menge.value, 10) < groesse.min) { menge.value = groesse.min; }
            }
            anzeigen();
        }

        function absenden(e) {
            e.preventDefault();
            anzeigen();
            if (laeuft || kaufen.disabled) { return; }
            var gekauft = groesse, name = produkt.name, daten = new URLSearchParams({ produkt: groesse.id, menge: menge.value });
            if (wurzel.dataset.aktion) { daten.set('aktion', wurzel.dataset.aktion); }
            laeuft = true; fehler.textContent = ''; anzeigen();
            fetch(wurzel.dataset.ziel, { method: 'POST', body: daten, credentials: 'same-origin' }).then(function (a) {
                if (!a.ok) { throw new Error(); }
                return a.json();
            }).then(function (a) {
                if (a.fehler) { fehler.textContent = a.fehler.join(' '); return; }
                if (!a.fragments) { throw new Error(); }
                dialog.close();
                status.textContent = '';
                var link = document.createElement('a');
                link.href = wurzel.dataset.korb; link.textContent = 'Zum Warenkorb';
                status.append(daten.get('menge') + ' × ' + name + (gekauft.name ? ' (' + gekauft.name + ')' : '') + ' liegt im Warenkorb. ', link);
                if (window.jQuery) { window.jQuery(document.body).trigger('added_to_cart', [a.fragments, a.cart_hash, window.jQuery()]); }
                document.dispatchEvent(new CustomEvent('opk:hinzugefuegt', { detail: { produkt: gekauft.id } }));
            }).catch(function () {
                fehler.textContent = 'Die Verbindung wurde unterbrochen. Bitte sieh im Warenkorb nach, bevor du es noch einmal versuchst.';
            }).then(function () { laeuft = false; anzeigen(); });
        }

        kacheln.forEach(function (k) {
            var knopf = k.el.querySelector('[data-opkat-waehlen]');
            if (!knopf || !dialog.showModal) { return; }
            knopf.setAttribute('role', 'button');
            knopf.setAttribute('aria-haspopup', 'dialog');
            knopf.addEventListener('click', function (e) { if (e.ctrlKey || e.metaKey || e.shiftKey) { return; } e.preventDefault(); oeffnen(k); });
            knopf.addEventListener('keydown', function (e) { if (e.key === ' ') { e.preventDefault(); oeffnen(k); } });
        });
        dialog.addEventListener('close', function () { document.documentElement.classList.remove('opkat-offen'); if (ausloeser) { ausloeser.focus(); } });
        dialog.addEventListener('click', function (e) { if (e.target === dialog) { dialog.close(); } });
        q('[data-opkat-zu]').addEventListener('click', function () { dialog.close(); });
        q('[data-opkat-formular]').addEventListener('submit', absenden);
        menge.addEventListener('input', anzeigen);
        wurzel.querySelectorAll('[data-opkat-schritt]').forEach(function (b) {
            b.addEventListener('click', function () {
                var min = groesse ? groesse.min : 1, max = groesse ? groesse.max : 999;
                menge.value = Math.min(max, Math.max(min, (parseInt(menge.value, 10) || min) + parseInt(b.dataset.opkatSchritt, 10)));
                anzeigen();
            });
        });
        if (feld) {
            q('[data-opkat-personenfeld]').hidden = false;
            feld.addEventListener('input', function () { filtern(); });
            zurueck.addEventListener('click', function () { feld.value = ''; filtern(); feld.focus(); });
        }
        if (tagfeld) {
            var warten = 0;
            var setzen = function () { clearTimeout(warten); if (termin && tagfeld.value !== termin.wunsch) { terminHolen(tagfeld.value); } };
            tagfeld.addEventListener('change', function () {                                // beim Tippen entstehen Zwischenwerte wie 0002: erst eine Pause abwarten
                clearTimeout(warten);
                if (tagfeld.value >= tagfeld.min && tagfeld.value <= tagfeld.max) { warten = setTimeout(setzen, 500); }
            });
            tagfeld.addEventListener('blur', function () {
                if (tagfeld.validity.badInput) { return; }
                if (tagfeld.value && (tagfeld.value < tagfeld.min || tagfeld.value > tagfeld.max)) {
                    tagfeld.value = termin.wunsch;
                    filtern('Bitte wähle einen Tag zwischen ' + kurz(tagfeld.min) + ' und ' + kurz(tagfeld.max) + '.');
                } else { setzen(); }
            });
            q('[data-opkat-tag-weg]').addEventListener('click', function () { clearTimeout(warten); terminHolen(''); tagfeld.focus(); });
        }
        if (wurzel.dataset.termin) {
            terminHolen();
            document.addEventListener('opk:termin', function (e) { if (e.detail !== wurzel) { terminHolen(); } });
            document.addEventListener('opw:geaendert', function () { terminHolen(); });
            window.addEventListener('pageshow', function (e) { if (e.persisted) { terminHolen(); } });
        }
    }

    // Produktseite: nur der Satz zum Abholtag kommt je Besucher vom Server
    function info(wurzel) {
        var id = wurzel.dataset.opkatInfo, zeile = wurzel.querySelector('[data-opkat-info-tag]');
        var holen = function () {
            fetch(wurzel.dataset.termin, { method: 'POST', credentials: 'same-origin', headers: { 'X-OPW': '1' } }).then(function (a) {
                if (!a.ok) { throw new Error(); }
                return a.json();
            }).then(function (a) {
                var tag = a.frueh[id];
                if (tag === undefined) { zeile.textContent = ''; return; }
                zeile.textContent = !tag ? 'Zurzeit kein freier Abholtag' : a.wunsch && a.frei.indexOf(+id) >= 0 ? 'An deinem Wunschtermin ' + kurz(a.wunsch) + ' abholbar'
                    : (a.wunsch ? 'An deinem Wunschtermin ' + kurz(a.wunsch) + ' nicht abholbar. ' : '') + 'Frühestens abholbar: ' + kurz(tag);
            }).catch(function () { zeile.textContent = ''; });
        };
        holen();
        document.addEventListener('opw:geaendert', holen);
        window.addEventListener('pageshow', function (e) { if (e.persisted) { holen(); } });
    }

    // Seiten können im Zwischenspeicher liegen: abgelaufene Aktionen trotzdem ausblenden
    function abgelaufen() { document.querySelectorAll('[data-opkat-ende]').forEach(function (e) { if (Date.now() / 1000 >= +e.dataset.opkatEnde) { e.hidden = true; } }); }

    function start() { abgelaufen(); setInterval(abgelaufen, 30000); document.querySelectorAll('[data-opk]').forEach(einrichten); document.querySelectorAll('[data-opkat-info]').forEach(info); }
    if (document.readyState === 'loading') { document.addEventListener('DOMContentLoaded', start); } else { start(); }
})();
