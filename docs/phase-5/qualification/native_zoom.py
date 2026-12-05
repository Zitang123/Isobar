"""Set desktop Chromium's tab zoom to 200% using a QA-only extension, then measure reflow."""
import argparse
import functools
import json
import tempfile
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright

def main(root, output):
    with tempfile.TemporaryDirectory() as tmp:
        ext=Path(tmp,"extension")
        ext.mkdir()
        manifest={"manifest_version":3,"name":"ISOBAR local zoom test","version":"1.0",
                  "permissions":["tabs"],"host_permissions":["http://127.0.0.1/*"],
                  "background":{"service_worker":"worker.js"}}
        (ext/"manifest.json").write_text(json.dumps(manifest))
        (ext/"worker.js").write_text("chrome.runtime.onInstalled.addListener(()=>{});")
        handler=functools.partial(SimpleHTTPRequestHandler,directory=str(root))
        with ThreadingHTTPServer(("127.0.0.1",0),handler) as server,sync_playwright() as pw:
            th=threading.Thread(target=server.serve_forever,daemon=True)
            th.start()
            url=f"http://127.0.0.1:{server.server_port}/"
            try:
                ctx=pw.chromium.launch_persistent_context(str(Path(tmp,"profile")),channel="chromium",headless=True,
                     no_viewport=True,args=["--window-size=1360,900",f"--disable-extensions-except={ext}",f"--load-extension={ext}"])
                tab=ctx.pages[0] if ctx.pages else ctx.new_page()
                tab.goto(url)
                tab.wait_for_selector("#views[data-state=ready]")
                worker=ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker")
                key=worker.evaluate("async u=>(await chrome.tabs.query({})).find(t=>t.url.startsWith(u)).id",url)
                base=tab.evaluate("({width:innerWidth,ratio:devicePixelRatio})")
                native=worker.evaluate("async id=>{await chrome.tabs.setZoom(id,2);return chrome.tabs.getZoom(id)}",key)
                tab.wait_for_function("w=>innerWidth<=w/2+1",arg=base["width"],timeout=6000)
                state=tab.evaluate("({width:innerWidth,ratio:devicePixelRatio})")
                assert native==2 and state["ratio"]==2*base["ratio"],(native,state,base)
                views={}
                for name in ["overview","forecast","scenarios","decision","benchmarks","evidence"]:
                    tab.goto(url+"#/"+name+"?date=2026-01-19")
                    tab.wait_for_function("s=>document.title.toLowerCase().startsWith(s)&&document.querySelector('#views').dataset.state==='ready'",arg=name)
                    assert tab.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
                    views[name]=True
                result={"status":"PASS","chromium":ctx.browser.version,"mechanism":"chrome.tabs.setZoom/getZoom",
                        "native_tab_zoom":native,"before":base,"after":state,"reflow_checked":views}
                ctx.close()
            finally:
                server.shutdown()
                th.join()
        output.write_text(json.dumps(result,indent=2)+"\n")
        print(json.dumps(result))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--site",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    main(a.site,a.out)
