"""house_scene.py - builds the cutaway house in Blender and renders it for the page and widget.

The page and widget only use the finished pictures (site/house-*.jpg). Run this again only to
change the house itself. Needs Blender's Python module:  pip install bpy pillow
(Python 3.13), and about 5 minutes per picture on 4 cores, no graphics card.

    python3 tools/house_scene.py mode=night w=600 h=788 vw=13.4 spp=16 out=/tmp/try.png   # quick look
    for m in night dusk day; do
      python3 tools/house_scene.py mode=$m w=3492 h=1537 vw=40 spp=48 out=/tmp/house/M$m.png
    done
    python3 tools/house_cut.py /tmp/house night dusk day                                  # the site files

It is a made-up Cape-style house with the same rooms the sensors are in, not a copy of the real one.
Units are roughly metres: x across the front, y going back, z up, and the cut face is y = 0.
Readings are placed on the walls by hand, in % of the middle 13.4 units (the phone picture):
.t-*, .lit-* and .bad-* in the page's CSS, and roomNumbers() and backdrop() in the widget. After
moving a wall, the fan, the radiator or the pipes, take the new spots from <out>.json.
"""
import bpy, sys, math, random, warnings
import numpy as np
from mathutils import Vector
warnings.filterwarnings('ignore')
a=dict(x.split('=') for x in sys.argv[1:])
MODE=a.get('mode','night'); W=int(a.get('w',600)); H=int(a.get('h',390)); SPP=int(a.get('spp',32)); OUT=a.get('out','/tmp/house.png')
random.seed(4); rng=np.random.default_rng(4)
bpy.ops.wm.read_factory_settings(use_empty=True)
S=bpy.context.scene; C=S.collection
def lin(h):
    h=h.lstrip('#'); c=[int(h[i:i+2],16)/255 for i in (0,2,4)]
    return tuple((x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4) for x in c)+(1,)
# ---------- materials ----------
def mat(name,col,rough=.6,metal=0,var=0,scale=6,bump=0,bscale=60,coat=0,sheen=0,col2=None,stretch=None):
    m=bpy.data.materials.new(name); m.use_nodes=True; N=m.node_tree.nodes; L=m.node_tree.links; p=N['Principled BSDF']
    p.inputs['Base Color'].default_value=lin(col); p.inputs['Roughness'].default_value=rough; p.inputs['Metallic'].default_value=metal
    p.inputs['Coat Weight'].default_value=coat; p.inputs['Sheen Weight'].default_value=sheen
    tc=N.new('ShaderNodeTexCoord'); mp=N.new('ShaderNodeMapping'); L.new(tc.outputs['Object'],mp.inputs[0])
    if stretch: mp.inputs['Scale'].default_value=stretch
    if var or col2:
        n=N.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value=scale; n.inputs['Detail'].default_value=8; L.new(mp.outputs[0],n.inputs['Vector'])
        r=N.new('ShaderNodeValToRGB'); c=np.array(lin(col)); d=np.array(lin(col2)) if col2 else c*(1-var)
        r.color_ramp.elements[0].position=.32; r.color_ramp.elements[1].position=.68
        r.color_ramp.elements[0].color=(*d[:3],1); r.color_ramp.elements[1].color=tuple(c); L.new(n.outputs[0],r.inputs[0]); L.new(r.outputs[0],p.inputs['Base Color'])
    if bump:
        n=N.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value=bscale; n.inputs['Detail'].default_value=6; L.new(mp.outputs[0],n.inputs['Vector'])
        b=N.new('ShaderNodeBump'); b.inputs['Strength'].default_value=bump; b.inputs['Distance'].default_value=.02; L.new(n.outputs[0],b.inputs['Height']); L.new(b.outputs[0],p.inputs['Normal'])
    return m
def bricks(name,c1,c2,mortar,bw,bh,ms,rough=.85,axis='xz',offset=.5,bump=.5,grain=False):
    m=bpy.data.materials.new(name); m.use_nodes=True; N=m.node_tree.nodes; L=m.node_tree.links; p=N['Principled BSDF']; p.inputs['Roughness'].default_value=rough
    tc=N.new('ShaderNodeTexCoord'); sx=N.new('ShaderNodeSeparateXYZ'); cx=N.new('ShaderNodeCombineXYZ'); L.new(tc.outputs['Object'],sx.inputs[0])
    if axis=='wall':   # x+y along, z up: works on both wall directions
        ad=N.new('ShaderNodeMath'); L.new(sx.outputs[0],ad.inputs[0]); L.new(sx.outputs[1],ad.inputs[1]); L.new(ad.outputs[0],cx.inputs[0]); L.new(sx.outputs[2],cx.inputs[1])
    else:
        L.new(sx.outputs['xyz'.index(axis[0])],cx.inputs[0]); L.new(sx.outputs['xyz'.index(axis[1])],cx.inputs[1])
    b=N.new('ShaderNodeTexBrick'); b.inputs['Color1'].default_value=lin(c1); b.inputs['Color2'].default_value=lin(c2); b.inputs['Mortar'].default_value=lin(mortar)
    b.inputs['Scale'].default_value=1; b.inputs['Brick Width'].default_value=bw; b.inputs['Row Height'].default_value=bh; b.inputs['Mortar Size'].default_value=ms; b.offset=offset
    L.new(cx.outputs[0],b.inputs['Vector'])
    n=N.new('ShaderNodeTexNoise'); n.inputs['Detail'].default_value=9; n.inputs['Scale'].default_value=9
    mp=N.new('ShaderNodeMapping'); L.new(cx.outputs[0],mp.inputs[0]); L.new(mp.outputs[0],n.inputs['Vector'])
    if grain: mp.inputs['Scale'].default_value=(.35,7,1)
    mx=N.new('ShaderNodeMix'); mx.data_type='RGBA'; mx.blend_type='MULTIPLY'; mx.inputs[0].default_value=.55
    r=N.new('ShaderNodeValToRGB'); r.color_ramp.elements[0].position=.3; r.color_ramp.elements[1].position=.7; r.color_ramp.elements[0].color=(.35,.35,.35,1); L.new(n.outputs[0],r.inputs[0])
    L.new(b.outputs[0],mx.inputs[6]); L.new(r.outputs[0],mx.inputs[7]); L.new(mx.outputs[2],p.inputs['Base Color'])
    bp=N.new('ShaderNodeBump'); bp.inputs['Strength'].default_value=bump; bp.inputs['Distance'].default_value=.02; bp.invert=True; L.new(b.outputs[1],bp.inputs['Height']); L.new(bp.outputs[0],p.inputs['Normal'])
    return m
