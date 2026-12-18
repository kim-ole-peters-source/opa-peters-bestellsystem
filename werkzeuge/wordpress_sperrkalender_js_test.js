/* Prüfung des tatsächlichen Browser-Skripts in isoliertem, kleinem DOM-Testdouble. */
const vm=require('node:vm'); const fs=require('node:fs'); const assert=require('node:assert/strict');
const script=fs.readFileSync(require('node:path').join(__dirname,'../wordpress/opa-peters-sperrkalender/kalender.js'),'utf8');
let count=0;
function test(name,cond){assert.ok(cond,name);console.log('OK '+(++count)+' '+name);}
function button(day, disabled=false){const attrs=new Map();return {
    dataset:{datum:day},disabled,
    setAttribute(k,v){attrs.set(k,v);},getAttribute(k){return attrs.get(k)||null;},
    hasAttribute(k){return attrs.has(k);},removeAttribute(k){attrs.delete(k);},
    closest(){return this;}
};}
async function pruefen({error=false}={}){
    const block=button('2027-01-24'),frei=button('2027-01-25'),native=button('2027-01-26',true);
    const buttons=[block,frei,native];let status=null, clicks, request=null;
    const badge={textContent:'Gewählt: 24. Januar'};
    const parent={querySelector(q){return q==='.opsk-hinweis'?status:null;},appendChild(o){status=o;}};
    const kal={classList:{contains(x){return x==='op-kal';}},querySelectorAll(){return buttons;},querySelector(q){return q==='.op-kal-gewaehlt'?badge:null;},contains(k){return buttons.includes(k);}};
    const feld={value:error?'':'2027-01-24',parentNode:parent,nextElementSibling:kal,dispatchEvent(){}};
    const doc={body:{},querySelector(q){return q==='.opsk-hinweis'?status:feld;},createElement(){return {textContent:'',hidden:false,setAttribute(){}};},addEventListener(ev,cb){if(ev==='click') clicks=cb;}};
    const jobs=[];
    const context={document:doc,location:{origin:'https://test.invalid'},URL,AbortController,Event,Date,Map,
        OPSK_KALENDER:{url:'https://test.invalid/wp-json/opsk/v1/monat',modus:'produkt',arten:['torte','praline']},
        fetch(url){request=new URL(url);return Promise.resolve({ok:!error,json:async()=>({ok:true,monat:'2027-01',gesperrt:{'2027-01-24':'Abholtag gesperrt'}})});},
        requestAnimationFrame(fn){jobs.push(fn);},MutationObserver:class{observe(){}},setTimeout(){return 1;},clearTimeout(){},setInterval(){},
    };
    vm.runInNewContext(script,context);
    jobs.shift()();
    test('Während der Abfrage keine falsche Freigabe',block.dataset.opskStatus==='prüfen');
    for(let i=0;i<8;i++) await Promise.resolve();
    while(jobs.length) jobs.shift()();
    test('Monatsabfrage enthält beide Produktarten',request.searchParams.get('arten')==='torte,praline'&&request.searchParams.get('monat')==='2027-01');
    if(error){test('Fehler: Termin nicht freigegeben',frei.dataset.opskStatus==='nicht erreichbar');return;}
    test('Explizite Sperre gekennzeichnet',block.dataset.opskStatus==='Abholtag gesperrt'&&block.getAttribute('aria-disabled')==='true');
    test('Freier Tag freigegeben',!frei.dataset.opskStatus&&!frei.hasAttribute('aria-disabled'));
    test('Native Kapazitätssperre nicht aufgehoben',native.disabled===true);
    test('Veraltete gesperrte Auswahl entfernt',feld.value===''&&badge.textContent==='');
    let prevented=false,stopped=false;clicks({target:block,preventDefault(){prevented=true;},stopImmediatePropagation(){stopped=true;}});
    test('Klick auf gesperrten Tag verhindert',prevented&&stopped);
    prevented=false;clicks({target:frei,preventDefault(){prevented=true;},stopImmediatePropagation(){}});
    test('Freier Tag bleibt anklickbar',!prevented);
}
(async()=>{await pruefen();await pruefen({error:true});console.log(count+' Prüfungen bestanden.');})().catch(e=>{console.error(e);process.exit(1);});
