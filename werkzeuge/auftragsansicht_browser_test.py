#!/usr/bin/env python3
"""Synthetische Browser-Regression über eine lokale Chromium-CDP-Verbindung."""
import asyncio, json, pathlib, urllib.request, os, sys, tempfile, argparse
from auftragsansicht_test import run_tests
import websockets

async def pruefen(vorschau, endpoint):
    targets=json.load(urllib.request.urlopen(endpoint.rstrip("/")+"/json/list"))
    t=next(t for t in targets if t['type']=='page')
    async with websockets.connect(t['webSocketDebuggerUrl'], max_size=30_000_000) as ws:
        seq=0
        async def send(method, params=None):
            nonlocal seq
            seq+=1
            id_=seq
            await ws.send(json.dumps(dict(id=id_,method=method,params=params or {})))
            while True:
                answer=json.loads(await asyncio.wait_for(ws.recv(),30))
                if answer.get('id')==id_:
                    if 'error' in answer: raise RuntimeError(answer['error'])
                    return answer.get('result',{})
        # Independently verify layout at the requested sizes with the true application CSS/JS and synthetic HTML.
        await send('Page.enable')
        await send('Runtime.enable')
        for layout in ('liste','kalender'):
            for width in (320,375,390,430,700,1024,1440):
                await send('Emulation.setDeviceMetricsOverride',dict(width=width,height=900,deviceScaleFactor=1,mobile=width<=700))
                await send('Page.navigate',{'url':(vorschau/(layout+'.html')).as_uri()+'?w='+str(width)})
                for _ in range(50):
                    await asyncio.sleep(.15)
                    r=await send('Runtime.evaluate',dict(expression="document.readyState === 'complete' && document.querySelector('.kb-"+("tagesliste" if layout=="liste" else "kal-raster")+"') !== null",returnByValue=True))
                    if r.get('result',{}).get('value'): break
                await asyncio.sleep(.2)
                r=await send('Runtime.evaluate',dict(expression=r"""(() => {
                    const R=e=>e.getBoundingClientRect();
                    const inside=(a,b)=>a.left>=b.left-1&&a.right<=b.right+1&&a.top>=b.top-1&&a.bottom<=b.bottom+1;
                    const overlaps=(a,b)=>a.left<b.right-1&&b.left<a.right-1&&a.top<b.bottom-1&&b.top<a.bottom-1;
                    const rows=[...document.querySelectorAll('.kb-auftrag')];
                    const cells=[...document.querySelectorAll('.kb-kal-tag')];
                    const nav=[...document.querySelectorAll('.untere-leiste a')].filter(e=>R(e).width>0);
                    const overflowEls=[...document.querySelectorAll('main .kb-tagesgruppe, main .kb-kal-karte, main .kb-kal-raster, main .kb-filterform, main .kb-filter, main .kb-mengen')].filter(e=>R(e).right>innerWidth+1||R(e).left< -1).map(e=>e.className);
                    const input=[...document.querySelectorAll('.kb-filterform select, .kb-filterform input[type=search], .kb-filterform button')];
                    const tagHeads=[...document.querySelectorAll('.kb-tageskopf')];
                    const textOverflow=[...document.querySelectorAll('.kb-auftrag-name,.kb-auftrag-posten,.kb-auftrag-summe,.kb-kal-anzahl,.kb-auftrag-meta')].filter(e=>e.scrollWidth>e.clientWidth+1).map(e=>e.className);
                    return {width:innerWidth,documentWidth:document.documentElement.scrollWidth, userAgent:navigator.userAgent,
                    rows:rows.length,cells:cells.length, nav:nav.length,overflowEls,textOverflow,
                    groups:tagHeads.every(e=>inside(R(e.querySelector('h3')),R(e))&&inside(R(e.querySelector('span')),R(e))&&!overlaps(R(e.querySelector('h3')),R(e.querySelector('span')))),
                    rowFit:rows.every(e=>{const a=R(e.querySelector('.kb-auftrag-info')),b=R(e.querySelector('.kb-auftrag-rechts')),c=R(e.querySelector('.kb-auftrag-pfeil'));return [a,b,c].every(x=>inside(x,R(e)))&&!overlaps(a,b)&&!overlaps(b,c)&&!overlaps(a,c);}),
                    cellsFit:cells.every(e=>inside(R(e.querySelector('.kb-kal-zahl')),R(e))&&inside(R(e.querySelector('.kb-kal-anzahl')),R(e))&&!overlaps(R(e.querySelector('.kb-kal-zahl')),R(e.querySelector('.kb-kal-anzahl')))),
                    navFit:nav.every(e=>inside(R(e.querySelector('span:not(.nav-dot)')),R(e))),
                    inputsFit:input.every(e=>inside(R(e),R(document.querySelector('.kb-filterform')))),
                    cellMinWidth:cells.length?Math.min(...cells.map(e=>R(e).width)):null};
                })()""",returnByValue=True))
                val=r.get('result',{}).get('value')
                print(layout,width,json.dumps(val),flush=True)
                assert val and val['width']==width and val['documentWidth']<=width+1 and not val['overflowEls'] and not val['textOverflow'] and all(val[k] for k in ('groups','rowFit','cellsFit','navFit','inputsFit')), val
                assert val['rows']>0 and (layout!='kalender' or val['cells']==31),val
        print('PASS: alle 14 echten Chromium-Layoutprüfungen',flush=True)
def main():
    parser = argparse.ArgumentParser(description="Echte Browserprüfung gegen einen lokal laufenden Chromium/QtWebEngine-CDP-Endpunkt. Nur Testdaten, kein Produktivserver.")
    parser.add_argument("--cdp", default="http://127.0.0.1:9222")
    parser.add_argument("--mobil", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="opa-browser-test-") as tmp:
        vorschau=pathlib.Path(tmp)
        run_tests(vorschau)
        asyncio.run(pruefen(vorschau,args.cdp))


if __name__ == "__main__":
    main()

