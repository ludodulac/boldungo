"""Export a deliberately provisional scaffold when a local model only described a roof."""
from argparse import ArgumentParser
import json
from pathlib import Path
from brickhouse.vision.multimodal_program import provisional_roof_from_description
from brickhouse.vision.architectural_program import execute_program
from brickhouse.vision.building_mass import write_obj


if __name__=="__main__":
    p=ArgumentParser(description=__doc__);p.add_argument("run",type=Path);p.add_argument("case")
    p.add_argument("out",type=Path);a=p.parse_args()
    row=next(x for x in json.loads(a.run.read_text())["cases"] if x["id"]==a.case)
    program,warnings=provisional_roof_from_description(row["description"])
    m=execute_program(program)["stages"][-1]["model"]
    a.out.mkdir(parents=True,exist_ok=True)
    for name,val in (("program",program),("scaffold-warnings",warnings),("model",m)):
        (a.out/(name+".json")).write_text(json.dumps(val,indent=2)+"\n")
    write_obj(m,a.out/"model.obj")
