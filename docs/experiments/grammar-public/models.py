"""Public transfer models. Identity/positions interpreted visually, dimensions provisional."""
from pathlib import Path
import sys
import math
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'house-transfer'))
from house import Part, F, block, roof_skin, ring, roof, prism_x

WHITE=(226,223,211); TRIM=(175,178,179); DARK=(65,68,64); GLASS=(121,157,166)
BRICK=(155,82,57); TILE=(87,64,62); BLUE=(43,109,153); YELLOW=(237,185,45); RED=(187,49,39)
GROUND=(133,147,110)


class Model:
    def __init__(self):
        self.parts=[]

    def b(self,name,role,c,e,provenance='provisional_geometry'):
        self.parts.append(block(name,role,c,e,provenance))

    def face(self,name,axis,at,length,z,material,holes=(),thick=.17):
        """Generate solid piers, sills and lintels instead of painting over a box."""
        def brick(id,role,c,l,r,ch,hi,offset=0.,d=thick):
            if r-l < .000001 or hi-ch < .000001:return
            ext=(l,r,at+offset,at+offset+d,ch,hi) if axis=='x' else (at+offset,at+offset+d,l,r,ch,hi)
            self.b(id,role,c,ext)
        for i,(l,r,lo,hi,kind) in enumerate(holes):
            if not(length[0]<=l<r<=length[1] and z[0]<=lo<hi<=z[1]):
                raise ValueError((name,i))
            if kind!='clear':
                brick(f'{name}_{kind}_{i}',kind,GLASS if kind in ('window','glazing') else DARK,
                      l+.035,r-.035,lo+.02,hi-.02,.055,.028)
        xs=sorted(set(length)|{v for a in holes for v in a[:2]})
        for i,(l,r) in enumerate(zip(xs,xs[1:])):
            mx=.5*(l+r)
            intervals=sorted((lo,hi) for a,b,lo,hi,k in holes if a<mx<b)
            start=z[0]
            for j,(lo,hi) in enumerate(intervals):
                if lo<start:raise ValueError((name,'overlapping openings'))
                brick(f'{name}_wall_{i}_{j}','wall',material,l,r,start,lo)
                start=hi
            brick(f'{name}_wall_{i}_top','wall',material,l,r,start,z[1])

    def shell(self,name,ext,c,front=(),left=(),right=(),back=()):
        x0,x1,y0,y1,z0,z1=ext
        self.face(name+'_front','x',y0,(x0,x1),(z0,z1),c,front)
        self.face(name+'_right','y',x1-.17,(y0+.17,y1-.17),(z0,z1),c,right)
        self.face(name+'_left','y',x0,(y0+.17,y1-.17),(z0,z1),c,left)
        self.face(name+'_rear','x',y1-.17,(x0,x1),(z0,z1),c,back)

    def stair_arc(self,x,y,z0,z1,guard=False):
        for i in range(12):
            a=(i-11)*math.pi/7+math.pi
            outer,inner=1.,.059
            k=np.array([(x+r*math.cos(theta),y+r*math.sin(theta)) for r,theta in
                  ((inner,a),(outer,a),(outer,a+.41),(inner,a+.41))])
            z=z0+(z1-z0)*(i+1)/12
            v=np.array([(xx,yy,zz) for zz in (z-.05,z) for xx,yy in k])
            self.parts.append(Part(f'spiral_tread_{i+1}','step','inferred_rotation',DARK,v,F))
        self.parts.append(ring('spiral_inner_mast','support',DARK,x,y,z0,z1,.08,.08,'inferred'))
        if guard:
            top=[]
            for i in range(12):
                a=(i-11)*math.pi/7+math.pi+.18
                u,v=x+.960*math.cos(a),y+.960*math.sin(a)
                z=z0+(z1-z0)*(i+1)/12
                top.append((u,v,z+.86))
                if i%2==0 or i==11:
                    self.b(f'spiral_guard_post_{i}','guard',DARK,(u-.018,u+.018,v-.018,v+.018,z,z+.86))
            for i,(a,b) in enumerate(zip(top,top[1:])):
                a,b=np.array(a),np.array(b)
                w=b-a; w=w/np.linalg.norm(w)
                e=np.cross(w,[0,0,1.]);e=.026*e/np.linalg.norm(e); f=np.cross(w,e)
                vv=np.array([p+u*e+v*f for p in (a,b) for u,v in ((-1,-1),(1,-1),(1,1),(-1,1))])
                self.parts.append(Part(f'spiral_guard_{i}','guard','inferred_curvature',DARK,vv,F))


def openings(*rows):return rows


