/* Sammelbearbeitung: Kästchen je Zeile, „Alle auswählen“ und die Leiste am unteren Rand – ein Baustein für alle Listen.
   Zeilen tragen data-sammel="bereich:kennung", die Leiste kommt aus sammelbearbeitung.leiste(). Diese Datei ändert keine Daten,
   sie trägt nur die ausgewählten Kennungen in das Formular der Leiste ein. Muss vor bedienung.js laufen (Tabellen als Karten). */
(function () {
  'use strict';
  var bereiche = [];

  function neu(tag, klasse, text) { var e = document.createElement(tag); if (klasse) e.className = klasse; if (text) e.textContent = text; return e; }
  function sichtbar(el) { return el.getClientRects().length > 0; }

  function titel(el) {
    var t = el.querySelector('b, strong, h3, a');
    return ((t || el).textContent || 'Eintrag').trim().replace(/\s+/g, ' ').slice(0, 60);
  }

  function kaestchen(b, el) {
    var lab = neu('label', 'vw-auswahl op-sammel-wahl'), box = neu('input');
    box.type = 'checkbox'; box.value = el.getAttribute('data-sammel').slice(b.name.length + 1);
    box.autocomplete = 'off'; box.setAttribute('data-ohne-schutz', '');
    box.setAttribute('aria-label', titel(el) + ' auswählen');
    lab.appendChild(box);
    b.eintraege.push({ el: el, box: box });
    box.addEventListener('change', function () {
      /* derselbe Eintrag kann zweimal in der Liste stehen (z. B. mehrere Abholtage) */
      b.eintraege.forEach(function (e) { if (e.box.value === box.value) e.box.checked = box.checked; });
      if (box.checked) bereiche.forEach(function (x) { if (x !== b) { x.eintraege.forEach(function (e) { e.box.checked = false; }); zaehlen(x); } });
      zaehlen(b);
    });
    return lab;
  }

  function tabelle(b, t) {
    Array.prototype.forEach.call(t.rows, function (tr) {
      if (tr.closest('table') !== t || !tr.cells.length) return;
      var kopf = Array.prototype.every.call(tr.cells, function (c) { return c.tagName === 'TH'; });
      if (!tr.hasAttribute('data-sammel') && tr.cells.length === 1 && tr.cells[0].colSpan > 1) { tr.cells[0].colSpan += 1; return; }
      var zelle = neu(kopf ? 'th' : 'td', 'op-sammel-zelle no-print');
      if (kopf) zelle.appendChild(neu('span', 'op-sammel-nurvorlesen', 'Auswahl'));
      else if ((tr.getAttribute('data-sammel') || '').indexOf(b.name + ':') === 0) zelle.appendChild(kaestchen(b, tr));
      tr.insertBefore(zelle, tr.firstChild);
    });
  }

  function einzeln(b, el) {
    var huelle = neu(el.tagName === 'LI' ? 'li' : 'div', 'op-sammel-zeile');
    el.parentNode.insertBefore(huelle, el);
    huelle.appendChild(kaestchen(b, el));
    huelle.appendChild(el);
  }

  function gemeinsam(els) {
    var k = els[0].parentElement;
    while (k && !els.every(function (e) { return k.contains(e); })) k = k.parentElement;
    return k;
  }

  function alleZeile(b, els) {
    var k = gemeinsam(els), t = k.closest('table'), vor;
    if (t) vor = t.closest('.vw-tabelle-wrap, .vw-tabelle-rollt, .vw-tabelle-hülle') || t;
    else { vor = els[0]; while (vor.parentElement !== k) vor = vor.parentElement; }
    var lab = neu('label', 'op-sammel-alle no-print');
    if (vor.tagName === 'LI') { vor = vor.parentElement; }
    b.alle = neu('input'); b.alle.type = 'checkbox'; b.alle.autocomplete = 'off'; b.alle.setAttribute('data-ohne-schutz', '');
    b.alleText = neu('span');
    lab.appendChild(b.alle); lab.appendChild(b.alleText);
    vor.parentNode.insertBefore(lab, vor);
    b.alle.addEventListener('change', function () {
      var an = b.alle.checked;
      b.eintraege.forEach(function (e) { if (!an || sichtbar(e.box)) e.box.checked = an; });
      if (an) bereiche.forEach(function (x) { if (x !== b) { x.eintraege.forEach(function (e) { e.box.checked = false; }); zaehlen(x); } });
      zaehlen(b);
    });
  }

  function gewaehlt(b) {
    var w = [];
    b.eintraege.forEach(function (e) { if (e.box.checked && w.indexOf(e.box.value) < 0) w.push(e.box.value); });
    return w;
  }
  function menge(b, n) { return n + ' ' + (n === 1 ? b.ein : b.mehr); }

  function zaehlen(b) {
    var w = gewaehlt(b), alle = {}, zu = 0;
    b.eintraege.forEach(function (e) {
      var ziel = e.el.tagName === 'TR' ? e.el : e.el.parentElement;
      ziel.classList.toggle('ist-gewaehlt', e.box.checked);
      if (sichtbar(e.box)) alle[e.box.value] = 1;
    });
    zu = Object.keys(alle).length;
    b.leiste.hidden = w.length === 0;
    b.zahl.textContent = menge(b, w.length) + ' ausgewählt';
    if (b.titel) b.titel.textContent = menge(b, w.length) + ' bearbeiten';
    if (b.alleText) b.alleText.textContent = 'Alle auswählen (' + zu + ')';
    if (b.alle) { b.alle.checked = zu > 0 && w.length >= zu; b.alle.indeterminate = w.length > 0 && w.length < zu; }
    document.documentElement.classList.toggle('vw-hat-auswahl', bereiche.some(function (x) { return !x.leiste.hidden; }));
  }

  function einrichten(huelle) {
    var b = { name: huelle.getAttribute('data-sammel-bereich'), ein: huelle.getAttribute('data-ein'), mehr: huelle.getAttribute('data-mehr'),
              hoechstens: parseInt(huelle.getAttribute('data-hoechstens'), 10) || 500, eintraege: [], huelle: huelle,
              leiste: huelle.querySelector('.op-sammel-leiste'), zahl: huelle.querySelector('[data-sammel-zahl]'), titel: huelle.querySelector('[data-sammel-titel]') };
    var els = Array.prototype.slice.call(document.querySelectorAll('[data-sammel^="' + b.name + ':"]'));
    if (!els.length) return;
    var fertig = [];
    alleZeile(b, els);
    els.forEach(function (el) {
      if (el.tagName !== 'TR') return einzeln(b, el);
      var t = el.closest('table');
      if (fertig.indexOf(t) < 0) { fertig.push(t); tabelle(b, t); }
    });
    var dialog = huelle.querySelector('dialog'), mehr = huelle.querySelector('[data-sammel-mehr]');
    if (mehr) mehr.addEventListener('click', function () { if (dialog.showModal) dialog.showModal(); else dialog.setAttribute('open', ''); });
    if (dialog) dialog.addEventListener('click', function (e) { if (e.target === dialog || e.target.closest('[data-sammel-zu]')) dialog.close ? dialog.close() : dialog.removeAttribute('open'); });
    huelle.querySelector('[data-sammel-auf]').addEventListener('click', function () { b.eintraege.forEach(function (e) { e.box.checked = false; }); zaehlen(b); });
    huelle.addEventListener('submit', function (e) {
      var f = e.target, w = gewaehlt(b), frage = f.getAttribute('data-sammel-frage');
      if (w.length > b.hoechstens) { e.preventDefault(); window.alert('Bitte höchstens ' + b.hoechstens + ' Einträge auf einmal auswählen.'); return; }
      if (!w.length || (frage && !window.confirm(frage.replace('{n}', menge(b, w.length))))) { e.preventDefault(); return; }
      f.querySelectorAll('input[data-sammel-wert]').forEach(function (x) { x.remove(); });
      w.forEach(function (x) { var i = neu('input'); i.type = 'hidden'; i.name = 'id'; i.value = x; i.setAttribute('data-sammel-wert', ''); f.appendChild(i); });
    });
    /* Suchfelder und Filter auf der Seite blenden Zeilen aus: Ausgeblendetes darf nicht unbemerkt mitbearbeitet werden */
    var warte = 0;
    function nachFilter() {
      clearTimeout(warte);
      warte = setTimeout(function () { b.eintraege.forEach(function (e) { if (e.box.checked && !sichtbar(e.box) && !zugeklappt(e.el)) e.box.checked = false; }); zaehlen(b); }, 250);
    }
    document.addEventListener('input', function (e) { if (!huelle.contains(e.target)) nachFilter(); });
    bereiche.push(b);
    zaehlen(b);
  }
  function zugeklappt(el) { var d = el.parentElement.closest('details'); return d && !d.open; }

  function start() {
    document.querySelectorAll('[data-sammel-bereich]').forEach(einrichten);
    window.addEventListener('pageshow', function (e) { if (e.persisted) bereiche.forEach(zaehlen); });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
