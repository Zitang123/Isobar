"""Build the static journal from a verified read-only dataset and local UI assets."""
from __future__ import annotations

import argparse
import base64
import functools
import hashlib
import json
import tempfile
import zipfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath

PHASE = Path(__file__).resolve().parent
SITE = PHASE / "site"
ASSETS = ("index.html", "journal.css", "charts.js", "journal.js")
BASE = "dadd0331f70d89ddde1cb6325a77ec411e24d975"


def digest(b):
    return hashlib.sha256(b).hexdigest()


def require(value, message):
    if not value:
        raise ValueError(message)


def checked_data(root, access):
    files = {}

    def blob(name, expected=None, size=None):
        path = PurePosixPath(name)
        require(not path.is_absolute() and ".." not in path.parts and path.suffix==".json", "Invalid reference")
        full = root.joinpath(*path.parts)
        require(full.resolve().is_relative_to(root.resolve()) and not full.is_symlink(), "Escaping artifact")
        raw = full.read_bytes()
        require(expected is None or digest(raw)==expected, "Artifact hash mismatch: "+name)
        require(size is None or len(raw)==size, "Artifact length mismatch: "+name)
        files["data/"+name] = raw
        return json.loads(raw, parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))

    def follow(ref):
        return blob(ref["path"],ref["sha256"],ref["bytes"])

    anchor = blob("release.json")
    catalog = blob(anchor["manifest"],anchor["sha256"])
    require(catalog["schema"]=="isobar.catalog/1" and catalog["modes"]==[access], "Wrong access mode")
    require(len(catalog["runs"])==1,"Expected exactly one frozen run")
    index = follow(catalog["runs"][0]["index"])
    require(index["schema"]=="isobar.replay/1" and index["study_revision"]==BASE and index["access"]==access,
            "Unqualified catalogue or access mode")
    follow(index["provenance"])
    bench = follow(index["benchmarks"])
    require(bench["days"]==365 and len(bench["policies"])==5 and bench["status"]=="inconclusive", "Benchmark mismatch")
    for dayref in index["dates"]:
        day = follow(dayref["artifact"])
        require(day["date"]==dayref["date"] and day["date"] in index["eligible_dates"] and
                day["run_id"]==index["run_id"] and day["study_revision"]==BASE, "Day outside release")
        require(day["evidence_class"]=="simulated_forecast" and len(day["periods"])==dayref["periods"],"Wrong day scope")
        if access=="public":
            require(day["basis_access"]=="restricted" and all(p["basis_mwh"] is None for p in day["periods"])
                    and day["scenarios"]["access"]=="restricted" and day["scenarios"]["paths"]==[]
                    and day["scenarios"]["counterexample"] is None, "Restricted values in public release")
            public_keys={"periods","decision","scenarios","scope","schema","basis_access","run_id","study_revision",
                         "methodology","snapshot_utc","predictors_sha256","date","cutoff_utc","model","evidence_class",
                         "scenario_summary","asof_proof","sources","assumptions","quantile_method"}
            require(set(day)<=public_keys, "Unreviewed public day property")
    all_files={p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    require(all_files=={k.removeprefix("data/") for k in files}, "Unreferenced file in data root")
    if access=="public":
        forbidden = {"weights","raw_body","signal_mw","targets","P_gbp_mwh","G_mwh","donor_indices",
                     "cashout_gbp","imbalance_mwh","generation_mwh","price_gbp_mwh","settlements"}
        def walk(node):
            if isinstance(node,dict):
                require(not forbidden.intersection(node),"Restricted property")
                for val in node.values(): walk(val)
            elif isinstance(node,list):
                for val in node: walk(val)
        for data in files.values(): walk(json.loads(data))
    return files, anchor["sha256"]


def build(root, access):
    files, manifest = checked_data(root,access)
    for name in ASSETS:
        files[name]=(SITE/name).read_bytes()
    html=files["index.html"].decode()
    require(html.count("__MANIFEST_SHA256__")==1,"Missing HTML trust anchor")
    html=html.replace("__MANIFEST_SHA256__",manifest)
    files["index.html"]=html.encode()
    return files


def standalone(files):
    html=files["index.html"].decode()
    data={k:base64.b64encode(b).decode() for k,b in files.items() if k.startswith("data/")}
    css=files["journal.css"].decode()
    html=html.replace('<link rel="stylesheet" href="./journal.css">','<style>'+css+'</style>')
    embedded='<script>window.ISOBAR_FILES='+json.dumps(data,separators=(",",":"))+';</script>'
    for name in ("charts.js","journal.js"):
        code=files[name].decode()
        require("</script" not in code.lower(), "Unsafe inline script delimiter")
        tag=f'<script src="./{name}" defer></script>'
        require(tag in html,"Unrecognised static entry script")
        html=html.replace(tag,(embedded if name=="charts.js" else "")+"<script>"+code+"</script>")
    require('src="./' not in html and 'href="./journal.css"' not in html, "Standalone has an unresolved asset")
    return html.encode()


def pack(files):
    from io import BytesIO
    buffer=BytesIO()
    with zipfile.ZipFile(buffer,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for name,body in sorted(files.items()):
            info=zipfile.ZipInfo(name,(2026,12,2,0,0,0))
            info.external_attr=0o100644<<16
            z.writestr(info,body,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    with zipfile.ZipFile(buffer) as z:
        require(z.testzip() is None and set(z.namelist())==set(files), "ZIP inventory mismatch")
        for k,v in files.items():
            require(z.read(k)==v,"Packed bytes differ")
    return buffer.getvalue()


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("package","serve","offline"))
    cli.add_argument("--private-data",type=Path,help="Authorised local projection directory")
    cli.add_argument("--output",type=Path)
    cli.add_argument("--port",type=int,default=4315)
    args=cli.parse_args()
    access="local" if args.private_data else "public"
    root=args.private_data or SITE/"data"
    files=build(root,access)
    if args.action=="serve":
        with tempfile.TemporaryDirectory() as folder:
            for name,body in files.items():
                p=Path(folder,name)
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_bytes(body)
            handler=functools.partial(SimpleHTTPRequestHandler,directory=folder)
            with ThreadingHTTPServer(("127.0.0.1",args.port),handler) as server:
                print(f"ISOBAR {access} replay http://127.0.0.1:{server.server_port}/",flush=True)
                server.serve_forever()
        return
    if args.action=="offline":
        require(args.output,"Choose an HTML output path")
        if access=="local":
            require(not args.output.resolve().is_relative_to(PHASE.resolve()),"Private output must remain outside the public deliverables")
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_bytes(standalone(files))
        if access=="local": args.output.chmod(0o600)
        return
    require(access=="public","The distribution package accepts public-safe data only")
    out=args.output or PHASE/"preview"
    out.mkdir(parents=True,exist_ok=True)
    artifacts={"Decision-Journal.html":standalone(files),"ISOBAR-Phase-5-static.zip":pack(files)}
    for name,data in artifacts.items():
        (out/name).write_bytes(data)
    inventory={"revision":BASE,"access":"public","sha256":{k:digest(b) for k,b in sorted(files.items())},
               "distribution":{k:{"sha256":digest(b),"bytes":len(b)} for k,b in artifacts.items()}}
    (out/"inventory.json").write_text(json.dumps(inventory,indent=2,sort_keys=True)+"\n")
    print(len(files),"verified site files;",*(v["sha256"] for v in inventory["distribution"].values()))


if __name__=="__main__":
    main()
