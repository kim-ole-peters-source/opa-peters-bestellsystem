/* Ergänzt den vorhandenen Monatskalender (Code Snippet 88), ohne ihn zu ersetzen. */
(function () {
    'use strict';
    if (typeof OPSK_KALENDER === 'undefined') return;
    const cfg = OPSK_KALENDER, cache = new Map(), laufend = new Map();
    const feldName = cfg.modus === 'vitrine' ? 'reservation_date' : 'opr2_pickup_date';
    const selector = '.op-kal-tag[data-datum]';
    function feldUndKalender() {
        const feld=document.querySelector('[name="'+feldName+'"]');
        const kal=feld && feld.nextElementSibling;
        return {feld,kal:kal && kal.classList.contains('op-kal') ? kal:null};
    }
    let geplant = false;
    function hinweis(text) {
        const feld = document.querySelector('[name="' + feldName + '"]');
        if (!feld || !feld.parentNode) return;
        let h = feld.parentNode.querySelector('.opsk-hinweis');
        if (!h) {
            h = document.createElement('p'); h.className = 'opsk-hinweis';
            h.setAttribute('role','status'); feld.parentNode.appendChild(h);
        }
        if (h.textContent !== text) h.textContent = text;
        h.hidden = !text;
    }
    function markieren(k, status) {
        // Nicht an button.disabled drehen: die native Belegungsprüfung kann
        // asynchron ebenfalls eine Sperre setzen. Nur eigene Attribute pflegen.
        if (status) {
            if (k.dataset.opskStatus !== status) {
                k.dataset.opskStatus = status;
                if (!k.hasAttribute('aria-disabled')) {
                    k.setAttribute('aria-disabled','true'); k.dataset.opskAria = '1';
                }
            }
        } else if (k.dataset.opskStatus) {
            delete k.dataset.opskStatus;
            if (k.dataset.opskAria === '1') { k.removeAttribute('aria-disabled'); delete k.dataset.opskAria; }
        }
    }
    function laden(monat) {
        if (laufend.has(monat)) return;
        const url = new URL(cfg.url,location.origin);
        url.searchParams.set('monat',monat); url.searchParams.set('modus',cfg.modus);
        url.searchParams.set('arten',cfg.arten.join(','));
        const controller = new AbortController();
        const timer = setTimeout(()=>controller.abort(),6500);
        const p = fetch(url.href,{credentials:'same-origin',cache:'no-store',signal:controller.signal})
            .then(r=>{if(!r.ok) throw new Error('Terminprüfung'); return r.json();})
            .then(j=>{
                if(!j || j.ok!==true || j.monat!==monat || !j.gesperrt || typeof j.gesperrt!=='object' || Array.isArray(j.gesperrt)) throw new Error('Antwort');
                cache.set(monat,{bis:Date.now()+30000,sperren:j.gesperrt});
            })
            .catch(()=>cache.set(monat,{bis:Date.now()+8000,fehler:true}))
            .finally(()=>{clearTimeout(timer);laufend.delete(monat);planen();});
        laufend.set(monat,p);
    }
    function sichtbar() {
        const {kal}=feldUndKalender();
        if (!kal) return [];
        return Array.from(kal.querySelectorAll(selector)).filter(k=>/^\d{4}-\d{2}-\d{2}$/.test(k.dataset.datum||''));
    }
    function aktualisieren() {
        geplant=false;
        const buttons=sichtbar();
        if(!buttons.length) return;
        let problem=false, warten=false;
        for(const k of buttons) {
            const tag=k.dataset.datum, monat=tag.slice(0,7), c=cache.get(monat);
            if (!c || c.bis<=Date.now()) { markieren(k,'prüfen'); warten=true; laden(monat); continue; }
            if(c.fehler) { markieren(k,'nicht erreichbar'); problem=true; continue; }
            markieren(k,c.sperren[tag]||'');
        }
        const {feld,kal}=feldUndKalender();
        if (!feld || !kal) return;
        const c=feld.value && cache.get(feld.value.slice(0,7));
        const gesperrt=c && !c.fehler && c.bis>Date.now() && c.sperren[feld.value];
        if(gesperrt) {
            feld.value=''; feld.dispatchEvent(new Event('change',{bubbles:true}));
            buttons.forEach(k=>{if(k.getAttribute('aria-pressed')==='true') k.setAttribute('aria-pressed','false');});
            const badge=kal.querySelector('.op-kal-gewaehlt'); if(badge) badge.textContent='';
            hinweis('Der gewählte Termin ist nicht mehr verfügbar. Bitte wähle einen anderen Tag.');
        } else if(problem) hinweis('Die Terminprüfung ist kurzzeitig nicht verfügbar. Bitte versuche es in einem Moment erneut.');
        else if(warten) hinweis('Abholtermine werden geprüft …');
        else if(feld.value || !document.querySelector('.opsk-hinweis')?.textContent?.includes('gewählte Termin')) hinweis('');
    }
    function planen(){if(!geplant){geplant=true;requestAnimationFrame(aktualisieren);}}
    document.addEventListener('click',function(e){
        const k=e.target.closest?.(selector);
        const {kal}=feldUndKalender();
        if(!k || !kal || !kal.contains(k) || !k.dataset.opskStatus) return;
        e.preventDefault();e.stopImmediatePropagation();
        hinweis(k.dataset.opskStatus==='prüfen'?'Abholtermine werden geprüft …':k.dataset.opskStatus==='nicht erreichbar'?'Die Terminprüfung ist kurzzeitig nicht verfügbar.': 'Dieser Termin ist gesperrt. Bitte wähle einen anderen Tag.');
    },true);
    new MutationObserver(planen).observe(document.body,{childList:true,subtree:true});
    document.addEventListener('visibilitychange',planen);
    setInterval(planen,10000);
    planen();
}());
