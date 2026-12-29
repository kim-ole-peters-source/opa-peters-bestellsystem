/* Schnellauswahl und früheste Abholtage. Sie kommen fertig vom Server (Warenkorb-Plugin). Ohne JavaScript führen alle Knöpfe zur Produktseite. */
(function () {
    'use strict';
    var euro = function (cent) { return (cent / 100).toLocaleString('de-DE', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + ' €'; };
    var personen = function (g) { return g.von ? (g.von === g.bis ? g.von : g.von + '–' + g.bis) + (g.bis === 1 ? ' Person' : ' Personen') : ''; };

    var kurz = function (t) { return new Date(t + 'T12:00:00Z').toLocaleDateString('de-DE', { weekday: 'short', day: '2-digit', month: '2-digit', year: 'numeric', timeZone: 'UTC' }).replace(' ', '\u00a0'); };

    function einrichten(wurzel) {
        var q = function (s) { return wurzel.querySelector(s); };
        var dialog = q('dialog'), status = q('[data-opkat-status]');
        var menge = q('[data-opkat-menge]'), kaufen = q('[data-opkat-kaufen]'), fehler = q('[data-opkat-fehler]');
        var kacheln = Array.prototype.map.call(wurzel.querySelectorAll('[data-opkat-produkt]'), function (k) { return { el: k, p: JSON.parse(k.dataset.opkatProdukt) }; });
        var produkt = null, groesse = null, laeuft = false, ausloeser = null;
        var termin = null, abfrage = 0;                                                        // termin: früheste Abholtage vom Server oder null

        // Die früheste Abholung hängt von der Belegung ab, die Seite kann aus dem Zwischenspeicher kommen: deshalb immer einzeln abfragen
        function terminHolen() {
            var nummer = ++abfrage, daten = new URLSearchParams();
            if (wurzel.dataset.aktion) { daten.set('aktion', wurzel.dataset.aktion); }
            fetch(wurzel.dataset.termin, { method: 'POST', body: daten, credentials: 'same-origin', headers: { 'X-OPW': '1' } }).then(function (a) {
                if (!a.ok) { throw new Error(); }
                return a.json();
            }).then(function (a) {
                if (nummer !== abfrage || !a || !a.frueh) { return; }
                termin = a;
                kacheln.forEach(function (k) {
                    var frueh = k.el.querySelector('[data-opkat-frueh]'), tag = termin.frueh[k.p.id];
                    frueh.hidden = tag === undefined || !k.el.querySelector('.opkat-knopf');
                    frueh.textContent = frueh.hidden ? '' : tag ? 'Frühestens abholbar: ' + kurz(tag) : 'Zurzeit kein freier Abholtag';
                });
            }).catch(function () {});                                                          // ohne Antwort bleibt die Übersicht ohne diese Angabe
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
                [['strong', g.name], ['span', personen(g)], ['b', euro(g.cent)], ['em', g.da ? '' : 'nicht verfügbar']].forEach(function (t) {
                    if (t[1]) { var e = document.createElement(t[0]); e.textContent = t[1]; l.appendChild(e); }
                });
                return l;
            }));
            if (termin) {
                var tag = termin.frueh[produkt.id];
                q('[data-opkat-terminsatz]').textContent = (tag ? 'Frühestens abholbar: ' + kurz(tag) + '. ' : '') + 'Den Abholtag wählst du im Warenkorb.';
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
        if (wurzel.dataset.termin) {
            terminHolen();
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
                zeile.textContent = !tag ? 'Zurzeit kein freier Abholtag' : 'Frühestens abholbar: ' + kurz(tag);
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
