"""Run the journal in Chromium against loopback HTTP and its offline HTML edition."""
import argparse
import contextlib
import hashlib
import io
import json
import os
import sys
import tempfile
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode

from evidence_links import evidence_links
from PIL import Image
from playwright.sync_api import sync_playwright

PHASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PHASE))
from package import build, standalone

SCREENS=("overview","forecast","scenarios","decision","benchmarks","evidence")
FIRST,OTHER,SHORT,LONG="2025-11-01","2026-01-19","2026-03-29","2026-10-25"
PROOF=PHASE/"qualification/source-trace.json"


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,*args):
        pass


@contextlib.contextmanager
def origin(files):
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        for key,data in files.items():
            dst=root/key
            dst.parent.mkdir(parents=True,exist_ok=True)
            dst.write_bytes(data)
        with ThreadingHTTPServer(("127.0.0.1",0),partial(Quiet,directory=temp)) as server:
            th=threading.Thread(target=server.serve_forever,daemon=True)
            th.start()
            try: yield "http://127.0.0.1:"+str(server.server_port)+"/"
            finally: server.shutdown(); th.join()


def case_map(files):
    return {json.loads(v)["date"]:json.loads(v) for k,v in files.items() if "/days/" in k}


def route(screen,**params):
    return "#/"+screen+("?"+urlencode(params) if params else "")


def open_view(page,base,screen,state="ready",**params):
    page.goto(base+route(screen,**params))
    page.wait_for_function("([s,v])=>document.title.toLowerCase().startsWith(s)&&document.querySelector('#views')?.dataset.state===v",
                           arg=[screen,state],timeout=8000)


def section(page,screen):
    if page.locator("#menu").is_visible() and page.locator("#menu").get_attribute("aria-expanded")!="true":
        page.locator("#menu").click()
    page.locator("#sections").get_by_role("link",name=screen.title(),exact=True).click()
    page.wait_for_function("s=>document.title.toLowerCase().startsWith(s)&&document.querySelector('#views').dataset.state==='ready'",arg=screen)


def photo(page,out,name):
    page.evaluate("window.scrollTo(0,0)")
    image=Image.open(io.BytesIO(page.screenshot(animations="disabled"))).convert("RGB")
    image.save(out/(name+".webp"),"WEBP",quality=79,method=5)


def hedge(page,h):
    slider=page.locator("#hedge")
    slider.focus()
    slider.press("Home")
    for _ in range(h): slider.press("ArrowRight")
    page.wait_for_function("h=>document.querySelector('#hedge').value===String(h)",arg=h)


def checked_reflow(page):
    assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth+1"), "Document overflow on " + page.title()
    assert page.locator("h1").is_visible()


