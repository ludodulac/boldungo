"""Five-photo architecture browser experiment without LEGO or live CDN requests."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import pytest

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
BENCH = FRONTEND / "benchmarks/real-house-5"
CONFIG = BENCH / "architecture-photo-comparison.json"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_reference_and_five_view_hints_pin_the_actual_source_bytes():
    cfg = json.loads(CONFIG.read_text())
    scene = BENCH / cfg["scene"]["path"]
    assert cfg["scene"]["sha256"] == digest(scene)
    scene_json = json.loads(scene.read_text())
    photos = {row["photo_index"]: row for row in json.loads((BENCH / cfg["photo_manifest"]).read_text())["photos"]}
    aliases = {row["photo_id"]: row for row in json.loads((BENCH / "scene-v2-test/manifest.json").read_text())["photos"]}
    assert len(photos) == 5
    assert {row["photo_index"] for row in cfg["views"]} == set(photos)
    for view in cfg["views"]:
        canonical = photos[view["photo_index"]]
        alias = aliases[view["capture_id"]]
        assert digest(BENCH / canonical["path"]) == canonical["sha256"]
        assert digest(BENCH / "scene-v2-test" / alias["file"]) == canonical["sha256"]
    assert scene_json["volumes"][0]["width"]["value"] == 7.2
    assert cfg["reference_measurements"][0]["metres"] == 9.3
    assert all(v["source"]["kind"] == "inferred" for v in scene_json["volumes"][0].values()
               if isinstance(v, dict) and "source" in v)


def test_same_architecture_is_drawn_in_five_distinct_browser_views(tmp_path):
    browser_sync = pytest.importorskip("playwright.sync_api")
    # Explicit fixture keeps the regular test suite independent of the CDN.
    package_path = os.environ.get("BOLDUNGO_THREE_JS_DIR")
    if not package_path:
        pytest.skip("Set BOLDUNGO_THREE_JS_DIR to the Three.js 0.185.0 package for real WebGL rendering")
    package = Path(package_path)
    assert json.loads((package / "package.json").read_text())["version"] == "0.185.0"
    browser_path = os.environ.get("BOLDUNGO_CHROMIUM") or shutil.which("chromium")
    artifacts = Path(os.environ.get("BOLDUNGO_COMPARISON_ARTIFACTS", "") or tmp_path)
    artifacts.mkdir(parents=True, exist_ok=True)

    class Handler(SimpleHTTPRequestHandler):
        def log_message(self, *_):
            pass

    cfg = json.loads(CONFIG.read_text())
    photos = {row["photo_index"]: row for row in json.loads((BENCH / cfg["photo_manifest"]).read_text())["photos"]}
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=FRONTEND))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with browser_sync.sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, executable_path=browser_path, args=[
                "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
            ])
            context = browser.new_context(viewport={"width": 1340, "height": 1000}, device_scale_factor=1)
            prefix = "/npm/three@0.185.0/"

            def route_three(route):
                request_path = urlparse(route.request.url).path
                if not request_path.startswith(prefix):
                    route.abort()
                    return
                relative = request_path.removeprefix(prefix)
                root = package.resolve()
                source = (root / relative).resolve()
                if not source.is_relative_to(root) or not source.is_file():
                    route.abort()
                    return
                route.fulfill(path=source, content_type="application/javascript",
                              headers={"Access-Control-Allow-Origin": "*"})

            context.route("https://cdn.jsdelivr.net/**", route_three)
            page = context.new_page()
            page.add_init_script("""
                window.__boldungoExperiment = [];
                addEventListener('message', e => {
                  if (e.origin === location.origin && e.data?.type === 'boldungo-architecture-comparison')
                    window.__boldungoExperiment.push(e.data);
                });
            """)
            url = f"http://127.0.0.1:{server.server_port}/architecture-photo-comparison.html"
            page.goto(url)
            runs = []
            for view in cfg["views"]:
                index = view["photo_index"]
                if index != 1:
                    page.locator("#view-buttons button").nth(index - 1).click()
                page.wait_for_function(
                    """preset => {
                      const s = document.querySelector('#comparison-status').dataset;
                      return s.state === 'rendered' && s.view === preset;
                    }""", arg=view["preset"], timeout=25000,
                )
                report = page.evaluate("window.__boldungoExperiment.at(-1)")
                assert report["sceneSha256"] == cfg["scene"]["sha256"]
                assert report["meshes"] > 0 and report["triangles"] > 0 and report["drawCalls"] > 0
                assert page.locator("#photo").evaluate("img => img.complete && img.naturalWidth > 0")
                canvas = page.frame_locator("#scene-view").locator("canvas")
                screen = canvas.screenshot(path=artifacts / f"view-{index:02}.png")
                assert len(screen) > 1600
                page.locator(".pair").screenshot(path=artifacts / f"comparison-{index:02}.png")
                runs.append({
                    **{k: report[k] for k in ("sceneId", "sceneSha256", "geometrySha256", "view", "meshes", "triangles",
                                               "drawCalls", "cameraPosition", "cameraTarget", "omittedClasses")},
                    "photo_index": index,
                    "photo_sha256": photos[index]["sha256"],
                    "render_png_sha256": hashlib.sha256(screen).hexdigest(),
                })
            assert len({r["geometrySha256"] for r in runs}) == 1
            assert len({tuple(r["cameraPosition"]) for r in runs}) == 5
            assert len({r["render_png_sha256"] for r in runs}) == 5
            assert len({(r["meshes"], r["triangles"]) for r in runs}) == 1
            assert "7,2 m" in page.locator("#evidence").inner_text()
            assert "9,3 m" in page.locator("#evidence").inner_text()
            assert "2,1 m" in page.locator("#evidence").inner_text()
            page.set_viewport_size({"width": 390, "height": 844})
            before, after = page.locator(".pair figure").nth(0).bounding_box(), page.locator(".pair figure").nth(1).bounding_box()
            assert before and after and after["y"] > before["y"]
            context.route("**/materialized-scene-v0.2.json", lambda route: route.fulfill(body="tampered", status=200))
            page.locator("#view-buttons button").first.click()
            page.wait_for_function("document.querySelector('#comparison-status').dataset.state === 'error'")
            assert "Empreinte de scène inattendue" in page.locator("#comparison-status").text_content()
            context.unroute("**/materialized-scene-v0.2.json")
            context.route("**/02-original.jpg", lambda route: route.fulfill(body="other", status=200))
            page.locator("#view-buttons button").nth(1).click()
            page.wait_for_function("document.querySelector('#comparison-status').dataset.state === 'error'")
            assert "Empreinte de photo inattendue" in page.locator("#comparison-status").text_content()
            (artifacts / "report.json").write_text(json.dumps({
                "browser": browser.version,
                "photo_count": len(runs),
                "calibration": "none — direction hints; no pixel error asserted",
                "reference_difference_m": round(9.3 - 7.2, 2),
                "views": runs,
            }, indent=2) + "\n")
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
