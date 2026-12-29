/* Neues Rezept: weitere Zutatenzeilen und die Kosten, die der Server aus den Eingaben rechnet (kein eigener Rechenweg im Browser). */
(function () {
  'use strict';
  function start() {
    var form = document.getElementById('rezeptNeu');
    if (!form) return;
    var liste = document.getElementById('rezeptZutaten'), vorlage = document.getElementById('rezeptZeile');
    var mehr = document.getElementById('rezeptMehr'), ziel = document.getElementById('rezeptKosten');
    var uhr = null, lauf = 0;

    function rechnen() {
      var nr = ++lauf;
      fetch(form.getAttribute('data-kosten'), {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8' },
        body: new URLSearchParams(new FormData(form)).toString()
      }).then(function (a) {
        if (!a.ok || a.redirected) throw new Error('Antwort ' + a.status);
        return a.text();
      }).then(function (html) {
        if (nr === lauf) ziel.innerHTML = html;             /* nur die jüngste Antwort zeigen */
      }).catch(function () {
        if (nr !== lauf) return;
        ziel.textContent = '';
        var p = document.createElement('p');
        p.className = 'vw-leer';
        p.textContent = 'Die Kosten lassen sich gerade nicht rechnen. Speichern geht trotzdem, danach stehen sie im Rezept.';
        ziel.appendChild(p);
      });
    }
    function gleich() { clearTimeout(uhr); uhr = setTimeout(rechnen, 300); }

    function knoepfe() {
      var weg = liste.querySelectorAll('.rz-weg');
      Array.prototype.forEach.call(weg, function (k) { k.hidden = weg.length < 2; });
    }
    mehr.hidden = false;
    mehr.addEventListener('click', function () {
      liste.appendChild(vorlage.content.cloneNode(true));
      knoepfe();
      var neu = liste.lastElementChild;
      setTimeout(function () {
        if (neu.contains(document.activeElement)) return;      /* wer schon tippt, wird nicht zurückgeholt */
        var feld = neu.querySelector('.op-auswahl-eingabe') || neu.querySelector('select');
        if (feld) feld.focus();
      }, 60);
    });
    liste.addEventListener('click', function (e) {
      var k = e.target.closest('.rz-weg');
      if (!k) return;
      k.closest('.rz-zutat').remove();
      knoepfe();
      gleich();
    });
    form.addEventListener('input', gleich);
    form.addEventListener('change', gleich);
    knoepfe();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
