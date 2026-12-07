import json
from pathlib import Path
from facade_geometry import remap
from math import sqrt

data=json.loads(Path(__file__).with_name('facade-revision.json').read_text())
d=data['span']
source=data['original_knots']; target=[i*d for i in data['photo_normalized_knots']]
def rms(u,v):
    return sqrt(sum((a-b)**2 for a,b in zip(u,v))/len(v))*100

if __name__ == '__main__':
    r={n:{'before_pp':rms([i/d for i in old],obs),
          'after_pp':rms([remap(i,source,target)/d for i in old],obs)}
       for n,(old,obs) in data['held'].items()}
    assert all(v['after_pp'] < v['before_pp'] for v in r.values())
    print(json.dumps(r,indent=2))
