/* AP12 – Push auf diesem Gerät einrichten (Einstellungen > Benachrichtigungen).
   Nutzt den vorhandenen Service Worker. Die Anmeldung wird dem eigenen Konto zugeordnet, nicht „allen“. */
(function () {
  'use strict';
  var knopf = document.getElementById('push-an');
  var status = document.getElementById('push-status');
  if (!knopf || !status) return;
  var konfig = null;

  function text(t) { status.textContent = t; }
  function b64(s) {
    var p = '='.repeat((4 - s.length % 4) % 4);
    var raw = atob((s + p).replace(/-/g, '+').replace(/_/g, '/'));
    var out = new Uint8Array(raw.length);
    for (var i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
    return out;
  }
  // Öffentlichen Schlüssel einer vorhandenen Anmeldung als Text (base64url) lesen – oder '' wenn der Browser ihn nicht verrät
  function schluesselText(sub) {
    try {
      var k = sub && sub.options && sub.options.applicationServerKey;
      if (!k) return '';
      var u = new Uint8Array(k), t = '';
      for (var i = 0; i < u.length; i++) t += String.fromCharCode(u[i]);
      return btoa(t).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
    } catch (e) { return ''; }
  }
  function gleicherSchluessel(sub, oeffentlich) {
    var t = schluesselText(sub);
    return t !== '' && t === String(oeffentlich || '').replace(/=+$/, '');
  }
  // Bei Neuanmeldung wird die vorhandene Anmeldung IMMER verworfen und mit dem aktuellen Server-Schlüssel neu angelegt.
  // So bleibt keine Anmeldung mit altem Schlüssel hängen (Push-Dienst meldet sonst „VapidPkHashMismatch“).
  function frischAnmelden(reg) {
    return reg.pushManager.getSubscription().then(function (alt) { return alt ? alt.unsubscribe().catch(function () { return false; }) : true; })
      .then(function () { return reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64(konfig.publicKey) }); });
  }
  // Verständliche Fehlermeldung mit Fehlercode (nur Name und kurze Meldung des Browsers bzw. Push-Dienstes – nie Schlüssel oder Adressen)
  var HINWEISE = {
    VapidPkHashMismatch: 'Die Anmeldung gehört zu einem anderen Server-Schlüssel. Bitte nochmals auf „Push auf diesem Gerät neu anmelden“ tippen.',
    InvalidStateError: 'Der Browser hält noch eine alte Anmeldung. Bitte die Seite neu laden und nochmals versuchen.',
    NotAllowedError: 'Benachrichtigungen sind für diese Seite nicht erlaubt. Bitte in den Browser-Einstellungen erlauben.',
    AbortError: 'Der Push-Dienst des Browsers hat die Anmeldung abgebrochen (Netzwerk oder Dienst nicht erreichbar). Bitte später nochmals versuchen.',
    NotSupportedError: 'Dieser Browser unterstützt diese Push-Anmeldung nicht.',
    SecurityError: 'Push ist hier nur über eine gesicherte Verbindung (https) möglich.'
  };
  function fehlertext(e) {
    var name = (e && e.name && e.name !== 'Error') ? String(e.name) : '';
    var meldung = e && e.message ? String(e.message).replace(/https?:\/\/\S+/g, '[Adresse]').slice(0, 160) : '';
    var code = '';
    for (var k in HINWEISE) { if (name === k || meldung.indexOf(k) !== -1) { code = k; break; } }
    return 'Das hat nicht geklappt' + (code ? ' (Code ' + code + ')' : (name ? ' (' + name + ')' : '')) + ': ' + (HINWEISE[code] || meldung || 'unbekannter Fehler');
  }
  function post(url, daten) {
    return fetch(url, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(daten) })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { if (!r.ok || j.ok === false) throw new Error(j.error || 'Aktion fehlgeschlagen.'); return j; }); });
  }

  var ios = /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  var installiert = (window.matchMedia && window.matchMedia('(display-mode: standalone)').matches) || window.navigator.standalone;
  if (!('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) {
    text(ios && !installiert
      ? 'Auf iPhone und iPad geht Push nur, wenn diese Seite als App auf dem Home-Bildschirm liegt: Teilen-Symbol → „Zum Home-Bildschirm“, dann von dort öffnen.'
      : 'Dieser Browser unterstützt Push nicht. Bitte Chrome, Edge, Firefox oder Safari (aktuelle Version) verwenden.');
    return;
  }
  fetch('/api/benachrichtigungen/konfig', { credentials: 'same-origin' }).then(function (r) { return r.json(); }).then(function (k) {
    konfig = k;
    if (!k.konto) { text('Push gibt es nur mit einem persönlichen Konto.'); return null; }
    if (!k.enabled || !k.publicKey) { text('Push ist auf dem Server noch nicht eingerichtet.'); return null; }
    if (Notification.permission === 'denied') { text('Push ist in diesem Browser blockiert. Bitte in den Browser-Einstellungen für diese Seite Benachrichtigungen erlauben.'); return null; }
    return navigator.serviceWorker.ready.then(function (reg) { return reg.pushManager.getSubscription(); }).then(function (sub) {
      knopf.disabled = false;
      knopf.textContent = sub ? 'Push auf diesem Gerät neu anmelden' : 'Push auf diesem Gerät aktivieren';
      if (sub && schluesselText(sub) !== '' && !gleicherSchluessel(sub, k.publicKey)) {
        knopf.textContent = 'Push auf diesem Gerät erneuern';
        text('Die Push-Anmeldung dieses Geräts stammt von einem früheren Server-Schlüssel und funktioniert nicht mehr. Bitte „erneuern“ wählen – die alte Anmeldung wird ersetzt.');
      } else {
        text(sub ? 'Dieses Gerät hat eine Push-Anmeldung. Falls es in der Liste fehlt oder „ungültig“ ist, bitte neu anmelden.' : 'Dieses Gerät ist noch nicht eingerichtet.');
      }
    });
  }).catch(function () { text('Der Push-Status konnte nicht geladen werden.'); });

  knopf.addEventListener('click', function () {
    knopf.disabled = true;
    Notification.requestPermission().then(function (p) {
      if (p !== 'granted') { text('Push wurde nicht erlaubt. Sie können es später in den Browser-Einstellungen erlauben.'); return null; }
      return navigator.serviceWorker.ready.then(function (reg) {
        return frischAnmelden(reg);
      }).then(function (sub) { return post('/api/benachrichtigungen/geraet', { subscription: sub.toJSON(), applicationServerKey: konfig.publicKey }); })
        .then(function () { text('Dieses Gerät ist eingerichtet. Die Seite wird neu geladen …'); setTimeout(function () { location.href = '/admin/benachrichtigungen/einstellungen?msg=' + encodeURIComponent('Dieses Gerät ist für Push eingerichtet. Sie können jetzt eine Testnachricht senden.'); }, 600); });
    }).catch(function (e) { text(fehlertext(e)); }).then(function () { knopf.disabled = false; });
  });
})();

/* AP13: auf dem Handy sind lange Bereiche zunächst eingeklappt (Geräte bleiben offen) */
(function () {
  try {
    if (window.matchMedia && window.matchMedia('(max-width: 600px)').matches) {
      var d = document.querySelectorAll('details[data-mobil-zu]');
      for (var i = 0; i < d.length; i++) d[i].removeAttribute('open');
    }
  } catch (e) { /* ohne Einklappen weiter */ }
})();