def make(name, refined=True):
    m=Model(); b=m.b
    if name=='red':
        # Re-entrant garden corner and perpendicular roof wings.
        m.shell('garden_main',(0,11,0,4.6,.15,4.55),BRICK,
          openings((.75,2,.75,2.4,'window'),(2.65,3.8,2.85,4,'window'),
                   (4.25,5.75,.15,2.43,'door'),(6.6,8.35,2.85,4.15,'window'),
                   (8.85,10.38,.15,2.26,'clear')))
        m.shell('projecting_wing',(0,3.9,-4.7,0,.15,4.67),BRICK,
          openings((.55,1.3,1,2.38,'window'),(1.59,2.36,2.77,4.21,'window'),(2.7,3.5,1.07,2.38,'window')),
          right=openings((-4.08,-2.62,2.70,4.13,'window'),(-2.2,-1.23,.9,2.22,'window')))
        m.parts.extend(roof_skin('long_clay_roof',TILE,-.18,11.21,-.19,4.8,4.68,1.97,.16))
        m.parts.append(roof('steep_wing_roof','roof',TILE,-.2,4.11,-4.94,.08,4.67 if refined else 4.72,2.36,
            'provisional_geometry',ridge='y'))
        m.parts.append(roof('stair_bay_cap','roof',TILE,4.0,6.,-.8,1.08,4.68,1.24,
            'provisional_geometry',ridge='y',hip=.49 if refined else .0))
        if refined:
            b('bay_left_return','wall',BRICK,(4.10,4.26,-.64,0,.2,4.67))
            b('bay_right_return','wall',BRICK,(5.74,5.9,-.64,0,.2,4.67))
            m.face('bay_masonry_face','x',-.64,(4.10,5.9),(.2,4.67),BRICK,
                   openings((4.57,5.37,2.52,4.21,'window')))
            pg=prism_x('brick_gable_end','wall',BRICK,-4.73,-4.55,
                       [(0.,4.67),(3.9,4.67),(1.95,6.87)],'inferred')
            m.parts.append(Part(pg.id,pg.role,pg.provenance,pg.color,
                                pg.v[:,[1,0,2]],tuple(tuple(reversed(q)) for q in pg.f)))
            # 8 finite wedge-like spandrel strips, preserving an open mouth.
            for i in range(8):
                x0=8.85+i*(10.38-8.85)/8; x1=8.85+(i+1)*(10.38-8.85)/8
                lo=1.48+(.72*max(0.,1-((x0-9.615)/.765)**2)**.5)
                hi=1.48+(.72*max(0.,1-((x1-9.615)/.765)**2)**.5)
                v=np.array([(x0,0,lo),(x1,0,hi),(x1,.17,hi),(x0,.17,lo),
                            (x0,0,2.50),(x1,0,2.50),(x1,.17,2.50),(x0,.17,2.50)])
                # Trim at the existing top of the original rectangular mouth.
                v[4:,2]=2.26
                m.parts.append(Part(f'arch_spandrel_{i+1}','wall','inferred_curvature',BRICK,v,F))

        for i,(x,y,z,top) in enumerate(((1.04,-3.95,6.1,7.36),(4.30,1.05,5.38,6.98),(8.64,1.80,5.92,7.17),(10.42,2.37,6.48,7.14))):
            b(f'brick_chimney_{i+1}','chimney',BRICK,(x,x+.39,y,y+.42,z,top))
        b('long_threshold','floor',TRIM,(0,11,0,4.6,.04,.15))
        b('wing_threshold','floor',TRIM,(0,3.9,-4.7,0,.04,.15))
        b('garden_grade','ground',GROUND,(-1.,12.,-6.,5.6,-.19,0))
    elif name=='gropius':
        m.shell('main',(0,8.4,0,5.6,.30,4.76),WHITE,
            openings((.45,6.92,3.66,4.2,'window'),(.32,1.30,1.21,1.90,'window'),(5.58,7.24,1.11,1.89,'window'),(7.32,8.20,2.85,4.39,'clear')) if refined else
            openings((.45,5.65,3.66,4.2,'window'),(6.10,7.72,.59,2.11,'door')),
            right=openings((1.1,4.3,3.47,4.20,'window')),
            left=openings((.70,3.90,1.1,2.26,'window')))
        b('flat_roof','roof',WHITE,(-.14,8.65,-.13,5.70,4.76,4.96))
        b('intermediate_floor','floor',TRIM,(.17,8.23,.17,5.43,2.67,2.85))
        b('plinth','base',DARK,(0,8.4,0,5.6,.07,.30))
        m.face('luminous_entry','x',-1.42,(.89,3.98),(.3,2.54),TRIM,
               openings((1.32,3.68,.56,2.45,'glazing')))
        if refined:
            m.parts.append(prism_x('inclined_entry_canopy','porch_roof',WHITE,.55,4.80,
                           [(-1.78,2.83),(.07,2.56),(.07,2.72),(-1.78,2.99)],'inferred'))
            for i,x in enumerate((.63,4.68)):
                b(f'entry_canopy_post_{i}','support',DARK,(x,x+.06,-1.72,-1.65,.3,2.85))
        else:
            b('horizontal_entry_canopy','porch_roof',WHITE,(-.22,5.10,-1.78,.07,2.48,2.68))
        b('porch_threshold','platform',TRIM,(.12,5.02,-1.98,-.10,.09,.30))
        b('left_porch_screen','screen',WHITE,(.10,.23,-1.47,-.05,.30,2.49))
        for i in range(3):b(f'porch_entry_tread_{i}','step',TRIM,(2.75,4.25,-2.61+i*.21,-2.40+i*.21,.02,.02+(i+1)*.09))
        m.stair_arc(8.35,-1.04,0,2.80,guard=refined)
        b('landing_link','platform',TRIM,(7.30,8.20,-1.15,0,2.71,2.85))
        b('lateral_terrace','platform',TRIM,(-1.88,0,.45,4.68,.06,.33))
        for i in range(11):b(f'lateral_screen_slat_{i}','screen',WHITE,(-1.71,-1.60,.53+.31*i,.61+.31*i,.33,1.96))
        b('garden_grade','ground',GROUND,(-2.35,10.0,-3.1,6.4,-.23,0))
    elif name=='rietveld':
        # Upper stage set back; porch under thin horizontal balcony deck.
        m.shell('lower',(0,5.9,0,5.6,.15,2.63),WHITE,
          openings((.61,2.48,.15,2.20,'clear'),(3.28,5.55,.60,1.77,'window')),
          right=openings((.53,2.20,.50,1.85,'window')))
        m.shell('upper',(.47,5.72,.73,5.60,2.72,5.18),WHITE,
           openings((.83,2.99,3.15,4.87,'window'),(3.28,5.52,3.11,4.86,'window')),
           right=openings((.94,2.08,3.11,4.85,'window'),(2.28,3.82,3.2,4.87,'window')))
        if refined:
            b('roof_main_plane','roof',WHITE,(.32,3.15,-.24,5.78,5.18,5.42))
            b('roof_subordinate_plane','roof',WHITE,(3.15,6.37,-.41,5.78,5.18,5.34))
            b('party_wall_solid_plane','wall',WHITE,(2.70,3.21,-.86,5.60,.15,5.66))
            b('roof_upstand','chimney',DARK,(3.70,4.31,2.80,3.46,5.34,6.04))
        else:
            b('roof_plane','roof',WHITE,(.32,6.37,-.24,5.78,5.18,5.42))
        b('elevated_outer_floor','platform',TRIM,(0,6.32,-1.28,5.66,2.56,2.74))
        b('front_offset_plane','wall',TRIM,(2.72,3.23,-.85,.21,.20,5.28))
        b('white_front_balustrade','guard',WHITE,(.50,2.85,-1.28 if refined else -1.30,-1.22,2.74,3.62))
        b('return_balustrade','guard',TRIM,(5.91,6.05,-1.10,2.32,2.73,3.48))
        b('balcony_cap','guard',DARK,(.36,2.73,-1.25,-1.21,3.62,3.69))
        b('yellow_post','post',YELLOW,(.22,.29,-1.36,-1.29,.17,4.73))
        b('front_dark_post','support',DARK,(2.12,2.24,-1.18,-1.04,.15,2.58))
        b('blue_prime','fenestration',BLUE,(3.18,5.51,.65,.76,4.06,4.145))
        b('rail_upright_a','rail',DARK,(.42,.49,-1.16,-1.09,2.74,3.93))
        b('rail_upright_b','rail',DARK,(2.70,2.77,-1.12,-1.05,2.74,3.93))
        b('rail_return_link','rail',DARK,(2.70,2.77,-1.12,-.89,3.88,3.93))
        b('red_prime','rail',RED,(.40,2.80,-1.13,-1.07,3.88,3.95))
        b('lower_threshold','floor',TRIM,(0,5.9,0,5.6,.04,.15))
        b('garden_grade','ground',GROUND,(-1.,6.95,-2.15,6.42,-.19,0))
    else: raise KeyError(name)
    return m.parts