def emit(name,col,s):
    m=bpy.data.materials.new(name); m.use_nodes=True; p=m.node_tree.nodes['Principled BSDF']; p.inputs['Base Color'].default_value=lin(col); p.inputs['Emission Color'].default_value=lin(col); p.inputs['Emission Strength'].default_value=s; return m
M=dict(
 cut=mat('cut','#D9D4CA',.75,bump=.15,bscale=90), white=mat('white','#E8E5DE',.45), trim=mat('trim','#EFECE5',.4),
 living=mat('living','#4A5650',.8,bump=.05,bscale=250), bed=mat('bedp','#46546A',.8,bump=.05,bscale=250), kitchen=mat('kit','#5A5148',.8), ceil=mat('ceil','#DDD8CE',.9),
 floor=bricks('floor','#8A5B36','#6E4527','#2c1a0e',1.3,.13,.004,.32,'yx',.37,.25,True), floor2=bricks('floor2','#A47C56','#8C6643','#3a2616',1.3,.13,.004,.4,'yx',.37,.25,True),
 tile=bricks('tile','#C9C2B5','#BDB5A7','#8f877a',.45,.45,.008,.3,'xy',0,.3), splash=bricks('splash','#E6E2D9','#DDD8CD','#bdb7aa',.2,.09,.005,.18,'xz',.5,.3),
 block=bricks('block','#74726C','#676560','#54524d',.4,.2,.012,.92,'wall',.5,.7), brick=bricks('brick','#8A4432','#6E3325','#a59a8c',.22,.075,.012,.9,'wall',.5,.8),
 conc=mat('conc','#8A8780',.8,var=.25,scale=3,bump=.3,bscale=40), shingle=bricks('shingle','#3A3D42','#2A2D32','#17181b',.3,.16,.012,.95,'yx',.5,.8), tar=mat('tar','#26282C',.9,bump=.4),
 dirt=mat('dirt','#7A6350',.98,scale=2.2,col2='#54412F',bump=.9,bscale=16), linen=mat('linen','#E4DFD4',.9,sheen=.4,bump=.35,bscale=9), duvet=mat('duvet','#C9CFD6',.9,sheen=.4,bump=.5,bscale=6), pillow=mat('pillow','#F0EDE6',.9,sheen=.3,bump=.3,bscale=8),
 throw=mat('throw','#7C4A33',.95,sheen=.6,bump=.6,bscale=70), sofa=mat('sofa','#A79A86',.92,sheen=.5,bump=.35,bscale=160,var=.12), cush=mat('cush','#9C5B36',.95,sheen=.5,bump=.4,bscale=120), cush2=mat('cush2','#2F4454',.95,sheen=.5,bump=.4,bscale=120),
 throw2=mat('ins','#C9A9A0',.98,bump=.9,bscale=14), oak=mat('oak','#9C6E44',.42,col2='#74492a',scale=3,stretch=(1,1,9),bump=.08), walnut2=mat('walnut2','#6A4830',.4,col2='#4a2f1c',scale=4,stretch=(7,7,1)), walnut=mat('walnut','#5A3A25',.38,col2='#3a2314',scale=4,stretch=(1,7,7)), navy=mat('navy','#25394B',.38), stone=mat('stone','#E3DFD8',.18,var=.18,scale=3,coat=.4),
 brass=mat('brass','#B98E4A',.25,1), copper=mat('copper','#C4764A',.28,1,var=.25,scale=9), steel=mat('steel','#C9CCCE',.42,.35,stretch=(1,1,60),bump=.03), black=mat('black','#17181A',.45), galv=mat('galv','#9BA0A4',.38,.9,var=.15,scale=5), cream=mat('cream','#EDE9DF',.35,coat=.3),
 rug=mat('rug','#8C3F2E',.98,sheen=.5,scale=14,col2='#C9B08A',bump=.6,bscale=90), rug2=mat('rug2','#CFC8BA',.98,sheen=.5,bump=.7,bscale=70), leaf=mat('leaf','#3E5B34',.5,var=.4), pot=mat('pot','#B5A48E',.7), paper=mat('paper','#B08F66',.85,var=.1), art=mat('art','#D9C9A8',.7,scale=1.6,col2='#4D6B78'), soot=mat('soot','#120f0d',.95),
 bark=mat('bark','#3E342B',.95,var=.4,scale=12), pine=mat('pine','#3A5240',.8,var=.45,scale=9), glassless=mat('g','#0c1016',.05,coat=1),
 bulb=emit('bulb','#FFD9A0',26), shade=emit('shade','#FFCF94',3.2), ember=emit('e','#111111',0),
)
# ---------- geometry ----------
def add(name,v,f,m,smooth=False,bevel=0,seg=3,sub=0,mats=None):
    me=bpy.data.meshes.new(name); me.from_pydata([tuple(p) for p in v],[],f); me.materials.append(M[m] if isinstance(m,str) else m); me.update()
    o=bpy.data.objects.new(name,me); C.objects.link(o)
    if bevel:
        b=o.modifiers.new('b','BEVEL'); b.width=bevel; b.segments=seg; b.limit_method='ANGLE'
    if sub:
        b=o.modifiers.new('s','SUBSURF'); b.levels=b.render_levels=sub
    if smooth or bevel or sub:
        for p in me.polygons: p.use_smooth=True
        if bevel and not sub: o.modifiers.new('w','WEIGHTED_NORMAL')
    return o
