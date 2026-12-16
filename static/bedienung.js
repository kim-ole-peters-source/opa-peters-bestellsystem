/* Gemeinsame Bedienhilfen (UX-Überarbeitung 16.12.2026) – gilt für Verwaltung und Standortgeräte.
   1. Schutz vor doppeltem Absenden        2. Warnung bei ungespeicherten Eingaben
   3. Eingaben nach einer Fehlermeldung erhalten   4. passende Bildschirmtastatur (Zahlen)
   5. Tabellen auf dem Handy als Karten (Beschriftung je Zelle)
   Es ändert keine Daten und keine Adresse; jedes Formular kann mit data-ohne-schutz ausgenommen werden. */
(function () {
  'use strict';
  var SPERRE_MS = 6000;

  function istPost(f) { return f && f.tagName === 'FORM' && (f.getAttribute('method') || 'get').toLowerCase() === 'post'; }

  /* ---------- 1. doppeltes Absenden ---------- */
  document.addEventListener('submit', function (e) {
    var f = e.target;
    if (e.defaultPrevented || !istPost(f) || f.hasAttribute('data-mehrfach') || f.getAttribute('target') === '_blank') return;
    if (f.__gesperrt) { e.preventDefault(); return; }
    f.__gesperrt = true;
    var knoepfe = f.querySelectorAll('button[type="submit"], button:not([type]), input[type="submit"]');
    /* gedrückte Schaltfläche (Name/Wert) bleibt erhalten, auch wenn sie gleich gesperrt wird */
    var ausl = e.submitter;
    if (ausl && ausl.name) {
      var h = document.createElement('input'); h.type = 'hidden'; h.name = ausl.name; h.value = ausl.value; f.appendChild(h);
    }
    setTimeout(function () { knoepfe.forEach(function (k) { k.setAttribute('aria-busy', 'true'); k.classList.add('op-sendet'); k.disabled = true; }); }, 0);
    setTimeout(function () { entsperren(f, knoepfe); }, SPERRE_MS);
  });
  function entsperren(f, knoepfe) {
    f.__gesperrt = false;
    (knoepfe || f.querySelectorAll('button, input[type="submit"]')).forEach(function (k) { k.removeAttribute('aria-busy'); k.classList.remove('op-sendet'); k.disabled = false; });
  }
  window.addEventListener('pageshow', function (e) {
    if (e.persisted) document.querySelectorAll('form').forEach(function (f) { if (f.__gesperrt) entsperren(f); });
  });

  /* ---------- 2. ungespeicherte Eingaben ---------- */
  var geaendert = new WeakSet(), anzahl = 0;
  function schutzfeld(el) {
    if (!el || !el.form || !istPost(el.form) || el.form.hasAttribute('data-ohne-schutz')) return false;
    if (el.hasAttribute('data-ohne-schutz') || el.type === 'hidden' || el.type === 'search' || el.type === 'password' || el.type === 'file') return false;
    if (el.closest('.op-auswahl, .leiste-suche, [data-suche-feld]')) return false;
    return true;
  }
  document.addEventListener('input', function (e) {
    var el = e.target;
    if (!schutzfeld(el) || !e.isTrusted) return;
    if (!geaendert.has(el.form)) { geaendert.add(el.form); anzahl++; }
  }, true);
  document.addEventListener('change', function (e) {
    var el = e.target;
    if (!schutzfeld(el) || !e.isTrusted) return;
    if (el.form.querySelectorAll('input, select, textarea').length < 3) return;      /* Ein-Feld-Schalter (Haken, Status) speichern sofort */
    if (!geaendert.has(el.form)) { geaendert.add(el.form); anzahl++; }
  }, true);
  document.addEventListener('submit', function (e) {
    if (e.defaultPrevented) return;
    if (geaendert.has(e.target)) { geaendert.delete(e.target); anzahl = Math.max(0, anzahl - 1); }
  });
  window.opBedienung = { ungespeichert: function () { return anzahl; } };      /* nur zur Prüfung in Tests */
  window.addEventListener('beforeunload', function (e) {
    if (anzahl > 0) { e.preventDefault(); e.returnValue = ''; return ''; }
  });

  /* ---------- 3. Eingaben nach Fehlermeldung erhalten ---------- */
  var ENTWURF = 'op-entwurf:';
  function schluessel(f, i) { return ENTWURF + location.pathname + '#' + i; }
  function sicherbar(el) { return el.name && !el.disabled && ['hidden', 'password', 'file', 'submit', 'button', 'image', 'reset'].indexOf(el.type) < 0 && !/merkmal|csrf|token|pin/i.test(el.name); }
  document.addEventListener('submit', function (e) {
    var f = e.target;
    if (!istPost(f) || f.hasAttribute('data-ohne-schutz')) return;
    var alle = Array.prototype.slice.call(document.querySelectorAll('form')), i = alle.indexOf(f);
    var werte = {};
    f.querySelectorAll('input, select, textarea').forEach(function (el) {
      if (!sicherbar(el)) return;
      if (el.type === 'checkbox' || el.type === 'radio') { (werte[el.name] = werte[el.name] || []).push([el.value, el.checked]); }
      else werte[el.name] = el.value;
    });
    try { sessionStorage.setItem(schluessel(f, i), JSON.stringify({ t: Date.now(), a: f.getAttribute('action') || '', w: werte })); } catch (x) {}
  }, true);
  function wiederherstellen() {
    var mitFehler = /[?&](error|fehler)=/.test(location.search);
    var alle = Array.prototype.slice.call(document.querySelectorAll('form'));
    alle.forEach(function (f, i) {
      var k = schluessel(f, i), roh = null;
      try { roh = sessionStorage.getItem(k); } catch (x) {}
      if (!roh) return;
      try { sessionStorage.removeItem(k); } catch (x) {}
      if (!mitFehler || !istPost(f)) return;
      var d; try { d = JSON.parse(roh); } catch (x) { return; }
      if (!d || Date.now() - d.t > 120000 || d.a !== (f.getAttribute('action') || '')) return;
      var zurueck = 0;
      f.querySelectorAll('input, select, textarea').forEach(function (el) {
        if (!sicherbar(el) || !(el.name in d.w)) return;
        var w = d.w[el.name];
        if (el.type === 'checkbox' || el.type === 'radio') {
          (w || []).forEach(function (p) { if (p[0] === el.value && el.checked !== p[1]) { el.checked = p[1]; zurueck++; } });
        } else if (el.value === '' || el.value === el.defaultValue) {
          if (el.value !== w) { el.value = w; zurueck++; el.dispatchEvent(new Event('change', { bubbles: true })); }
        }
      });
      if (zurueck) {
        var hinweis = document.createElement('p');
        hinweis.className = 'op-entwurf-hinweis'; hinweis.setAttribute('role', 'status');
        hinweis.textContent = 'Ihre Eingaben wurden wiederhergestellt. Bitte prüfen und erneut speichern.';
        f.insertBefore(hinweis, f.firstChild);
      }
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', wiederherstellen); else wiederherstellen();

  /* ---------- 4. Bildschirmtastatur ---------- */
  var ZAHL = /(menge|qty|anzahl|preis|betrag|kosten|stunden|pause|prozent|marge|faktor|gewicht|bestand|aufschlag|rabatt|saldo|tage)/i;
  var GANZ = /(^|_)(pin|plz|zip)($|_)/i;
  function tastatur(wurzel) {
    (wurzel || document).querySelectorAll('input:not([inputmode])').forEach(function (el) {
      var t = el.type, n = el.name || el.id || '';
      if (t === 'number') { var st = el.getAttribute('step') || ''; el.setAttribute('inputmode', (st === 'any' || st.indexOf('.') >= 0 || st.indexOf(',') >= 0) ? 'decimal' : 'numeric'); }
      else if ((t === 'text' || t === 'tel' || t === '') && GANZ.test(n)) el.setAttribute('inputmode', 'numeric');
      else if ((t === 'text' || t === '') && ZAHL.test(n) && !/name|bezeichnung|text|notiz|einheit$/i.test(n)) el.setAttribute('inputmode', 'decimal');
    });
  }
  /* ---------- 5. Tabellen als Karten (Beschriftung je Zelle aus der Kopfzeile) ---------- */
  function karten(wurzel) {
    (wurzel || document).querySelectorAll('table').forEach(function (t) {
      if (t.__karten || t.hasAttribute('data-fest') || t.classList.contains('vw-matrix') || t.classList.contains('inv-tabelle') || t.closest('.kalender, .op-fest, .vw-kalender, [class*="kal-"]')) return;
      t.__karten = true;
      var kopf = t.querySelector('thead tr:last-child') || t.querySelector('tr');
      if (!kopf) return;
      var namen = Array.prototype.map.call(kopf.children, function (c) { return (c.textContent || '').replace(/\s+/g, ' ').trim(); });
      t.querySelectorAll('tbody tr, tr').forEach(function (z) {
        if (z === kopf || z.parentElement.tagName === 'THEAD') return;
        var spalte = 0;
        Array.prototype.forEach.call(z.children, function (c) {
          if (c.tagName !== 'TD' && c.tagName !== 'TH') return;
          if (!c.hasAttribute('data-label') && namen[spalte] && (c.colSpan || 1) === 1) c.setAttribute('data-label', namen[spalte]);
          spalte += c.colSpan || 1;
        });
      });
      if (kopf.parentElement.tagName !== 'THEAD') kopf.classList.add('op-kopfzeile');
      t.classList.add('op-karten');
    });
  }
  function start() { tastatur(); karten(); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
  if (window.MutationObserver) {
    var warte = 0;
    new MutationObserver(function () { clearTimeout(warte); warte = setTimeout(function () { tastatur(); karten(); }, 120); }).observe(document.body || document.documentElement, { childList: true, subtree: true });
  }
})();
