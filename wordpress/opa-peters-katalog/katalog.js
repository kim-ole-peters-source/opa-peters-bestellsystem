/* Schnellauswahl und Personenfilter. Ohne JavaScript führen alle Knöpfe zur Produktseite. */
(function () {
    'use strict';
    var euro = function (cent) { return (cent / 100).toLocaleString('de-DE', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + ' €'; };
    var personen = function (g) { return g.von ? (g.von === g.bis ? g.von : g.von + '–' + g.bis) + (g.bis === 1 ? ' Person' : ' Personen') : ''; };

    function einrichten(wurzel) {
        var q = function (s) { return wurzel.querySelector(s); };
        var dialog = q('dialog'), status = q('[data-opk-status]'), feld = q('[data-opk-personen]'), zurueck = q('[data-opk-zurueck]');
        var menge = q('[data-opk-menge]'), kaufen = q('[data-opk-kaufen]'), fehler = q('[data-opk-fehler]');
        var kacheln = Array.prototype.map.call(wurzel.querySelectorAll('[data-opk-produkt]'), function (k) { return { el: k, p: JSON.parse(k.dataset.opkProdukt) }; });
        var produkt = null, groesse = null, laeuft = false, ausloeser = null;
        var passt = function (g, n) { return g.von > 0 && n >= g.von && n <= g.bis; };

        function filtern() {
            var n = parseInt(feld.value, 10) || 0, treffer = 0;
            kacheln.forEach(function (k) {
                var passend = n > 0 ? k.p.groessen.filter(function (g) { return passt(g, n); }) : [];
                var text = k.el.querySelector('[data-opk-passt]');
                k.el.hidden = n > 0 && !passend.length;
                text.hidden = !passend.length;
                text.textContent = passend.length ? 'Passt für ' + n + ': ' + passend.map(function (g) { return g.name || k.p.name; }).join(', ') : '';
                if (passend.length) { treffer++; }
            });
            zurueck.hidden = !n;
            status.textContent = !n ? '' : treffer ? treffer + (treffer === 1 ? ' Produkt' : ' Produkte') + ' mit passender Größe. Du kannst den Filter jederzeit zurücksetzen.'
                : 'Für diese Personenzahl gibt es keine einzelne passende Größe. Setze den Filter zurück, um alle Produkte zu sehen.';
        }

        function anzeigen() {
            var n = parseInt(menge.value, 10), gueltig = groesse && n >= groesse.min && n <= groesse.max && String(n) === menge.value;
            kaufen.disabled = laeuft || !gueltig;
            kaufen.textContent = laeuft ? 'Einen Moment …' : !groesse ? 'Bitte Größe wählen' : 'In den Warenkorb' + (gueltig ? ' · ' + euro(groesse.cent * n) : '');
        }

        function oeffnen(k) {
            produkt = k.p;
            ausloeser = document.activeElement;
            var da = produkt.groessen.filter(function (g) { return g.da; }), gruppe = q('[data-opk-groessen]'), kasten = gruppe.querySelector('div');
            var wunsch = feld ? parseInt(feld.value, 10) || 0 : 0, vorschlag = da.filter(function (g) { return passt(g, wunsch); });
            groesse = da.length === 1 ? da[0] : null;                                  // Größe nie ungefragt festlegen
            q('[data-opk-name]').textContent = produkt.name;
            q('[data-opk-details]').href = produkt.link;
            var bild = k.el.querySelector('.opk-bild img');
            q('[data-opk-bild]').replaceChildren.apply(q('[data-opk-bild]'), bild ? [bild.cloneNode()] : []);
            gruppe.hidden = produkt.groessen.length === 1 && !produkt.groessen[0].name;
            q('[data-opk-hinweis]').hidden = !produkt.groessen.some(function (g) { return g.von; });
            kasten.replaceChildren.apply(kasten, produkt.groessen.map(function (g) {
                var l = document.createElement('label'), i = document.createElement('input');
                i.type = 'radio'; i.name = 'opk-groesse'; i.value = g.id; i.disabled = !g.da; i.checked = g === groesse;
                i.addEventListener('change', function () { groesse = g; grenzen(); });
                l.appendChild(i);
                [['strong', g.name], ['span', personen(g)], ['b', euro(g.cent)], ['em', !g.da ? 'nicht verfügbar' : vorschlag.indexOf(g) >= 0 ? 'passt für ' + wunsch : '']].forEach(function (t) {
                    if (t[1]) { var e = document.createElement(t[0]); e.textContent = t[1]; l.appendChild(e); }
                });
                return l;
            }));
            menge.value = '1';
            fehler.textContent = '';
            grenzen();
            dialog.showModal();
            document.documentElement.classList.add('opk-offen');
            q('[data-opk-name]').focus();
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
            var knopf = k.el.querySelector('[data-opk-waehlen]');
            if (!knopf || !dialog.showModal) { return; }
            knopf.setAttribute('role', 'button');
            knopf.setAttribute('aria-haspopup', 'dialog');
            knopf.addEventListener('click', function (e) { if (e.ctrlKey || e.metaKey || e.shiftKey) { return; } e.preventDefault(); oeffnen(k); });
            knopf.addEventListener('keydown', function (e) { if (e.key === ' ') { e.preventDefault(); oeffnen(k); } });
        });
        dialog.addEventListener('close', function () { document.documentElement.classList.remove('opk-offen'); if (ausloeser) { ausloeser.focus(); } });
        dialog.addEventListener('click', function (e) { if (e.target === dialog) { dialog.close(); } });
        q('[data-opk-zu]').addEventListener('click', function () { dialog.close(); });
        q('[data-opk-formular]').addEventListener('submit', absenden);
        menge.addEventListener('input', anzeigen);
        wurzel.querySelectorAll('[data-opk-schritt]').forEach(function (b) {
            b.addEventListener('click', function () {
                var min = groesse ? groesse.min : 1, max = groesse ? groesse.max : 999;
                menge.value = Math.min(max, Math.max(min, (parseInt(menge.value, 10) || min) + parseInt(b.dataset.opkSchritt, 10)));
                anzeigen();
            });
        });
        if (feld) {
            q('.opk-filter').hidden = false;
            feld.addEventListener('input', filtern);
            zurueck.addEventListener('click', function () { feld.value = ''; filtern(); feld.focus(); });
        }
    }

    // Seiten können im Zwischenspeicher liegen: abgelaufene Aktionen trotzdem ausblenden
    function abgelaufen() { document.querySelectorAll('[data-opk-ende]').forEach(function (e) { if (Date.now() / 1000 >= +e.dataset.opkEnde) { e.hidden = true; } }); }

    function start() { abgelaufen(); setInterval(abgelaufen, 30000); document.querySelectorAll('[data-opk]').forEach(einrichten); }
    if (document.readyState === 'loading') { document.addEventListener('DOMContentLoaded', start); } else { start(); }
})();
