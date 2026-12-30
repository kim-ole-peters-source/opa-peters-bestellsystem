/* Öffnet nach dem Absenden der Eistonnen-Anfrage das passende Fenster. Der Server hängt das Ergebnis an die Adresse an. */
(function () {
    var adresse = new URL(window.location.href);
    var stand = adresse.searchParams.get('eistonne_anfrage');
    if (['gesendet', 'gespeichert', 'fehler'].indexOf(stand) < 0) { return; }
    var fenster = document.getElementById('ope-' + stand);
    if (!fenster || !fenster.showModal) { return; }

    fenster.addEventListener('click', function (e) {
        if (e.target === fenster || e.target.closest('[data-ope-zu]')) { fenster.close(); }
    });
    fenster.showModal();
    fenster.querySelector('h2').focus();

    // Damit das Fenster beim Neuladen oder über ein Lesezeichen nicht noch einmal erscheint.
    adresse.searchParams.delete('eistonne_anfrage');
    window.history.replaceState(window.history.state, '', adresse.pathname + adresse.search + adresse.hash);
}());