def modified_fixture(files,change,day_change=False):
    """Rehash a QA-only catalog and pin so stale/semantic checks are isolated from byte corruption."""
    result=files.copy()
    def get(path): return json.loads(result["data/"+path])
    def put(path,obj):
        data=(json.dumps(obj,separators=(",",":"),sort_keys=True)+"\n").encode()
        result["data/"+path]=data
        return {"path":path,"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest()}
    release=get("release.json")
    cat=get(release["manifest"])
    idx=cat["runs"][0]["index"]["path"]
    index=get(idx)
    if day_change:
        entry=index["dates"][0]
        path=entry["artifact"]["path"]
        day=get(path)
        change(day)
        entry["artifact"]=put(path,day)
    else:
        change(index)
    cat["runs"][0]["index"]=put(idx,index)
    before=release["sha256"]
    release["sha256"]=put(release["manifest"],cat)["sha256"]
    put("release.json",release)
    result["index.html"]=result["index.html"].replace(before.encode(),release["sha256"].encode())
    return result


def main(args):
    public=build(PHASE/"site/data","public")
    private=build(args.private_data,"local")
    history=case_map(public)
    sampled=case_map(private)
    trace=json.loads(PROOF.read_bytes())
    out=args.output
    out.mkdir(exist_ok=True,parents=True)
    shots=out/"screens"
    shots.mkdir(exist_ok=True)
    checks={}
    errors=[]
    def ok(name,observation):
        checks[name]=observation
        print("PASS",name,flush=True)
    pixels=[(1360,900),(390,844),(320,780)]
    with sync_playwright() as pw, origin(public) as url,origin(private) as local,pw.chromium.launch() as browser:
        version=browser.version
        for mode, edition in (("public", url), ("local", local)):
            ok("evidence_links_" + mode, evidence_links(browser, edition))
        page=browser.new_page(viewport={"width":1360,"height":900},reduced_motion="reduce",locale="en-GB")
        page.on("pageerror",lambda e:errors.append(str(e)))
        for screen in SCREENS:
            open_view(page,url,screen,date=FIRST,period=trace["utc"])
            photo(page,shots,"desktop-"+screen)
            assert page.locator("h1").is_visible()
            checked_reflow(page)
        ok("desktop_six_screens","Six rendered routes at 1360 × 900")
        for width,height in pixels[1:]:
            page.set_viewport_size({"width":width,"height":height})
            for screen in SCREENS:
                open_view(page,url,screen,date=FIRST)
                checked_reflow(page)
                if screen in ("overview","decision"):
                    photo(page,shots,f"{width}-{screen}")
                for table in page.locator("details.values").all():
                    table.locator("summary").click()
                    checked_reflow(page)
                    assert table.locator("tbody tr, dl dd").count()>0
                    table.locator("summary").click()
            ok(f"reflow_{width}",f"All six routes, exact tables and menu rendered at {width} CSS pixels")
        page.set_viewport_size({"width":1360,"height":900})
        for label,periods in ((FIRST,48),(OTHER,48),(SHORT,46),(LONG,50)):
            open_view(page,url,"overview",date=label)
            opts=page.locator("#period option").evaluate_all("opts=>opts.map(o=>o.value)")
            assert opts==[x["utc"] for x in history[label]["periods"]] and len(set(opts))==periods
            page.locator("#period").select_option(opts[-1])
            for screen in SCREENS[1:]:
                section(page,screen)
                assert page.locator("#date").input_value()==label
                assert page.evaluate("new URLSearchParams(location.hash.split('?')[1]).get('period')")==opts[-1]
            ok("workflow_"+label,{"slots":periods,"ordered_utc_keys_unique":True,"screens":6})
        open_view(page,url,"forecast",date=FIRST,period=trace["utc"])
        page.locator("#exact-distribution summary").click()
        body=page.locator("#views").inner_text()
        assert str(trace["chart"]["mwh"]) in body
        section(page,"evidence")
        assert trace["scenario_sha256"] in page.locator("#views").inner_text()
        ok("figure_source_trace",trace["chart"])
        open_view(page,url,"benchmarks",date=FIRST)
        base=page.locator("#benchmark-table").inner_text()
        assert page.locator("#benchmark-table tbody tr").count()==5 and "No advance contract" in base
        assert all(term in page.locator("#views").inner_text() for term in ["874.83","1,691.58","3,092.18","Inconclusive"])
        open_view(page,url,"decision",date=FIRST,period=trace["utc"])
        frozen=page.locator('[data-value="frozen-hedge"]').inner_text()
        frozen_panel = page.locator("aside").filter(has=page.locator('[data-value="frozen-hedge"]'))
        frozen_metrics = frozen_panel.locator(".value, .sub, dl").all_inner_texts()
        def displayed_tradeoff():
            return {key: page.locator("#preview-" + key).inner_text() for key in ("mean", "es")}
        original = displayed_tradeoff()
        assert page.locator("#hedge").input_value() == "80" and frozen == "80%"
        hedge(page,51)
        manual = displayed_tradeoff()
        assert all(original[key] != manual[key] for key in original)
        assert manual == {"mean": "£139,297", "es": "−£80,826"}
        assert frozen_panel.locator(".value, .sub, dl").all_inner_texts() == frozen_metrics
        assert page.locator('[data-value="frozen-hedge"]').inner_text()==frozen
        page.locator("#exact-hedge-grid summary").click()
        tr=page.locator("#exact-hedge-grid tbody tr").nth(51).inner_text()
        for v in ("mean_gbp_day","es_loss_gbp_day"): assert str(trace["decision"][v]) in tr
        assert page.locator("#decision-chart [data-hedge]").count()==101
        url51=page.url
        section(page,"benchmarks")
        assert page.locator("#benchmark-table").inner_text() == base
        page.goto(url51)
        page.wait_for_selector("#hedge")
        page.locator(".next a").click()
        assert str(trace["decision"]["mean_gbp_day"]) in page.locator("#views").inner_text()
        assert trace["frontier_source_sha256"] in page.locator("#views").inner_text()
        page.go_back()
        assert page.url==url51 and page.locator("#hedge").input_value()=="51"
        page.go_forward()
        assert page.title().startswith("Evidence")
        page.goto(url51)
        page.reload()
        assert page.locator("#hedge").input_value()=="51"
        for k in ("50","70","90"):
            page.locator("#strike").select_option(k)
            for w in ("0.00","0.10","0.25","0.50","1.00"):
                page.locator("#weight").select_option(w)
                selected=history[FIRST]["decision"][k]["choice"][w]["hedge_pct"]
                assert page.locator('[data-value="frozen-hedge"]').inner_text()==f"{selected}%"
        section(page,"benchmarks")
        assert page.locator("#benchmark-table").inner_text()==base
        ok("manual_hedge", {"frozen_hedge": frozen, "manual_hedge": "51%", "original": original,
                            "manual": manual, "frozen_metrics_equal": True, "benchmark_table_equal": True})
        ok("grid_and_benchmark",{"points":101,"term_combinations":15,"trace":trace["decision"],"frozen_benchmark_equal":True})
        ok("deep_link_history","Reload, back and forward retained the 51% manual preview")
        open_view(page,url,"scenarios",date=FIRST)
        assert page.locator('[data-status="RIGHTS_RESTRICTED"]').is_visible() and page.locator("#scenario").count()==0
        ok("public_restriction","Paired aggregate axes available, private scenario selector and numerics withheld")
        for label in (FIRST,OTHER):
            open_view(page,local,"overview",date=label)
            assert sampled[label]["periods"][0]["basis_mwh"] is not None
            section(page,"forecast")
            assert "Restricted" not in page.locator("#views").inner_text()
            section(page,"scenarios")
            path_id=sampled[label]["scenarios"]["paths"][-1]["id"]
            page.locator("#scenario").select_option(path_id)
            page.locator("#period").select_option(sampled[label]["periods"][-1]["utc"])
            page.locator('[data-action="negative"]').click()
            c=sampled[label]["scenarios"]["counterexample"]
            assert page.locator("#scenario").input_value()==c["scenario_id"] and page.locator("#period").input_value()==c["utc"]
            p=next(p for p in sampled[label]["scenarios"]["paths"] if p["id"]==c["scenario_id"])
            i=c["sp"]-1
            assert p["price_gbp_mwh"][i]<0
            for id in ("scenario-generation-chart","scenario-price-chart"):
                assert c["scenario_id"] in page.locator("#"+id).get_attribute("aria-label")
            page.locator("#exact-scenarios summary").click()
            cells=page.locator("#exact-scenarios tbody tr").nth(i).locator("th,td").all_inner_texts()
            vals=list(map(float,cells[1:]))
            assert vals==[p["generation_mwh"][i],p["price_gbp_mwh"][i],*[p["settlements"]["70"]["0.25"][k][i] for k in
                        ("contract_mwh","imbalance_mwh","cashout_gbp","revenue_gbp")]]
            assert abs(vals[4]-vals[1]*(vals[0]-vals[2]))<1e-8
            for s in ("decision","benchmarks","evidence"): section(page,s)
        ok("authorised_paired_workflows","Two historical origins. Checked shared IDs, shared UTC, signed negative price, basis, imbalance and cashflow against private exported bytes.")
        # Full keyboard journey, starting without pointer focus.
        page.set_viewport_size({"width":390,"height":844})
        page.goto(url)
        page.wait_for_selector("#views[data-state=ready]")
        def tab_to(selector):
            for _ in range(70):
                if page.evaluate("s=>document.activeElement.matches(s)",selector): return
                page.keyboard.press("Tab")
            raise AssertionError("Unreachable by Tab: "+selector)
        tab_to("#menu")
        assert page.locator("#menu").evaluate("e=>getComputedStyle(e).outlineStyle")!="none"
        page.keyboard.press("Enter")
        assert page.locator("#menu").get_attribute("aria-expanded")=="true"
        page.keyboard.press("Escape")
        assert page.locator("#menu").get_attribute("aria-expanded")=="false"
        page.keyboard.press("Enter")
        tab_to("#sections a[href*='/forecast']")
        page.keyboard.press("Enter")
        tab_to("#period")
        page.keyboard.press("End")
        assert page.locator("#period").input_value()==history[FIRST]["periods"][-1]["utc"]
        page.keyboard.press("Home");page.keyboard.press("ArrowRight")
        assert page.locator("#period").input_value()==history[FIRST]["periods"][1]["utc"]
        tab_to("details.values summary");page.keyboard.press("Space")
        assert page.locator("details.values[open] tbody tr").count()>0
        assert page.locator("#views").evaluate("e=>getComputedStyle(e).animationName")=="none"
        assert page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches")
        ok("keyboard_and_reduced_motion","Tab, visible focus, menu open/escape, section, Home/End/Right, exact table; reduced-motion media query active")
        cdp=page.context.new_cdp_session(page)
        page.set_viewport_size({"width":680,"height":450})
        cdp.send("Emulation.setPageScaleFactor",{"pageScaleFactor":2})
        assert page.evaluate("visualViewport.scale")==2
        checked_reflow(page)
        cdp.send("Emulation.setPageScaleFactor",{"pageScaleFactor":1})
        for screen in SCREENS:
            open_view(page,url,screen,date=OTHER)
            checked_reflow(page)
        ok("zoom","Measured Chromium visual viewport scale 2.0 and tested 680 CSS-pixel reflow for a 1360-pixel desktop on every route.")
        # No fixtures or old values when a request fails.
        for fault,code in (("missing","ARTIFACT_MISSING"),("corrupt","ARTIFACT_HASH_MISMATCH")):
            p=browser.new_page()
            pattern="**/days/"+FIRST+".json"
            p.route(pattern,lambda r:r.fulfill(status=404,body="missing") if fault=="missing" else r.fulfill(status=200,body="{}"))
            open_view(p,url,"overview",code.lower(),date=FIRST)
            assert p.locator("[data-status="+code+"]").is_visible() and p.locator("#overview-chart").count()==0
            p.unroute(pattern);p.locator('[data-action="retry"]').click()
            p.wait_for_selector("#views[data-state=ready]")
            p.close()
            ok(fault,"Explicit state; affected values withheld; retry loaded frozen case")
        p=browser.new_page();held=[]
        p.route("**/days/"+FIRST+".json",lambda r:held.append(r))
        p.goto(url,wait_until="domcontentloaded")
        p.wait_for_timeout(150)
        assert held and p.locator("#views").get_attribute("aria-busy")=="true" and p.locator("#overview-chart").count()==0
        held[0].continue_();p.wait_for_selector("#views[data-state=ready]");p.close()
        ok("loading","Delayed genuine response marked busy with values withheld")
        for d,code in (("2025-10-30","NO_ELIGIBLE_DATE"),("2026-07-09","ELIGIBLE_NOT_BUNDLED")):
            open_view(page,url,"forecast",code.lower(),date=d)
            assert page.locator("[data-status="+code+"]").is_visible() and page.locator("#distribution-chart").count()==0
        ok("excluded_and_unbundled","Both reasons distinguished; no fixture fallback")
        for code,changed_day,fn in (("stale",False,lambda i:i.update(status="stale")),("stale_revision",True,lambda d:d.update(study_revision="prior-test-revision"))):
            with origin(modified_fixture(public,fn,changed_day)) as stale:
                open_view(page,stale,"overview",code,date=FIRST)
                assert ("stale" in page.locator("#views").inner_text().lower() or "archiv" in page.locator("#views").inner_text().lower())
                assert bool(page.locator("#overview-chart").count()) == (not changed_day)
        with origin(modified_fixture(public,lambda d:d.update(schema="isobar.day/99"),True)) as wrong:
            open_view(page,wrong,"forecast","unsupported_schema",date=FIRST)
            assert page.locator("#distribution-chart").count()==0
        ok("unsupported_version","Conflicting schema withheld in otherwise intact, hash-verified QA edition")
        ok("stale_records","Archival status visible; conflicting day revision withheld in correctly rehashed QA replicas")
        with tempfile.TemporaryDirectory() as td:
            for access,files in (("public",public),("authorised",private)):
                filename=Path(td,access+".html")
                filename.write_bytes(standalone(files))
                p=browser.new_page()
                http=[]
                p.on("request",lambda r:http.append(r.url) if r.url.startswith(("http:","https:")) else None)
                for screen in SCREENS: open_view(p,filename.as_uri(),screen,date=FIRST)
                assert not http
                p.close()
        ok("offline_local_files","All six routes worked in both double-clickable HTML editions with zero HTTP requests.")
        if not args.no_video:
            ctx=browser.new_context(viewport={"width":1120,"height":780},record_video_dir=str(out/"video"),
                                    record_video_size={"width":960,"height":668},reduced_motion="reduce")
            p=ctx.new_page()
            open_view(p,url,"overview",date=FIRST,period=trace["utc"])
            for s in SCREENS:
                if s == "evidence":
                    p.get_by_role("link", name="Trace the held-out result").click()
                    p.wait_for_selector(".trace-source a")
                elif s != "overview":
                    section(p, s)
                if s=="decision": hedge(p,51)
                if s=="forecast":p.locator("#period").select_option(trace["utc"])
                p.wait_for_timeout(2000)
                if s == "forecast":
                    p.get_by_role("link", name="Trace the forecast value").click()
                    p.locator(".trace-source a").scroll_into_view_if_needed()
                    p.wait_for_timeout(2000)
            vid=p.video
            ctx.close()
            vid.save_as(str(out/"walkthrough.webm"))
        assert not errors,errors
        ok("page_errors",0)
    report={"status":"PASS","browser":"Chromium "+version,"public_manifest_sha256":json.loads(public["data/release.json"])["sha256"],
            "local_manifest_sha256":json.loads(private["data/release.json"])["sha256"],"checks":checks,
            "actual_browser":True,"counterexample_class":"simulated negative price in precommitted joint scenarios",
            "screenshots":{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(shots.glob("*.webp"))}}
    (out/"browser-results.json").write_text(json.dumps(report,sort_keys=True,indent=2)+"\n")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-data",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--no-video",action="store_true")
    main(parser.parse_args())
