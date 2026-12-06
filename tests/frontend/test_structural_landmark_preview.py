"""Reproduce actual WebGL before/after renders from one locked set of viewpoints."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import hashlib
import json
import os
from pathlib import Path
import threading
from urllib.parse import urlencode, urlparse

import pytest
from scripts.benchmark_real_landmarks import ROOT, BENCH, experiment


def test_real_house_structural_before_after(tmp_path):
    pytest.importorskip("cv2")
    playwright=pytest.importorskip("playwright.sync_api")
    package=os.environ.get("BOLDUNGO_THREE_JS_DIR")
    chrome=os.environ.get("BOLDUNGO_CHROMIUM")
    if not package or not chrome:
        pytest.skip("Optional Chromium and local Three.js are required.")
    serve=ROOT/"frontend"
    candidate,report,_=experiment()
    candidate_bytes=json.dumps(candidate).encode()
    original="/benchmarks/real-house-5/materialized-scene-v0.2.json"
    h0=hashlib.sha256((BENCH/"materialized-scene-v0.2.json").read_bytes()).hexdigest()
    h1=hashlib.sha256(candidate_bytes).hexdigest()
    output=Path(os.environ.get("BOLDUNGO_LANDMARK_ARTIFACTS",tmp_path))
    output.mkdir(parents=True,exist_ok=True)

    class Handler(SimpleHTTPRequestHandler):
        def log_message(self,*_): pass

        def do_GET(self):
            if self.path=="/candidate-landmarks.json":
                self.send_response(200)
                self.send_header("Content-Type","application/json")
                self.end_headers()
                self.wfile.write(candidate_bytes)
            else:
                super().do_GET()

    server=ThreadingHTTPServer(("127.0.0.1",0),partial(Handler,directory=serve))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    try:
        with playwright.sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True,executable_path=chrome,
                args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
            context=browser.new_context(viewport={"width":920,"height":700},device_scale_factor=1)
            prefix="/npm/three@0.185.0/"
            def three(route):
                url=urlparse(route.request.url)
                if not url.path.startswith(prefix):
                    route.abort()
                    return
                root=Path(package).resolve()
                path=(root/url.path.removeprefix(prefix)).resolve()
                if not path.is_relative_to(root) or not path.is_file():
                    route.abort()
                else:
                    route.fulfill(path=path,content_type="application/javascript",
                                  headers={"Access-Control-Allow-Origin":"*"})
            context.route("https://cdn.jsdelivr.net/**",three)
            page=context.new_page()
            page.add_init_script("""if(window.parent===window) addEventListener('message',e=>{
                if(e.origin===location.origin && e.data?.type==='boldungo-architecture-comparison') window.latest=e.data;
              });""")
            base=f"http://127.0.0.1:{server.server_port}"
            page.goto(base+"/architecture-photo-comparison.html")
            rows={}
            for name,scene_sha,src,view,detail,roof in (
                        ("front-before",h0,original,"front",False,False),("front-after",h1,"/candidate-landmarks.json","front",False,False),
                        ("rear-before",h0,original,"left-oblique",False,False),("rear-after",h0,original,"left-oblique",True,False),
                        ("gable-before",h0,original,"front",False,False),("gable-after",h0,original,"front",False,True),
                        ("gable-oblique-before",h0,original,"perspective",False,False),
                        ("gable-oblique-after",h0,original,"perspective",False,True)):
                params=urlencode(dict(mode="photo-comparison",scene=src,sha256=scene_sha,view=view,structure=int(detail),roofJunction=int(roof)))
                page.evaluate("""url=>{document.body.innerHTML='';const f=document.createElement('iframe');
                  f.style='width:880px;height:660px;border:0';f.src=url; document.body.append(f);window.latest=null;}""",
                  "/scene-viewer.html?"+params)
                page.wait_for_function("window.latest?.status==='rendered'",timeout=20000)
                rows[name]=page.evaluate("window.latest")
                png=page.frame_locator("iframe").locator("canvas").screenshot(path=output/f"{name}.png")
                assert len(png)>1600
            for view in ("front","rear","gable","gable-oblique"):
                a,b=(rows[view+"-"+phase] for phase in ("before","after"))
                assert a["cameraPosition"]==b["cameraPosition"] and a["cameraTarget"]==b["cameraTarget"]
                assert a["geometrySha256"]!=b["geometrySha256"]
            assert rows["front-before"]["meshes"]==rows["front-after"]["meshes"]
            platforms={r["id"]:r for r in rows["rear-before"]["platformSurfaces"]}
            assert platforms["platform-massive-1"]["top"]==pytest.approx(2.30)
            assert platforms["platform-massive-1"]["bottom"]==pytest.approx(2.12)
            assert platforms["platform-timber-1"]["top"]==pytest.approx(2.10)
            assert len(rows["rear-after"]["displayedParapets"])==4
            assert rows["rear-before"]["sceneSha256"]==rows["rear-after"]["sceneSha256"]
            from scripts.benchmark_functional_junctions import experiment as junctions
            expected=junctions()["roof_mesh_check"]
            for view in ("gable","gable-oblique"):
                a,b=(rows[view+"-"+phase] for phase in ("before","after"))
                assert a["sceneSha256"]==b["sceneSha256"]==h0
                assert not a["roofJunctions"] and b["roofJunctions"][0]["closedWallFaces"]==2
                assert b["triangles"]==a["triangles"]+2
                r=b["roofJunctions"][0]
                assert r["wallZ"]==pytest.approx(expected["wall_z"])
                assert r["ridgeZ"]==pytest.approx(expected["ridge_z"])
                assert r["outerEaveZ"]==pytest.approx(expected["outer_eave_z"])
            page.goto(base+"/architecture-photo-comparison.html?roofJunction=1")
            page.wait_for_function("window.latest?.roofJunctions?.length===1",timeout=20000)
            (output/"renders.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2))
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