BF=[(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
def box(x0,x1,y0,y1,z0,z1,m,bevel=0,**k):
    return add('box',[(x0,y0,z0),(x1,y0,z0),(x1,y1,z0),(x0,y1,z0),(x0,y0,z1),(x1,y0,z1),(x1,y1,z1),(x0,y1,z1)],BF,m,bevel=bevel,**k)
def soft(x0,x1,y0,y1,z0,z1,m,r=.07):
    o=box(x0,x1,y0,y1,z0,z1,m,bevel=r,seg=5); return o
def prism(pts,y0,y1,m,bevel=0):
    n=len(pts); v=[(x,y0,z) for x,z in pts]+[(x,y1,z) for x,z in pts]
    f=[tuple(range(n)),tuple(range(2*n-1,n-1,-1))]+[(i,i+n,(i+1)%n+n,(i+1)%n) for i in range(n)]
    o=add('prism',v,f,m,bevel=bevel); bpy.context.view_layer.objects.active=o
    import bmesh; bm=bmesh.new(); bm.from_mesh(o.data); bmesh.ops.recalc_face_normals(bm,faces=bm.faces); bm.to_mesh(o.data); bm.free(); return o
def cyl(p0,p1,r,m,r2=None,n=24):
    p0,p1=Vector(p0),Vector(p1); d=(p1-p0).normalized(); u=d.orthogonal().normalized(); w=d.cross(u); r2=r if r2 is None else r2
    v=[p0+(u*math.cos(t)+w*math.sin(t))*r for t in np.linspace(0,2*math.pi,n,False)]+[p1+(u*math.cos(t)+w*math.sin(t))*r2 for t in np.linspace(0,2*math.pi,n,False)]
    f=[(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)]+[tuple(range(n-1,-1,-1)),tuple(range(n,2*n))]
    o=add('cyl',v,f,m,bevel=min(r,r2 or r)*.12 if r>.03 else 0,seg=2)
    if r<=.03:
        for p in o.data.polygons: p.use_smooth=len(p.vertices)==4
    return o
def ball(x,y,z,r,m,sz=1):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32,ring_count=16,radius=r,location=(x,y,z)); o=bpy.context.object; o.scale.z=sz; o.data.materials.append(M[m]); bpy.ops.object.shade_smooth(); return o
def torus(loc,R,r,m,rot=(math.pi/2,0,0)):
    bpy.ops.mesh.primitive_torus_add(location=loc,rotation=rot,major_radius=R,minor_radius=r,major_segments=48); o=bpy.context.object; o.data.materials.append(M[m]); bpy.ops.object.shade_smooth(); return o
def light(x,y,z,p,size=1.2,col=(1,.78,.55),sy=None,rot=(0,0,0)):
    l=bpy.data.lights.new('a','AREA'); l.energy=p; l.size=size; l.color=col; l.shape='RECTANGLE'; l.size_y=sy or size
    o=bpy.data.objects.new('a',l); o.location=(x,y,z); o.rotation_euler=rot; o.visible_camera=False; C.objects.link(o); return o
def point(x,y,z,p,col=(1,.72,.45),r=.06):
    l=bpy.data.lights.new('p','POINT'); l.energy=p; l.color=col; l.shadow_soft_size=r; o=bpy.data.objects.new('p',l); o.location=(x,y,z); o.visible_camera=False; C.objects.link(o)
D=4.4
# ---------- shell ----------
def wallwin(x0,x1,z0,z1,y,t,m,lin_m,wins):   # back wall with window holes
    xs=sorted({x0,x1,*[w[0] for w in wins],*[w[1] for w in wins]})
    for xa,xb in zip(xs,xs[1:]):
        w=[w for w in wins if w[0]<=xa and w[1]>=xb]
        for za,zb in ([(z0,w[0][2]),(w[0][3],z1)] if w else [(z0,z1)]): box(xa,xb,y,y+t,za,zb,lin_m)
    for (a0,a1,b0,b1) in wins:
        f=.06
        for q in ((a0-f,a1+f,b1,b1+.1),(a0-f,a1+f,b0-.07,b0),(a0-f,a0,b0,b1),(a1,a1+f,b0,b1)): box(q[0],q[1],y-.03,y+.02,q[2],q[3],'trim',.008)
        box(a0-.1,a1+.1,y-.12,y+.03,b0-.03,b0,'trim',.01)
        box(a0,a1,y+.08,y+.11,(b0+b1)/2-.02,(b0+b1)/2+.02,'trim'); box((a0+a1)/2-.015,(a0+a1)/2+.015,y+.085,y+.105,b0,b1,'trim')
box(-5.2,-4.92,-.005,D,-.3,2.98,'cut',.004); box(4.92,5.2,-.005,D,-.3,2.98,'cut',.004)
box(-4.92,4.92,0,D,-.3,-.03,'cut',.004); box(-4.92,.98,.012,D,-.03,0,'floor'); box(.98,4.92,.012,D,-.03,0,'tile')
box(-4.92,4.92,0,D,2.7,2.95,'cut',.004); box(-3.15,3.15,.012,D,2.95,2.98,'floor2')
wallwin(-4.92,.98,0,2.7,D,.25,'cut','living',[])
wallwin(.98,4.92,0,2.7,D,.25,'cut','kitchen',[(1.85,2.75,1.2,2.2)])
box(.92,1.04,0,D,0,2.7,'cut',.004); box(.9,.92,.012,D,0,2.7,'living'); box(1.04,1.055,.012,D,0,2.7,'kitchen')
box(-4.92,-4.9,.012,D,0,2.7,'living'); box(4.9,4.92,.012,D,0,2.7,'kitchen')
for x0,x1 in ((-4.9,.9),(1.055,4.9)): box(x0,x1,D-.02,D+.01,0,.14,'trim',.006); box(x0,x1,D-.05,D+.01,2.6,2.7,'trim',.02)
# roof
sl=4.3/5.55; T=.36
roofz=lambda x:2.85+(5.55-abs(x))*sl
for s in (-1,1):
    prism([(s*5.62,2.80),(0,roofz(0)),(0,roofz(0)-T),(s*5.0,roofz(5.0)-T),(s*5.62,2.62)],-.0,D+.3,'cut')
    prism([(s*5.70,2.78),(0,7.16),(0,7.26),(s*5.70,2.87)],-.22,D+.5,'shingle')
    prism([(s*5.70,2.60),(0,roofz(0)-.16),(0,7.17),(s*5.70,2.80)],-.2,-.14,'trim',.006)
    box(min(s*5.62,s*5.76),max(s*5.62,s*5.76),-.2,D+.4,2.66,2.79,'trim',.02)
    box(min(s*3.15,s*3.23),max(s*3.15,s*3.23),.004,D,2.95,4.36,'cut'); box(min(s*3.13,s*3.15),max(s*3.13,s*3.15),.012,D,2.98,4.33,'bed')
    prism([(s*3.15,4.32),(s*1.8,5.37),(s*1.8,5.35),(s*3.15,4.30)],.012,D,'bed')
box(-1.83,1.83,.004,D,5.35,5.5,'cut'); box(-1.85,1.85,.012,D,5.335,5.35,'ceil')
prism([(-3.15,2.98),(3.15,2.98),(3.15,4.33),(1.83,5.36),(-1.83,5.36),(-3.15,4.33)],D,D+.2,'bed')
prism([(-5.3,2.98),(5.3,2.98),(0,7.0)],D+.2,D+.25,'oak'); box(-1.85,1.85,.05,D,5.5,5.68,'throw2',.05)
box(.4,1.2,D-.02,D+.0,4.3,5.02,'glassless')
for q in ((.33,1.27,5.02,5.1),(.33,1.27,4.23,4.3),(.33,.4,4.3,5.02),(1.2,1.27,4.3,5.02),(.4,1.2,4.64,4.68),(.785,.815,4.3,5.02)): box(q[0],q[1],D-.05,D,q[2],q[3],'trim',.006)
for s in (-1,1):
    for i in range(3): box(s*3.9-.25+i*.05,s*3.9+.2,1+i,1.6+i,2.98,3.3,'paper',.01)
# chimney, behind the ridge
box(1.35,2.25,D-1.2,D-.1,5.4,8.05,'brick'); box(1.35,2.25,D-.12,D,2.98,5.4,'brick'); box(1.27,2.33,D-1.28,D-.32,8.05,8.2,'conc',.02); cyl((1.8,D-.8,8.2),(1.8,D-.8,8.5),.13,'pot',.11)
# ---------- basement and crawlspace ----------
box(-5.2,-4.92,0,D,-2.95,-.3,'block'); box(1.3,1.58,0,D,-2.95,-1.5,'block'); box(1.3,1.58,0,D,-.95,-.3,'block'); box(1.3,1.58,0,.9,-1.5,-.95,'block'); box(1.3,1.58,1.7,D,-1.5,-.95,'block')
box(4.92,5.2,0,D,-2.6,-.3,'block'); box(-4.92,1.3,D,D+.2,-2.95,-.3,'block'); box(1.58,4.92,D-1.4,D-1.2,-2.6,-.3,'block')
box(-5.35,1.62,-.012,D+.2,-3.2,-2.95,'conc',.01); box(-4.92,1.3,.01,D,-2.95,-2.93,'conc'); box(1.63,5.35,-.012,D,-2.75,-2.4,'conc',.01)
v=[];n=60
for j in range(30):
    for i in range(n): v.append((1.58+3.34*i/(n-1),.02+3.0*j/29,-2.31+.012*rng.random()+.035*math.sin(i*.33+j*.4)+.03*math.sin(i*.12-j*.5)))
add('crawldirt',v,[(j*n+i,j*n+i+1,(j+1)*n+i+1,(j+1)*n+i) for j in range(29) for i in range(n-1)],'dirt',True)
for i in range(8): box(-4.92,4.92,.35+i*.52,.40+i*.52,-.52,-.3,'oak')
# ducts, furnace, water heater
box(-1.75,1.0,2.9,3.35,-.84,-.52,'galv',.015)
for x in np.arange(-1.5,1,.8): box(x,x+.03,2.88,3.37,-.88,-.5,'galv',.004)
box(-1.75,-1.05,2.7,3.4,-2.93,-1.35,'galv',.03); box(-1.72,-1.08,2.68,2.71,-2.4,-1.5,'navy',.01); box(-1.6,-1.2,2.8,3.3,-1.35,-.8,'galv',.01)
cyl((-.55,3.3,-2.93),(-.55,3.3,-1.45),.29,'cream'); cyl((-.55,3.3,-1.45),(-.55,3.3,-.86),.05,'galv')
cyl((-.68,3.15,-1.45),(-.68,3.15,-.6),.018,'copper'); cyl((-.42,3.15,-1.45),(-.42,3.15,-.6),.018,'copper')
# shelving
for x,w,y,h in ((-4.6,.62,3.55,.42),(-3.92,.5,3.62,.34),(-2.95,.55,3.5,.46)): box(x,x+w,y,y+.5,-2.93,-2.93+h,'paper',.012); box(x-.004,x+w+.004,y+.21,y+.29,-2.93+h,-2.925+h,'linen')
box(-4.42,-4.02,3.66,4.02,-2.51,-2.23,'paper',.012)
cyl((-3.2,3.75,-2.93),(-3.2,3.75,-2.62),.12,'navy'); torus((-3.2,3.75,-2.60),.1,.01,'steel',(math.pi/2,0,.4))
# stairs climbing to the right
for i in range(11):
    x=-.95+i*.2; z=-2.93+(i+1)*.225; box(x,x+.25,1.55,2.5,z-.04,z,'oak',.008); box(x+.2,x+.22,1.57,2.48,z-.225,z-.04,'cream')
prism([(-.95,-2.93),(-.7,-2.93),(1.25,-.72),(1.25,-.45)],1.5,1.55,'oak')
cyl((-.85,1.52,-2.0),(1.2,1.52,.0-.3),.022,'walnut')
for i in range(0,10,3): x=-.85+i*.2; cyl((x,1.52,-2.93+i*.225),(x,1.52,-2.02+i*.2),.015,'black')
# pipes, grate, fan, lamp
for z,y in ((-.62,.3),(-.75,.5)): cyl((1.58,y,z),(4.92,y,z),.035,'copper'); [cyl((x,y,z-.0),(x,y,-.3),.012,'galv') for x in (2.4,3.6,4.6)]
cyl((2.6,2.9,-.52),(4.92,2.9,-.62),.06,'cream')
for i in range(9): box(1.42,1.46,.92+i*.09,.94+i*.09,-1.5,-.95,'galv')
fx,fy,fz=4.25,.9,-1.98
for r in (.27,.2,.12): torus((fx,fy,fz),r,.008,'black')
for r in (.27,): torus((fx,fy+.1,fz),r,.010,'black')
cyl((fx,fy-.03,fz),(fx,fy+.12,fz),.05,'black')
for k in range(4):
    t=k*math.pi/2+.3; c,s_=math.cos(t),math.sin(t); add('bl',[(fx+c*.04-s_*.03,fy+.04,fz+s_*.04+c*.03),(fx+c*.24-s_*.10,fy+.02,fz+s_*.24+c*.10),(fx+c*.24+s_*.07,fy+.08,fz+s_*.24-c*.07),(fx+c*.04+s_*.03,fy+.07,fz+s_*.04-c*.03)],[(0,1,2,3)],'steel')
cyl((fx,fy+.05,fz-.27),(fx,fy+.05,-2.36),.02,'black'); box(fx-.16,fx+.16,fy-.1,fy+.2,-2.37,-2.33,'black',.01)
# ---------- living room ----------
soft(-4.75,-2.55,2.3,3.3,.14,.45,'sofa'); soft(-4.75,-2.55,3.1,3.45,.3,.92,'sofa',.1)
for x in (-4.75,-2.80): soft(x,x+.25,2.25,3.4,.14,.68,'sofa',.09)
for x in (-4.48,-3.64): soft(x,x+.82,2.22,3.1,.43,.60,'sofa',.07)
for x,m_,t in ((-4.35,'cush',.25),(-3.05,'cush2',-.3),(-3.35,'linen',.15)):
    o=soft(-.21,.21,-.07,.07,-.2,.2,m_,.065); o.location=(x,2.98,.80); o.rotation_euler=(-.25,t,0)
for x in (-4.65,-2.65): cyl((x,2.4,0),(x,2.4,.16),.025,'walnut')
box(-4.3,-.9,.8,3.0,.0,.018,'rug',.005)
box(-3.6,-2.2,1.25,1.8,.36,.41,'walnut',.012)
for x in (-3.5,-2.3):
    for y in (1.32,1.73): cyl((x,y,.02),(x,y,.36),.018,'brass')
box(-3.25,-2.95,1.4,1.62,.41,.44,'cush2',.004); box(-3.23,-2.98,1.42,1.6,.44,.47,'linen',.004); cyl((-2.55,1.5,.41),(-2.55,1.5,.5),.05,'pot',.06)
# fireplace
box(-1.05,.65,4.05,D,0,1.25,'brick'); box(-.6,.2,4.03,4.1,.12,.78,'soot'); box(-1.15,.75,3.95,D,1.25,1.34,'walnut',.012); box(-1.1,.7,3.75,4.1,0,.08,'stone',.01)
box(-.6,.2,4.0,4.04,.78,.82,'brass'); box(-.62,-.58,4.0,4.04,.12,.82,'brass'); box(.18,.22,4.0,4.04,.12,.82,'brass')
for x,z in ((-.35,.2),(-.05,.2),(-.2,.3)): cyl((x-.18,4.02,z),(x+.2,4.05,z+.02),.055,'bark')
box(-.75,.35,D-.05,D-.01,1.5,2.35,'walnut',.008); box(-.69,.29,D-.06,D-.04,1.56,2.29,'art')
cyl((-.9,4.15,1.34),(-.9,4.15,1.6),.05,'pot',.03); cyl((.5,4.15,1.34),(.5,4.15,1.52),.04,'brass'); cyl((.5,4.15,1.52),(.5,4.15,1.62),.012,'cream')
# floor lamp
cyl((-1.95,3.3,0),(-1.95,3.3,.03),.15,'brass'); cyl((-1.95,3.3,.03),(-1.95,3.3,1.45),.012,'brass'); cyl((-1.95,3.3,1.38),(-1.95,3.3,1.68),.21,'shade',.15)
# armchair
soft(-.55,.35,1.7,2.5,.16,.46,'cush2',.09); soft(.15,.42,1.7,2.55,.3,.95,'cush2',.1); soft(-.5,.3,1.62,1.78,.3,.64,'cush2',.07); soft(-.5,.3,2.42,2.58,.3,.64,'cush2',.07)
for x in (-.45,.3):
    for y in (1.75,2.45): cyl((x,y,0),(x,y,.17),.02,'walnut')
# plant
cyl((-1.42,3.95,0),(-1.42,3.95,.3),.13,'pot',.16)
v=[];f=[]
for i in range(46):
    t=rng.random()*6.28; e=.5+rng.random()*.9; L_=.38+.4*rng.random(); w=.04+.03*rng.random(); p=Vector((-1.42,3.95,.3)); d=Vector((math.cos(t)*math.cos(e),math.sin(t)*math.cos(e)*.7,math.sin(e))); s_=d.cross(Vector((0,0,1))).normalized()*w
    pts=[p+d*L_*.35,p+d*L_*.7+s_,p+d*L_-Vector((0,0,.1)),p+d*L_*.7-s_]; k=len(v); v+=pts; f+=[(k,k+1,k+2,k+3)]
add('leaves',v,f,'leaf',True)
# ---------- kitchen ----------
for x in (1.12,1.68,2.24): box(x+.01,x+.59,3.75,D,.1,.88,'navy',.006); box(x+.05,x+.55,3.735,3.76,.15,.84,'navy',.008); cyl((x+.2,3.71,.76),(x+.4,3.71,.76),.008,'brass')
box(1.08,2.86,3.7,D,.88,.93,'stone',.008); box(1.06,2.86,D-.015,D,.93,1.55,'splash'); box(1.12,2.84,3.8,D,0,.1,'black')
box(1.10,1.66,4.15,D,1.62,1.66,'oak',.004)
for i,m_ in enumerate(('cream','pot','cush','cream')): cyl((1.22+i*.13,4.27,1.66),(1.22+i*.13,4.27,1.78+.04*(i%2)),.045,m_)
cyl((2.3,4.2,.93),(2.3,4.2,1.25),.012,'brass'); cyl((2.3,4.2,1.25),(2.3,3.98,1.25),.012,'brass'); cyl((2.3,3.98,1.25),(2.3,3.98,1.18),.012,'brass')
ball(1.4,3.98,1.0,.075,'copper',.8); ball(2.72,3.95,1.02,.09,'cush',.7)
# island, stools, pendants
box(1.35,2.65,1.9,2.55,.0,.9,'cream',.01); box(1.28,2.72,1.8,2.62,.9,.95,'walnut',.01)
for x in (1.65,2.35): cyl((x,1.55,.62),(x,1.55,.67),.16,'walnut'); [cyl((x+math.cos(t)*.17,1.55+math.sin(t)*.17,0),(x+math.cos(t)*.1,1.55+math.sin(t)*.1,.62),.012,'black',n=10) for t in (.8,2.4,3.9,5.5)]
for x in (1.65,2.35): cyl((x,2.2,1.95),(x,2.2,2.7),.006,'black',n=8); cyl((x,2.2,1.75),(x,2.2,1.97),.17,'brass',.05); ball(x,2.2,1.78,.05,'bulb')
ball(2.0,2.25,1.0,.13,'pot',.5); [ball(2.0+dx,2.25+dy,1.06,.045,'cush') for dx,dy in ((-.05,0),(.05,.03),(0,-.05))]
# fridge
box(3.22,4.82,1.25,2.05,.04,2.1,'steel',.02); box(3.23,4.81,1.21,1.26,.07,.80,'steel',.016); box(3.23,4.005,1.21,1.26,.83,2.08,'steel',.016); box(4.035,4.81,1.21,1.26,.83,2.08,'steel',.016)
for x in (3.93,4.11): cyl((x,1.16,.93),(x,1.16,1.35),.013,'black')
cyl((3.5,1.16,.71),(4.54,1.16,.71),.013,'black')
# ---------- bedroom ----------
F=2.98
box(.35,2.15,2.05,4.15,F+.12,F+.34,'walnut',.02); soft(.38,2.12,2.08,4.12,F+.32,F+.56,'linen',.06); soft(.33,2.17,2.02,3.45,F+.40,F+.66,'duvet',.09); soft(.31,2.19,2.0,2.5,F+.43,F+.685,'throw',.05)
for x in (.48,1.3): soft(x,x+.74,3.75,4.1,F+.62,F+1.0,'pillow',.11)
soft(.3,2.2,4.18,4.32,F+.1,F+1.12,'walnut2',.05)
box(2.35,2.85,3.75,4.25,F,F+.5,'walnut',.012); cyl((2.6,4.0,F+.5),(2.6,4.0,F+.72),.05,'brass',.03); cyl((2.6,4.0,F+.7),(2.6,4.0,F+.95),.17,'shade',.12)
box(-1.9,2.5,1.2,3.6,F,F+.018,'rug2',.005)
# oil radiator
for i in range(8): soft(-1.72+i*.085,-1.66+i*.085,1.35,1.6,F+.1,F+.72,'cream',.025)
box(-1.80,-1.72,1.36,1.59,F+.1,F+.7,'black',.015); [cyl((x,1.36,F+.04),(x,1.6,F+.04),.035,'black') for x in (-1.66,-1.1)]
box(-2.95,-2.1,3.7,4.25,F,F+.82,'oak',.012); [box(-2.9,-2.15,3.68,3.71,F+.08+i*.25,F+.29+i*.25,'oak',.008) for i in range(3)]; [cyl((-2.56,3.66,F+.19+i*.25),(-2.49,3.66,F+.19+i*.25),.012,'brass') for i in range(3)]
# ---------- the ground, cut like a model ----------
def soil():
    m=bpy.data.materials.new('soil'); m.use_nodes=True; N=m.node_tree.nodes; L=m.node_tree.links; p=N['Principled BSDF']; p.inputs['Roughness'].default_value=.98
    tc=N.new('ShaderNodeTexCoord'); sx=N.new('ShaderNodeSeparateXYZ'); L.new(tc.outputs['Object'],sx.inputs[0])
    n=N.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value=.9; n.inputs['Detail'].default_value=7; L.new(tc.outputs['Object'],n.inputs['Vector'])
    ma=N.new('ShaderNodeMath'); ma.operation='MULTIPLY_ADD'; L.new(n.outputs[0],ma.inputs[0]); ma.inputs[1].default_value=1.1; L.new(sx.outputs[2],ma.inputs[2])
    mr=N.new('ShaderNodeMapRange'); mr.inputs[1].default_value=-6; mr.inputs[2].default_value=.5; L.new(ma.outputs[0],mr.inputs[0])
    r=N.new('ShaderNodeValToRGB'); e=r.color_ramp.elements; e[0].position=0; e[0].color=lin('#2E2620'); e[1].position=1; e[1].color=lin('#2A2018')
    for pos,c in ((.35,'#3F3227'),(.52,'#584636'),(.66,'#6A5340'),(.8,'#5A4433'),(.92,'#3A2B20')): q=e.new(pos); q.color=lin(c)
    L.new(mr.outputs[0],r.inputs[0])
    v=N.new('ShaderNodeTexVoronoi'); v.inputs['Scale'].default_value=1.5; nw=N.new('ShaderNodeTexNoise'); nw.inputs['Scale'].default_value=3.5; L.new(tc.outputs['Object'],nw.inputs['Vector']); va=N.new('ShaderNodeVectorMath'); va.operation='MULTIPLY_ADD'; va.inputs[1].default_value=(.35,.35,.35); L.new(nw.outputs[1],va.inputs[0]); L.new(tc.outputs['Object'],va.inputs[2]); L.new(va.outputs[0],v.inputs['Vector'])
    vr=N.new('ShaderNodeValToRGB'); vr.color_ramp.elements[0].position=.10; vr.color_ramp.elements[0].color=(1,1,1,1); vr.color_ramp.elements[1].position=.15; vr.color_ramp.elements[1].color=(0,0,0,1); L.new(v.outputs[0],vr.inputs[0]); sc=N.new('ShaderNodeSeparateColor'); L.new(v.outputs[1],sc.inputs[0]); gt=N.new('ShaderNodeMath'); gt.operation='GREATER_THAN'; gt.inputs[1].default_value=.62; L.new(sc.outputs[0],gt.inputs[0]); mm=N.new('ShaderNodeMath'); mm.operation='MULTIPLY'; L.new(gt.outputs[0],mm.inputs[0]); L.new(vr.outputs[0],mm.inputs[1])
    mx=N.new('ShaderNodeMix'); mx.data_type='RGBA'; L.new(mm.outputs[0],mx.inputs[0]); L.new(r.outputs[0],mx.inputs[6]); mx.inputs[7].default_value=lin('#6F665B'); hs=N.new('ShaderNodeHueSaturation'); hs.inputs['Saturation'].default_value={'dusk':.42}.get(MODE,.9); hs.inputs['Value'].default_value={'dusk':.72}.get(MODE,1); L.new(mx.outputs[2],hs.inputs['Color']); L.new(hs.outputs[0],p.inputs['Base Color'])
    n2=N.new('ShaderNodeTexNoise'); n2.inputs['Scale'].default_value=14; n2.inputs['Detail'].default_value=9; L.new(tc.outputs['Object'],n2.inputs['Vector'])
    b=N.new('ShaderNodeBump'); b.inputs['Strength'].default_value=1; b.inputs['Distance'].default_value=.08; L.new(n2.outputs[0],b.inputs['Height']); L.new(b.outputs[0],p.inputs['Normal']); return m
M['soil']=soil(); G=-.18
box(-40,-5.2,.0,D+.6,-14,G,'soil'); box(5.2,40,.0,D+.6,-14,G,'soil'); box(-5.2,1.58,0,D,-14,-3.2,'soil'); box(1.58,5.2,.0,D,-14,-2.75,'soil')
M['grass']=mat('grassb','#4C5230',.98,scale=1.2,col2='#6B6038',bump=.8,bscale=30)
M['blade']=mat('blade','#6C7440',.8,scale=1.5,col2='#8A7A4A')
def terrain():
    nx,ny=120,70; v=[]
    for j in range(ny):
        t=j/(ny-1); y=.0+ 170*t**2.6
        for i in range(nx):
            x=(-1+2*i/(nx-1))*(30+y*.8); far=max(0,(y-14)/60); z=G+far*1.2*math.sin(x*.03+1)+far**1.4*2.6*(.5+.5*math.sin(x*.021+y*.01))
            v.append((x,y,z))
    f=[]
    for j in range(ny-1):
        for i in range(nx-1):
            q=(j*nx+i,j*nx+i+1,(j+1)*nx+i+1,(j+1)*nx+i); cx=sum(v[k][0] for k in q)/4; cy=sum(v[k][1] for k in q)/4
            if abs(cx)<5.0 and cy<D+.1: continue
            f.append(q)
    add('terrain',v,f,'grass',True)
terrain()
def blades(n,x0,x1,y0,y1,h):
    x=rng.uniform(x0,x1,n); y=y0+(y1-y0)*rng.random(n)**1.8; t=rng.uniform(0,6.28,n); hh=h*rng.uniform(.5,1.2,n); w=.006+.004*rng.random(n); lx=rng.normal(0,.35,n)*hh; ly=rng.normal(0,.35,n)*hh
    v=np.stack([np.stack([x-w*np.cos(t),y-w*np.sin(t),np.full(n,G)],1),np.stack([x+w*np.cos(t),y+w*np.sin(t),np.full(n,G)],1),np.stack([x+lx,y+ly,G+hh],1)],1).reshape(-1,3)
    me=bpy.data.meshes.new('blades'); me.from_pydata(v.tolist(),[],np.arange(3*n).reshape(-1,3).tolist()); me.materials.append(M['blade']); C.objects.link(bpy.data.objects.new('blades',me))
for s in (-1,1): blades(26000,*sorted((s*5.22,s*13)),.0,7,.13); blades(26000,*sorted((s*13,s*23)),.0,8,.14)
# ---------- trees ----------
def tubes(segs,m):
    v=[];f=[];n=7
    for p0,p1,r0,r1 in segs:
        d=(p1-p0).normalized(); u=d.orthogonal().normalized(); w=d.cross(u); k=len(v)
        for p,r in ((p0,r0),(p1,r1)): v+=[tuple(p+(u*math.cos(6.283*i/n)+w*math.sin(6.283*i/n))*r) for i in range(n)]
        f+=[(k+i,k+(i+1)%n,k+(i+1)%n+n,k+i+n) for i in range(n)]
    return add('tree',v,f,m,True)
def bare(h,seed):
    R=random.Random(seed); segs=[]
    def grow(p,d,l,r,lv):
        for _ in range(3):
            q=p+d*l/3; segs.append((p.copy(),q.copy(),r,r*.88)); p=q; r*=.88; d=(d+Vector((R.gauss(0,.10),R.gauss(0,.10),R.gauss(.03,.05)))).normalized()
        if lv==0: return
        for k in range(R.choice((2,3,3)) if lv<6 else 3):
            t=R.random()*6.283; s=.42+.35*R.random(); o=d.orthogonal().normalized(); o2=d.cross(o); nd=(d*math.cos(s)+(o*math.cos(t)+o2*math.sin(t))*math.sin(s)+Vector((0,0,.12))).normalized(); grow(p,nd,l*(.68+.18*R.random()),r*(.62+.1*R.random()),lv-1)
    grow(Vector((0,0,0)),Vector((0,0,1)),h*.27,h*.021,6); return tubes(segs,'bark')
def conifer(h,seed):
    R=random.Random(seed); v=[];f=[]
    z=.12*h
    while z<h:
        rad=(1-z/h)**.85*h*.23+.05
        for k in range(int(16+rad*14)):
            t=R.random()*6.283; L_=rad*R.uniform(.7,1.12); dr=-.32*L_; w=.10+.10*L_; c,s=math.cos(t),math.sin(t); b=len(v); zz=z+R.uniform(-.1,.1)
            v+=[(0,0,zz),(c*L_*.6-s*w,s*L_*.6+c*w,zz+dr*.45),(c*L_,s*L_,zz+dr),(c*L_*.6+s*w,s*L_*.6-c*w,zz+dr*.45)]; f+=[(b,b+1,b+2,b+3)]
        z+=h*.022
    return add('pine',v,f,'pine')
def inst(o,x,y,s,r,z=G):
    q=bpy.data.objects.new('i',o.data); q.location=(x,y,z); q.scale=(s,s,s*random.uniform(.9,1.1)); q.rotation_euler=(0,0,r); C.objects.link(q)
B=[bare(8,s) for s in (1,2,5)]; P=[conifer(9,s) for s in (1,2)]
for o in B+P: o.location=(0,-500,0)
inst(B[0],-9.2,9,1.05,0); inst(B[1],8.6,13,1.1,1); inst(B[2],-15,18,1.2,2); inst(P[0],-7.2,19,.8,0); inst(P[1],11.5,20,.95,1); inst(P[0],7.0,24,.75,3); inst(P[1],-11.5,26,1,2); inst(B[0],15,24,1.2,4); inst(P[0],-17.5,13,.95,2); inst(P[1],17,12,.9,3); inst(B[1],-21.5,10,1.2,3); inst(P[1],20.5,15,1.1,1); inst(P[0],-20,18,1.15,.5)
for i in range(130):
    y=random.uniform(45,120); x=random.uniform(-.55,.55)*y; inst(random.choice(B+P+P),x,y,random.uniform(.8,1.4),random.random()*6,G+max(0,(y-14)/60)*1.6)
# ---------- light ----------
S.world=bpy.data.worlds.new('w'); S.world.use_nodes=True; N=S.world.node_tree.nodes; L=S.world.node_tree.links; bg=N['Background']
def sun(rx,rz,e,col,ang):
    l=bpy.data.lights.new('s','SUN'); l.energy=e; l.color=col; l.angle=ang; o=bpy.data.objects.new('s',l); o.rotation_euler=(rx,0,rz); C.objects.link(o)
def ramp_sky(stops,strength,stars=0):
    tc=N.new('ShaderNodeTexCoord'); sx=N.new('ShaderNodeSeparateXYZ'); L.new(tc.outputs['Generated'],sx.inputs[0]); mr=N.new('ShaderNodeMapRange'); mr.inputs[1].default_value=-.03; mr.inputs[2].default_value=.36; L.new(sx.outputs[2],mr.inputs[0])
    r=N.new('ShaderNodeValToRGB'); r.color_ramp.interpolation='EASE'; e=r.color_ramp.elements; e[0].color=lin(stops[0][1]); e[0].position=stops[0][0]; e[1].color=lin(stops[-1][1]); e[1].position=stops[-1][0]
    for p,c in stops[1:-1]: q=e.new(p); q.color=lin(c)
    n=N.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value=3.2; n.inputs['Detail'].default_value=8; mp=N.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value=(1,1,5.5); L.new(tc.outputs['Generated'],mp.inputs[0]); L.new(mp.outputs[0],n.inputs['Vector'])
    ad=N.new('ShaderNodeMath'); ad.operation='MULTIPLY_ADD'; L.new(n.outputs[0],ad.inputs[0]); ad.inputs[1].default_value=.16; mm=N.new('ShaderNodeMath'); mm.operation='SUBTRACT'; L.new(mr.outputs[0],mm.inputs[0]); mm.inputs[1].default_value=.08; L.new(mm.outputs[0],ad.inputs[2]); L.new(ad.outputs[0],r.inputs[0])
    out=r.outputs[0]
    if stars:
        v=N.new('ShaderNodeTexVoronoi'); v.inputs['Scale'].default_value=190; L.new(tc.outputs['Generated'],v.inputs['Vector']); vr=N.new('ShaderNodeValToRGB'); vr.color_ramp.elements[0].position=.0; vr.color_ramp.elements[0].color=(1,1,1,1); vr.color_ramp.elements[1].position=.07; vr.color_ramp.elements[1].color=(0,0,0,1); L.new(v.outputs[0],vr.inputs[0])
        sp=N.new('ShaderNodeSeparateColor'); L.new(v.outputs[1],sp.inputs[0]); pw=N.new('ShaderNodeMath'); pw.operation='POWER'; pw.inputs[1].default_value=7; L.new(sp.outputs[0],pw.inputs[0]); ml=N.new('ShaderNodeMath'); ml.operation='MULTIPLY'; ml.inputs[1].default_value=stars; L.new(pw.outputs[0],ml.inputs[0]); m2=N.new('ShaderNodeMath'); m2.operation='MULTIPLY'; L.new(ml.outputs[0],m2.inputs[0]); L.new(vr.outputs[0],m2.inputs[1])
        mx=N.new('ShaderNodeMix'); mx.data_type='RGBA'; mx.blend_type='ADD'; mx.clamp_result=False; mx.inputs[0].default_value=1; L.new(out,mx.inputs[6]); L.new(m2.outputs[0],mx.inputs[7]); out=mx.outputs[2]
    L.new(out,bg.inputs[0]); bg.inputs[1].default_value=strength
warm=(1,.72,.45)
k={'night':1.35,'dusk':1.2,'day':.85}[MODE]
light(-2.0,2.0,2.62,170*k,3.4,warm,2.2); light(3.0,2.2,2.62,125*k,2.4,(1,.8,.6),2); light(-.2,2.2,5.28,125*k,2.6,warm,2.2)
light(-2.2,2.0,-.56,120*k,3.4,(1,.84,.66),2); light(3.4,1.6,-.42,60*k,2.4,(1,.82,.62),1.6); point(2.0,2.0,-.8,8*k)
light(3.6,.35,2.55,34*k,1.8,(1,.86,.7),.3,(math.radians(38),0,0)); light(-2,.35,2.55,30*k,4,warm,.3,(math.radians(40),0,0)); light(.6,.35,5.2,26*k,2.4,warm,.3,(math.radians(40),0,0)); light(-2,.35,-.58,22*k,4,(1,.86,.7),.3,(math.radians(40),0,0)); light(3.2,.6,-.5,14*k,2.4,(1,.86,.7),.3,(math.radians(40),0,0))
point(-1.95,3.3,1.53,26*k); point(2.6,4.0,F+.82,20*k); [point(x,2.2,1.72,14*k) for x in (1.65,2.35)]
if MODE=='night':
    ramp_sky([(0,'#8A7C80'),(.10,'#5A6A86'),(.28,'#33496A'),(.6,'#1B2C49'),(1,'#0D1830')],.62,4); sun(math.radians(52),math.radians(-38),.5,(.62,.75,1),.02)
elif MODE=='dusk':
    ramp_sky([(0,'#F3B27A'),(.14,'#E08E6E'),(.34,'#9A6F86'),(.62,'#4E557F'),(1,'#27355C')],1.0,1.2); sun(math.radians(78),math.radians(-60),.55,(1,.74,.6),.05)
else:
    ramp_sky([(0,'#DCE8F0'),(.2,'#B5D0E4'),(.55,'#6FA3CC'),(1,'#3A76AE')],1.25); sun(math.radians(50),math.radians(-42),3.6,(1,.93,.82),.012)
light(-6,-11,3,{'night':230,'dusk':330,'day':200}[MODE],7,{'night':(.72,.82,1),'dusk':(.86,.86,1),'day':(1,1,1)}[MODE],rot=(math.radians(82),0,math.radians(-26)))
# ---------- camera ----------
c=bpy.data.cameras.new('c'); cam=bpy.data.objects.new('c',c); C.objects.link(cam); S.camera=cam
VWd=float(a.get('vw',13.4)); cx=float(a.get('cx',0)); cz=float(a.get('cz',3.4)); dist=26; cam.location=(0,-dist,2.0); cam.rotation_euler=(math.pi/2,0,0); c.clip_end=900
c.sensor_fit='HORIZONTAL'; c.sensor_width=36; c.lens=36*dist/VWd; c.shift_y=(cz-2.0)/VWd; c.shift_x=cx/VWd
R=S.render; R.engine='CYCLES'; S.cycles.device='CPU'; S.cycles.samples=SPP; S.cycles.use_denoising=True; S.cycles.denoiser='OPENIMAGEDENOISE'; S.cycles.max_bounces=7; S.cycles.diffuse_bounces=4; S.cycles.sample_clamp_indirect=6; S.cycles.use_adaptive_sampling=True; S.cycles.adaptive_threshold=.02
R.resolution_x=W; R.resolution_y=H; R.resolution_percentage=100; R.image_settings.file_format='PNG'; R.filepath=OUT; R.film_transparent=False
S.view_settings.view_transform='AgX'
try: S.view_settings.look={'night':'AgX - Base Contrast','dusk':'AgX - Base Contrast','day':'AgX - Medium High Contrast'}[MODE]
except Exception as ex: print(ex)
S.view_settings.exposure=float(a.get('exp',0))
if 'crop' in a:
    x0,x1,y0,y1=map(float,a['crop'].split(',')); R.use_border=True; R.use_crop_to_border=True; R.border_min_x,R.border_max_x,R.border_min_y,R.border_max_y=x0,x1,y0,y1
from bpy_extras.object_utils import world_to_camera_view as wv
import json; bpy.context.view_layer.update()
A=dict(bed_l=(-3.15,0,5.3),bed_r=(3.15,0,2.98),live_l=(-4.92,0,2.7),live_r=(.92,0,0),kit_l=(1.04,0,2.7),kit_r=(4.92,0,0),base_l=(-4.92,0,-.52),base_r=(1.3,0,-2.93),crawl_l=(1.58,0,-.52),crawl_r=(4.92,0,-2.4),fan=(fx,fy,fz),fanr=(fx+.27,fy,fz),rad=(-1.4,1.45,F+.4),pipe0=(1.58,.3,-.62),pipe1=(4.92,.3,-.62),pipe2=(1.58,.5,-.75),pipe3=(4.92,.5,-.75),fridge0=(3.22,1.21,2.1),fridge1=(4.82,1.21,.04),ridge=(0,0,7.2),grade=(0,0,-.18),bot=(0,0,-3.2))
json.dump({k_:[round(wv(S,cam,Vector(p)).x*100,2),round(100-wv(S,cam,Vector(p)).y*100,2)] for k_,p in A.items()},open(OUT+'.json','w'))
if SPP: bpy.ops.render.render(write_still=True)
