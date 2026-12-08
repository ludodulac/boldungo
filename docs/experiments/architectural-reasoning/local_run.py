"""Run a local model on the fixed set of photos and compile its structured proposal."""
from argparse import ArgumentParser
import importlib.util
import json
from pathlib import Path
import secrets
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic,sleep

from PIL import Image,ImageOps,ImageDraw
from brickhouse.vision.local_assembly_review import LoopbackVLM, thumbnail
from brickhouse.vision.multimodal_program import IMAGE_PROMPT, REVIEW_PROMPT, decode, normalize
from brickhouse.vision.architectural_program import execute_program
from brickhouse.vision.building_mass import write_obj

old=Path(__file__).resolve().parents[1]/"assembly-vision/local_benchmark.py"
hook=importlib.util.spec_from_file_location("local_benchmark",old)
m=importlib.util.module_from_spec(hook);hook.loader.exec_module(m)


def contact(paths,destination, *, labels=None,cols=3, tile=384):
    sheet=Image.new("RGB",(cols*tile,((len(paths)+cols-1)//cols)*tile),"#e0e9e9")
    draw=ImageDraw.Draw(sheet)
    for i, p in enumerate(paths):
        x,y=i%cols*tile,i//cols*tile
        with Image.open(p) as raw:
            im=ImageOps.exif_transpose(raw).convert("RGB")
            im.thumbnail((tile-8,tile-25))
            sheet.paste(im,(x+(tile-im.width)//2,y+20+(tile-22-im.height)//2))
            draw.text((x+8,y+5),labels[i] if labels else str(i+1),fill=(5,10,20),stroke_width=0)
    sheet.save(destination,quality=88)
    return destination


def command(o,key):
    return [str(o.runtime.resolve()),"-m",str(o.weights.resolve()),"--mmproj",str(o.projector.resolve()),
            "--host","127.0.0.1","--port",str(o.port),"--api-key",key,"-t",str(o.threads),
            "-np","1","-ngl","0","-c","4096","-lv","2"]


def bounded_plan(client,photo):
    props={
        "d":{"type":"number"},"h":{"type":"number"},
        "roof":{"type":"string","enum":["flat","gable","hip","unknown"]},
        "axis":{"type":"string","enum":["x","y","unknown"]},
        "rise":{"type":"number"},"front":{"type":"integer"},
        "roof_cue":{"type":"string"},"gap_cue":{"type":"string"},
    }
    schema={"type":"object","properties":props,"required":list(props),"additionalProperties":False}
    prompt=("Interpret only the building in these five numbered photos. Use relative proportions: "
            "facade width=1. d and h are relative depth and height to the eave, rise is relative roof height. "
            "Use 0 for an unknown number. Use x if roof ridge is parallel to the chosen front face, y if perpendicular. "
            "front is the photo number showing that chosen face. Say what roof edge is seen and where the building leaves empty space."
            " Write very short cues; say unknown if obscured. Never infer units or a hidden wing.")
    raw,sec=client.ask(prompt,[photo],max_tokens=260,
                       response_format={"type":"json_schema","json_schema":{"name":"roof_evidence","strict":True,"schema":schema}})
    try:
        row=decode(raw)
        p=row.get("front")
        row={"obs":[{"v":p,"k":k,"n":row[field]} for field,k in (("roof_cue","roof"),("gap_cue","space"))
                    if isinstance(row.get(field),str) and row[field].casefold()!="unknown"],
             "plan":{**row,"openings":[],"works":[]}}
    except ValueError:
        row=None
    return raw,sec,row


def run(o):
    out=o.output
    out.mkdir(parents=True,exist_ok=True)
    key=secrets.token_hex(24)
    result={"weights":o.weights.name,"projector":o.projector.name,"tile":o.tile,"max_side":o.max_side,"cases":[]}
    with (out/"server.log").open("w") as log, TemporaryDirectory() as tmp:
        proc=subprocess.Popen(command(o,key),stdout=log,stderr=subprocess.STDOUT)
        try:
            start=monotonic()
            while not m.healthy(o.port,key):
                if proc.poll() is not None or monotonic()-start>60:
                    raise RuntimeError("local model did not start")
                sleep(.25)
            client=LoopbackVLM(o.port,key,timeout=235)
            for directory in o.cases:
                dest=out/directory.parent.name
                dest.mkdir(exist_ok=True)
                paths=[directory/f"{i}.jpg" for i in range(1,6)]
                if not all(p.is_file() for p in paths):
                    raise FileNotFoundError("file set must contain all five ordered RGB views")
                photos=contact(paths,Path(tmp)/"photos.jpg",tile=o.tile)
                photo=thumbnail(photos,max_side=o.max_side)
                if o.describe:
                    prompt=("Five photos of one house. Do not name it. Answer in five numbered short lines: "
                            "1. Roof shape and direction. 2. Relative height and footprint. "
                            "3. Main openings: face and position. 4. An attached work and what supports it. "
                            "5. A gap that should stay open, with the photo number that shows it. "
                            "Say 'unknown' where ambiguous; no metres. Then propose one geometrical construction.")
                    answer,sec=client.ask(prompt,[photo],max_tokens=260)
                    record={"id":directory.parent.name,"description":answer,"seconds":sec}
                elif o.review:
                    rendered=o.review/directory.parent.name/"renders"
                    r=[rendered/f"model-{i}.png" for i in (1,2,3)]
                    preview=contact(r,Path(tmp)/"renders.jpg",labels=["R1","R2","R3"], tile=o.tile)
                    answer, sec=client.ask(REVIEW_PROMPT,[photo,thumbnail(preview,max_side=o.max_side)],max_tokens=260)
                    record={"id":directory.parent.name,"review":answer,"seconds":sec}
                else:
                    prompt=IMAGE_PROMPT
                    if o.retry:
                        prompt += "\nYour last output did not have machine-readable fields. Start with { and produce only the compact JSON."
                    parsed=None
                    if o.compact:
                        answer,sec,parsed=bounded_plan(client,photo)
                    else:
                        answer,sec=client.ask(prompt,[photo],max_tokens=o.tokens)
                    record={"id":directory.parent.name,"seconds":sec,"answer":answer,"compiled":False}
                    try:
                        program,warnings=normalize(parsed if parsed is not None else decode(answer))
                        (dest/"program.json").write_text(json.dumps(program,indent=2)+"\n")
                        record["warnings"]=warnings
                        build=execute_program(program)
                        model=build["stages"][-1]["model"]
                        record.update(compiled=True,meshes=len(model["meshes"]),apertures=len(model["openings"]),
                                      work_count=len(program["house"]["works"]))
                        (dest/"model.json").write_text(json.dumps(model,indent=2)+"\n")
                        write_obj(model,dest/"model.obj")
                    except (ValueError,TypeError,KeyError,IndexError) as e:
                        record["error"]=str(e)
                result["cases"].append(record)
                (out/"results.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
                print(record["id"],record["seconds"],record.get("error",""),flush=True)
        finally:
            proc.terminate()
            try: proc.wait(timeout=12)
            except subprocess.TimeoutExpired: proc.kill();proc.wait()


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for name in ("runtime","weights","projector","output"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--review",type=Path)
    p.add_argument("--describe",action="store_true")
    p.add_argument("--retry",action="store_true")
    p.add_argument("--compact",action="store_true")
    p.add_argument("--max-side",type=int,default=800)
    p.add_argument("--tile",type=int,default=350)
    p.add_argument("--tokens",type=int,default=520)
    p.add_argument("--threads",type=int,default=2)
    p.add_argument("--port",type=int,default=19531)
    p.add_argument("cases",type=Path,nargs="+")
    run(p.parse_args())
