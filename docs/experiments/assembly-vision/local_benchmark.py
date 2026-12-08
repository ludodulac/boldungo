"""Replay a manifest of photo/render comparisons entirely on this machine.

Runtime and weights must already be present. The manifest contains local
paths; keep private manifests and out files outside the Git checkout.
"""
from argparse import ArgumentParser
import http.client
import json
from pathlib import Path
import secrets
import subprocess
from time import monotonic, sleep

from brickhouse.vision.local_assembly_review import LoopbackVLM, compare_views, thumbnail


def healthy(port, key):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        conn.request("GET", "/health", headers={"Authorization": "Bearer " + key})
        resp = conn.getresponse()
        return resp.status == 200 and json.loads(resp.read(1200)).get("status") == "ok"
    except (OSError, ValueError, http.client.HTTPException):
        return False
    finally:
        conn.close()


def benchmark(a):
    rows = json.loads(a.cases.read_text())
    if not isinstance(rows, list) or not rows or len(rows) > 40:
        raise ValueError("benchmark must include one to forty cases")
    key = secrets.token_hex(24)
    start = monotonic()
    with a.output.with_suffix(".server.log").open("w") as log:
        proc = subprocess.Popen([str(a.runtime.resolve()), "-m", str(a.weights.resolve()),
                                "--mmproj", str(a.projector.resolve()), "--host", "127.0.0.1",
                                "--port", str(a.port), "--api-key", key, "-t", str(a.threads),
                                "-np", "1", "-ngl", "0", "-c", str(a.context), "-lv", "2"],
                                stdout=log, stderr=subprocess.STDOUT)
        try:
            while not healthy(a.port, key):
                if proc.poll() is not None or monotonic()-start > 40:
                    raise RuntimeError("local model did not start")
                sleep(.25)
            client = LoopbackVLM(a.port, key, timeout=180)
            results = {"runtime": a.runtime_tag, "weights": a.weights.name,
                       "projector": a.projector.name, "threads": a.threads, "max_side": a.max_side,
                       "context": a.context, "startup_s": round(monotonic()-start,3),
                       "ab_cases": [], "open_cases": []}
            for row in rows:
                refs = [a.cases.parent / path for path in row["photos"]]
                if "open_prompt" in row:
                    raw, sec = client.ask(row["open_prompt"], [thumbnail(p, max_side=a.max_side) for p in refs], max_tokens=170)
                    results["open_cases"].append({"id": row["id"], "raw": raw, "seconds": sec})
                else:
                    entry = compare_views(client, refs, a.cases.parent/row["first"], a.cases.parent/row["second"],
                                          feature=row["feature"], max_side=a.max_side)
                    entry["id"] = row["id"]
                    entry["expected"] = row["expected"]
                    entry["pick_correct"] = bool(entry["proposal"]) and entry["proposal"]["pick"] == row["expected"]
                    results["ab_cases"].append(entry)
                a.output.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")
                print(row["id"], flush=True)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for x in ("runtime", "weights", "projector", "cases", "output"):
        p.add_argument("--"+x, required=True, type=Path)
    p.add_argument("--runtime-tag", default="local")
    p.add_argument("--port", type=int, default=19521)
    p.add_argument("--threads", type=int, default=2)
    p.add_argument("--max-side", type=int, default=672)
    p.add_argument("--context", type=int, default=6144)
    benchmark(p.parse_args())
