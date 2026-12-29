/* Öffnet das Dankesfenster nur, wenn Elementor das Absenden der B2B-Anfrage bestätigt hat. */
(function ($) {
    var fenster = document.getElementById('opb-danke');
    if (!fenster || !fenster.showModal) { return; }      // sehr alte Browser: die Meldung unter dem Formular bleibt

    $(document).on('submit_success', 'form.elementor-form', function () {
        var id = this.querySelector('[name="form_id"]');
        if (!id || id.value !== fenster.dataset.formular || fenster.open) { return; }
        fenster.showModal();
        document.getElementById('opb-titel').focus();
    });
    fenster.addEventListener('click', function (e) {
        if (e.target === fenster || e.target.closest('[data-opb-zu]')) { fenster.close(); }
    });
}(jQuery));
