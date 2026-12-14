/* AP12 – Globale Suche in der Kopfleiste der Verwaltung.
   - wartet 250 ms nach der letzten Eingabe (keine Abfrage je Tastendruck), bricht veraltete Abfragen ab
   - zeigt Treffer nach Bereichen gruppiert; Pfeiltasten, Enter, Esc; "/" fokussiert die Suche
   - Ergebnisse kommen vom Server und sind dort nach Rechten und Unternehmen gefiltert */
(function () {
  'use strict';
  var eingabe = document.getElementById('gsuche');
  var liste = document.getElementById('gsuche-liste');
  if (!eingabe || !liste) return;
  var timer = null, abbruch = null, aktiv = -1, treffer = [], zaehler = 0;

  function esc(t) { var d = document.createElement('div'); d.textContent = t == null ? '' : String(t); return d.innerHTML.replace(/"/g, '&quot;').replace(/'/g, '&#39;'); }
  function zu() { liste.hidden = true; eingabe.setAttribute('aria-expanded', 'false'); aktiv = -1; }
  function auf() { liste.hidden = false; eingabe.setAttribute('aria-expanded', 'true'); }

  function zeichnen(daten, q) {
    treffer = [];
    if (!daten.gruppen || !daten.gruppen.length) {
      liste.innerHTML = '<p class="gsuche-leer">Keine Treffer für „' + esc(q) + '“.</p><a class="gsuche-alle" href="/admin/suche?q=' + encodeURIComponent(q) + '">Zur Suchseite</a>';
      auf();
      return;
    }
    var html = '';
    daten.gruppen.forEach(function (g) {
      html += '<div class="gsuche-gruppe" role="group" aria-label="' + esc(g.titel) + '"><h5>' + esc(g.titel) + ' <small>' + esc(g.gruppe) + '</small></h5>';
      g.treffer.forEach(function (t) {
        var nr = treffer.length;
        treffer.push(t.link);
        html += '<a role="option" id="gs-' + nr + '" data-nr="' + nr + '" href="' + esc(t.link) + '"><b>' + esc(t.titel) + '</b><small>' + esc(t.untertitel) + '</small></a>';
      });
      if (g.mehr) html += '<span class="gsuche-mehr">weitere Treffer …</span>';
      html += '</div>';
    });
    html += '<a class="gsuche-alle" href="/admin/suche?q=' + encodeURIComponent(q) + '">Alle Ergebnisse ansehen</a>';
    liste.innerHTML = html;
    aktiv = -1;
    auf();
  }

  function suchen() {
    var q = eingabe.value.trim();
    if (q.length < 2) { zu(); return; }
    if (abbruch) abbruch.abort();
    abbruch = window.AbortController ? new AbortController() : null;
    var nr = ++zaehler;
    fetch('/api/suche?q=' + encodeURIComponent(q), { credentials: 'same-origin', headers: { 'Accept': 'application/json' }, signal: abbruch ? abbruch.signal : undefined })
      .then(function (r) { if (r.status === 401) { location.href = '/admin/login'; throw new Error('abgemeldet'); } return r.json(); })
      .then(function (d) { if (nr === zaehler) zeichnen(d, q); })
      .catch(function (e) { if (e && e.name === 'AbortError') return; if (nr === zaehler) { liste.innerHTML = '<p class="gsuche-leer">Die Suche ist gerade nicht erreichbar.</p>'; auf(); } });
  }

  function markieren(neu) {
    var alle = liste.querySelectorAll('a[role=option]');
    if (!alle.length) return;
    if (neu < 0) neu = alle.length - 1;
    if (neu >= alle.length) neu = 0;
    alle.forEach(function (a) { a.classList.remove('aktiv'); a.setAttribute('aria-selected', 'false'); });
    alle[neu].classList.add('aktiv');
    alle[neu].setAttribute('aria-selected', 'true');
    eingabe.setAttribute('aria-activedescendant', alle[neu].id);
    alle[neu].scrollIntoView({ block: 'nearest' });
    aktiv = neu;
  }

  eingabe.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(suchen, 250); });
  eingabe.addEventListener('focus', function () { if (liste.innerHTML && eingabe.value.trim().length >= 2) auf(); });
  eingabe.addEventListener('keydown', function (e) {
    if (e.key === 'ArrowDown') { e.preventDefault(); markieren(aktiv + 1); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); markieren(aktiv - 1); }
    else if (e.key === 'Escape') { zu(); eingabe.blur(); }
    else if (e.key === 'Enter' && aktiv >= 0 && treffer[aktiv]) { e.preventDefault(); location.href = treffer[aktiv]; }
  });
  document.addEventListener('keydown', function (e) {
    var ziel = e.target && e.target.tagName;
    if (e.key === '/' && ziel !== 'INPUT' && ziel !== 'TEXTAREA' && ziel !== 'SELECT' && !e.ctrlKey && !e.metaKey) { e.preventDefault(); eingabe.focus(); eingabe.select(); }
  });
  document.addEventListener('click', function (e) { if (!e.target.closest('.leiste-suche')) zu(); });

  /* Glocke: Zahl der ungelesenen Meldungen alle 60 Sekunden auffrischen (nur wenn der Tab sichtbar ist) */
  var zahl = document.getElementById('glocke-zahl');
  if (zahl) {
    setInterval(function () {
      if (document.hidden) return;
      fetch('/api/benachrichtigungen/zaehler', { credentials: 'same-origin' }).then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
        if (!d) return;
        zahl.textContent = d.ungelesen > 99 ? '99+' : d.ungelesen;
        zahl.hidden = !d.ungelesen;
        zahl.classList.toggle('kritisch', d.kritisch > 0);
      }).catch(function () {});
    }, 60000);
  }
})();
