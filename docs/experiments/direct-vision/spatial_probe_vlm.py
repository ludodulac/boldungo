"""Public-only matched visual test for spatial relations in a local VLM."""
import argparse
import importlib.util
import json
from pathlib import Path
import secrets
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic,sleep

from PIL import Image,ImageDraw,ImageOps
from brickhouse.vision.local_assembly_review import LoopbackVLM, thumbnail

base=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('offline_runtime',base/'assembly-vision/local_benchmark.py')
runtime=importlib.util.module_from_spec(spec);spec.loader.exec_module(runtime)

PROMPT = """The input lists a source photograph and one geometrical 3D rendering of a hypothesis, in that order.
Focus only on {target}. Answer four brief numbered lines, with explicit subjects:
1. PHOTO: what is in front, what is behind, what is underneath? Cite one specific visible cue.
2. RENDER: state the same relations. Which visible surfaces or clear spaces actually differ?
3. EDIT: what whole component or solid/void relation should be changed? Or say none or insufficient evidence.
4. UNKNOWN: what cannot be inferred reliably? Do not invent hidden geometry, depths, measurements or structural loads.
Ignore styling. A dark patch alone is not proof of a void. If camera, crop or occlusion prevents comparison, say so."""
PHOTO_ONLY = """These are different photographs of the SAME residence. Focus on {target}.
In at most 130 words, describe (1) which surfaces meet, (2) their orientation relative to each other, (3) what rests on what if visible,
(4) which space is actually open and from which side. Cite photos by their numbers on the raster.
Give one geometrical instruction and one thing you cannot see. No assumed hidden walls or measured dimensions."""

def load_panel(file,number,limit):
    with Image.open(file) as raw:
        im=ImageOps.exif_transpose(raw).convert('RGB');im.thumbnail((limit,limit),Image.Resampling.LANCZOS)
    panel=Image.new("RGB",(im.width,im.height+18),"#f2f5f4");panel.paste(im,(0,18))
    ImageDraw.Draw(panel).text((4,2),str(number),fill="#11272b")
    return panel

def rasters(paths, mode, size, tmp, *, matched=False):
    cols=2
    # Match the input pixels of the panels between modes before a contact
    # sheet is constructed. For five images keep enough space for labels.
    rows=(len(paths)+cols-1)//cols
    if matched:
        size=min(size,1024//max(cols,rows)-18)
    panels=[load_panel(p,i,size) for i,p in enumerate(paths,1)]
    if mode=='sheet':
        w=max(i.width for i in panels);h=max(i.height for i in panels)
        result=Image.new('RGB',(cols*w,((len(paths)+cols-1)//cols)*h),"#dfe8e8")
        for i,p in enumerate(panels): result.paste(p,((i%cols)*w,(i//cols)*h))
        p=tmp/'sheet.jpg';result.save(p,quality=91);return [thumbnail(p,max_side=min(1024,max(result.size)))]
    result=[]
    for i,img in enumerate(panels):
        p=tmp/f'{i}.jpg';img.save(p,quality=91)
        result.append(thumbnail(p,max_side=min(1024,max(img.size))))
    return result


def execute(args):
    inputs=json.loads(args.cases.read_text())
    if not isinstance(inputs,list) or not 1<=len(inputs)<=16:
        raise ValueError("use a short list of explicitly reviewed public cases")
    key=secrets.token_hex(24)
    record={"weights":args.weights.name,"projector":args.projector.name,"tile_pixels":args.tile,
            "threads":args.threads,"runtime_tag":args.runtime_tag,"matched_panel_pixels":args.match_panel_pixels,"cases":[]}
    with TemporaryDirectory() as d,args.output.with_suffix('.runtime.log').open('w') as log:
        proc=subprocess.Popen([str(args.bin.resolve()),'-m',str(args.weights.resolve()),'--mmproj',str(args.projector.resolve()),
                               '--host','127.0.0.1','--port',str(args.port),'--api-key',key,'-ngl','0','-np','1',
                               '-t',str(args.threads),'-c','5120','-lv','2'],stdout=log,stderr=subprocess.STDOUT)
        try:
            t=monotonic()
            while not runtime.healthy(args.port,key):
                if proc.poll() is not None or monotonic()-t>45:raise RuntimeError('model start failed')
                sleep(.25)
            client=LoopbackVLM(args.port,key,timeout=155)
            for row in inputs:
                files=[args.cases.parent/p for p in row["frames"]]
                if not 1<=len(files)<=5:raise ValueError("need up to five source panels")
                mode=row.get("mode","separate")
                if mode not in ("separate","sheet"):raise ValueError("bad packaging mode")
                prompt=(PHOTO_ONLY if row.get('photo_only') else PROMPT).format(target=row['focus'])
                result={"id":row["id"],"expected":row.get("expected"),"mode":mode}
                try:
                    raw,sec=client.ask(prompt,rasters(files,mode,args.tile,Path(d),matched=args.match_panel_pixels),max_tokens=args.tokens)
                    result.update(answer=raw,seconds=sec)
                except (RuntimeError,ValueError,ConnectionError,TimeoutError) as err:
                    result.update(error=type(err).__name__+": "+str(err))
                record["cases"].append(result)
                args.output.write_text(json.dumps(record,ensure_ascii=False,indent=2)+"\n")
                print(result['id'],result.get('seconds'),result.get('error',''),flush=True)
        finally:
            proc.terminate()
            try:proc.wait(timeout=12)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('bin','weights','projector','cases','output'):p.add_argument('--'+n,required=True,type=Path)
    p.add_argument('--runtime-tag',default='b13082')
    p.add_argument('--port',type=int,default=19551)
    p.add_argument('--tile',type=int,default=390)
    p.add_argument('--threads',type=int,default=3)
    p.add_argument('--tokens',type=int,default=235)
    p.add_argument("--match-panel-pixels",action="store_true")
    execute(p.parse_args())
