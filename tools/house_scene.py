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
 living=mat('living','#B9B1A1',.8,bump=.05,bscale=250), bed=mat('bedp','#46546A',.8,bump=.05,bscale=250), kitchen=mat('kit','#6B5F4F',.8), ceil=mat('ceil','#DDD8CE',.9),
 floor=bricks('floor','#A8794B','#8D6239','#2c1a0e',1.3,.13,.004,.32,'yx',.37,.25,True), floor2=bricks('floor2','#A47C56','#8C6643','#3a2616',1.3,.13,.004,.4,'yx',.37,.25,True),
 tile=bricks('tile','#C9C2B5','#BDB5A7','#8f877a',.45,.45,.008,.3,'xy',0,.3), splash=bricks('splash','#E6E2D9','#DDD8CD','#bdb7aa',.2,.09,.005,.18,'xz',.5,.3),
 block=bricks('block','#74726C','#676560','#54524d',.4,.2,.012,.92,'wall',.5,.7), brick=bricks('brick','#8A4432','#6E3325','#a59a8c',.22,.075,.012,.9,'wall',.5,.8),
 conc=mat('conc','#8A8780',.8,var=.25,scale=3,bump=.3,bscale=40), shingle=bricks('shingle','#3A3D42','#2A2D32','#17181b',.3,.16,.012,.95,'yx',.5,.8), tar=mat('tar','#26282C',.9,bump=.4),
 dirt=mat('dirt','#7A6350',.98,scale=2.2,col2='#54412F',bump=.9,bscale=16), linen=mat('linen','#E4DFD4',.9,sheen=.4,bump=.35,bscale=9), duvet=mat('duvet','#C9CFD6',.9,sheen=.4,bump=.5,bscale=6), pillow=mat('pillow','#F0EDE6',.9,sheen=.3,bump=.3,bscale=8),
 throw=mat('throw','#7C4A33',.95,sheen=.6,bump=.6,bscale=70), sofa=mat('sofa','#A79A86',.92,sheen=.5,bump=.35,bscale=160,var=.12), cush=mat('cush','#9C5B36',.95,sheen=.5,bump=.4,bscale=120), cush2=mat('cush2','#2F4454',.95,sheen=.5,bump=.4,bscale=120),
 throw2=mat('ins','#C9A9A0',.98,bump=.9,bscale=14), oak=mat('oak','#9C6E44',.42,col2='#74492a',scale=3,stretch=(1,1,9),bump=.08), metal=mat('metal','#4A4847',.42,.25,var=.10,scale=2), metal2=mat('metal2','#2F2E2E',.45,.2), siding=mat('siding','#E9E8E4',.5,var=.05,scale=3), reddoor=mat('reddoor','#5E0F16',.3,coat=.4), leather=mat('leather','#5E3520',.38,var=.3,scale=5,bump=.25,bscale=40,coat=.25), screen=mat('screen','#08090B',.8), terra=mat('terra','#B5623C',.8), step=mat('step','#5A3A2C',.9,bump=.4), greyrug=mat('greyrug','#6A6A6E',.98,scale=7,col2='#B9B4AC',sheen=.4,bump=.5,bscale=80), boxw=mat('boxw','#3C5A2C',.7,var=.5,scale=8), curtain=mat('curtain','#C9BBA6',.9,scale=6,col2='#A8795F',sheen=.3), mortar=mat('mortar','#4A443B',.95), glassd=mat('glassd','#1B2A2C',.12,coat=1),
 st1=mat('st1','#8E8172',.9,var=.28,scale=7,bump=.9,bscale=26), st2=mat('st2','#7F7365',.9,var=.3,scale=7,bump=.9,bscale=26), st3=mat('st3','#9B8E7E',.9,var=.25,scale=7,bump=.9,bscale=26), st4=mat('st4','#71675C',.9,var=.3,scale=7,bump=.9,bscale=26), st5=mat('st5','#A8987F',.9,var=.25,scale=7,bump=.9,bscale=26), so1=mat('so1','#3B3733',.92,var=.4,scale=6,bump=.9,bscale=26), so2=mat('so2','#504A43',.92,var=.4,scale=6,bump=.9,bscale=26),
 walnut2=mat('walnut2','#6A4830',.4,col2='#4a2f1c',scale=4,stretch=(7,7,1)), walnut=mat('walnut','#5A3A25',.38,col2='#3a2314',scale=4,stretch=(1,7,7)), navy=mat('navy','#25394B',.38), stone=mat('stone','#E3DFD8',.18,var=.18,scale=3,coat=.4),
 brass=mat('brass','#B98E4A',.25,1), copper=mat('copper','#C4764A',.28,1,var=.25,scale=9), steel=mat('steel','#C9CCCE',.42,.35,stretch=(1,1,60),bump=.03), black=mat('black','#17181A',.45), galv=mat('galv','#9BA0A4',.38,.9,var=.15,scale=5), cream=mat('cream','#EDE9DF',.35,coat=.3),
 rug=mat('rug','#8C3F2E',.98,sheen=.5,scale=14,col2='#C9B08A',bump=.6,bscale=90), rug2=mat('rug2','#CFC8BA',.98,sheen=.5,bump=.7,bscale=70), leaf=mat('leaf','#3E5B34',.5,var=.4), pot=mat('pot','#B5A48E',.7), paper=mat('paper','#B08F66',.85,var=.1), art=mat('art','#D9C9A8',.7,scale=1.6,col2='#4D6B78'), soot=mat('soot','#120f0d',.95),
 bark=mat('bark','#3E342B',.95,var=.4,scale=12), pine=mat('pine','#3A5240',.8,var=.45,scale=9), glassless=mat('g','#0c1016',.05,coat=1),
 bulb2=emit('bulb2','#FFDCA6',{'night':9,'dusk':7,'day':.6}[MODE]), bulb=emit('bulb','#FFD9A0',26), shade=emit('shade','#FFCF94',3.2), ember=emit('e','#111111',0),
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
def ledge(spans,z0,z1,y,mats,seed,soot=None):   # stacked ledgestone: real blocks, no two alike
    R_=random.Random(seed); V=[];FF=[];MI=[]; z=z0; names=list(mats)+(['so1','so2'] if soot else [])
    while z<z1-.02:
        h=min(R_.choice((.05,.06,.075,.09,.11,.13)),z1-z)
        for xa,xb in spans(z+h/2):
            x=xa
            while x<xb-.01:
                w=min(R_.uniform(.18,1.0)*(1.25 if h<.08 else .9),xb-x)
                if xb-x-w<.1: w=xb-x
                g=.006; d=R_.uniform(.0,.055); k=len(V); q=lambda e:R_.uniform(-e,e)
                a0,a1,b0,b1=x+g,x+w-g,z+g,z+h-g; yf=y-d
                V+=[(a0,yf+q(.008),b0),(a1,yf+q(.012),b0),(a1,y+.14,b0),(a0,y+.14,b0),(a0,yf+q(.012),b1),(a1,yf+q(.008),b1),(a1,y+.14,b1),(a0,y+.14,b1)]
                mi=R_.randrange(len(mats))
                if soot and R_.random()<soot(x+w/2,z): mi=len(mats)+R_.randrange(2)
                for f in BF: FF.append(tuple(k+i for i in f)); MI.append(mi)
                x+=w
        z+=h
    me=bpy.data.meshes.new('ledge'); me.from_pydata(V,[],FF)
    for n in names: me.materials.append(M[n])
    me.polygons.foreach_set('material_index',MI); me.update(); o=bpy.data.objects.new('ledge',me); C.objects.link(o)
    b=o.modifiers.new('b','BEVEL'); b.width=.012; b.segments=2; b.limit_method='ANGLE'; return o
STONE=('st1','st1','st2','st2','st3','st4','st5')
def xprism(pts,x0,x1,m):   # outline in (y, z), pulled along x
    n=len(pts); o=add('xp',[(x0,y,z) for y,z in pts]+[(x1,y,z) for y,z in pts],[tuple(range(n)),tuple(range(2*n-1,n-1,-1))]+[(i,i+n,(i+1)%n+n,(i+1)%n) for i in range(n)],m)
    import bmesh; bm=bmesh.new(); bm.from_mesh(o.data); bmesh.ops.recalc_face_normals(bm,faces=bm.faces); bm.to_mesh(o.data); bm.free(); return o
LB=2.6   # the living room's back wall; the kitchen goes the full depth
for s in (-1,1):
    box(min(s*4.92,s*5.2),max(s*4.92,s*5.2),-.005,D,-.3,2.98,'cut',.004)
    for i in range(24):   # white lap siding on the corners of the front
        z=-.16+i*.119; add('lap',[(s*4.9,-.075,z),(s*5.3,-.075,z),(s*5.3,-.05,z+.119),(s*4.9,-.05,z+.119),(s*4.9,0,z),(s*5.3,0,z),(s*5.3,0,z+.119),(s*4.9,0,z+.119)],BF[:1]+BF[1:],'siding')
    box(min(s*5.24,s*5.33),max(s*5.24,s*5.33),-.1,.1,-.18,2.68,'trim',.006)
box(-4.92,4.92,0,D,-.3,-.03,'cut',.004); box(-4.92,1.5,.012,LB,-.03,0,'floor'); box(1.5,4.92,.012,D,-.03,0,'tile')
box(-4.92,4.92,0,D,2.7,2.95,'cut',.004); box(1.0,4.4,.03,3.1,2.95,2.98,'floor2')
box(-4.92,1.5,LB,LB+.2,0,2.7,'living'); box(-4.92,-4.9,.012,LB,0,2.7,'living'); box(-1.2,-1.1,0,LB,0,2.7,'living')
def back(x0,x1,z0,z1,y,m,wins):   # a wall with window holes
    xs=sorted({x0,x1,*[w[0] for w in wins],*[w[1] for w in wins]})
    for xa,xb in zip(xs,xs[1:]):
        w=[w for w in wins if w[0]<=xa and w[1]>=xb]
        for za,zb in ([(z0,w[0][2]),(w[0][3],z1)] if w else [(z0,z1)]): box(xa,xb,y,y+.2,za,zb,m)
    for a0,a1,b0,b1 in wins:
        for q in ((a0-.07,a1+.07,b1,b1+.09),(a0-.09,a1+.09,b0-.08,b0),(a0-.07,a0,b0,b1),(a1,a1+.07,b0,b1)): box(q[0],q[1],y-.03,y+.02,q[2],q[3],'trim',.008)
        box(a0,a1,y+.08,y+.11,(b0+b1)/2-.02,(b0+b1)/2+.02,'trim'); box((a0+a1)/2-.02,(a0+a1)/2+.02,y+.08,y+.11,b0,b1,'trim')
back(1.5,4.92,0,2.7,D,'kitchen',[(1.95,2.8,.95,2.2)])
box(1.5,1.64,0,D,0,2.7,'kitchen'); box(4.9,4.92,.012,D,0,2.7,'kitchen')
for x0,x1,y in ((-4.9,-1.2,LB),(1.64,4.9,D)): box(x0,x1,y-.02,y+.01,0,.14,'trim',.006); box(x0,x1,y-.05,y+.01,2.62,2.7,'trim',.02)
# ---- roof: charcoal standing seam, steep, kicked out at the eaves, clipped at both ends of the ridge
KZ=3.15; RZ=7.0; HL,HR,HT=1.0,4.42,5.45   # kick, ridge, and the opening over the bedroom
yr=lambda z: -.35+(z-2.72)*.40/.43 if z<KZ else .05+(z-KZ)*2.15/3.85
def xe(z): return 5.78-(z-2.72)*.42 if z<KZ else (5.6-(z-KZ)*1.0/2.75 if z<5.9 else 4.6-(z-5.9)*1.2/1.1)
def slab(pts,m='metal',t=.12,back_=False):
    f=(lambda z: D-yr(z)) if back_ else yr; n=len(pts)
    o=add('roof',[(x,f(z),z) for x,z in pts]+[(x,f(z)+(-t if back_ else t),z-.03) for x,z in pts],[tuple(range(n)),tuple(range(2*n-1,n-1,-1))]+[(i,i+n,(i+1)%n+n,(i+1)%n) for i in range(n)],m)
    import bmesh; bm=bmesh.new(); bm.from_mesh(o.data); bmesh.ops.recalc_face_normals(bm,faces=bm.faces); bm.to_mesh(o.data); bm.free()
E=lambda z,s: (s*xe(z),z)
slab([E(2.72,-1),(-1.3,2.72),(-1.1,KZ-.001),E(KZ-.001,-1)]); slab([(1.55,2.72),E(2.72,1),E(KZ-.001,1),(1.3,KZ-.001)])
slab([E(KZ,-1),(HL,KZ),(HL,HT),E(HT,-1)]); slab([(HR,KZ),E(KZ,1),E(HT,1),(HR,HT)])
slab([E(HT,-1),E(HT,1),E(5.899,1),E(5.899,-1)]); slab([E(5.9,-1),E(5.9,1),E(RZ,1),E(RZ,-1)])
slab([E(2.72,-1),E(2.72,1),E(KZ-.001,1),E(KZ-.001,-1)],back_=True); slab([E(KZ,-1),E(KZ,1),E(5.899,1),E(5.899,-1)],back_=True); slab([E(5.9,-1),E(5.9,1),E(RZ,1),E(RZ,-1)],back_=True)
for s in (-1,1):
    for za,zb in ((2.72,KZ-.001),(KZ,5.899)): add('gable',[(s*(xe(za)-.05),yr(za),za),(s*(xe(za)-.05),D-yr(za),za),(s*(xe(zb)-.05),D-yr(zb),zb),(s*(xe(zb)-.05),yr(zb),zb)],[(0,1,2,3)],'siding')
    add('hip',[(s*xe(5.9),yr(5.9),5.9),(s*xe(5.9),D-yr(5.9),5.9),(s*xe(RZ),yr(RZ),RZ),(s*xe(RZ),D-yr(RZ),RZ)],[(0,1,3,2)],'metal')
def ztop(x):
    x=abs(x)
    return RZ if x<=xe(RZ) else 5.9+(4.6-x)*1.1/1.2 if x<=4.6 else KZ+(5.6-x)*2.75 if x<=5.6 else KZ
def rib(x,za,zb,w=.017,h=.045,m='metal'):
    n=lambda z: (yr(z)-h,z+h*.4)
    add('rib',[(x+dx,yr(z)+.01,z) if lo else (x+dx*.8,*n(z)) for z in (za,zb) for lo,dx in ((1,-w),(1,w),(0,w),(0,-w))],[(0,1,2,3),(7,6,5,4),(0,4,5,1),(1,5,6,2),(2,6,7,3),(3,7,4,0)],m)
i=-17
while i<=17:
    x=i*.325; zt=ztop(x)
    if x<-1.3 or 1.5<x<5.7: rib(x,2.72,KZ)
    for za,zb in (((KZ,HT),(HT,zt)) if HL<x<HR else ((KZ,zt),)):
        if HL<x<HR and za==KZ: continue
        if zb-za>.05: rib(x,za,zb-.02)
    i+=1
tr=lambda p,q,r=.05,m='metal2': cyl(p,q,r,m,n=10)
for s in (-1,1):
    for za,zb in ((2.72,KZ),(KZ,5.9),(5.9,RZ)): tr((s*xe(za),yr(za)-.02,za),(s*xe(zb),yr(zb)-.02,zb),.055)
tr((-xe(RZ),yr(RZ),RZ+.02),(xe(RZ),yr(RZ),RZ+.02),.065); tr((-5.6,yr(KZ)-.03,KZ),(-1.15,yr(KZ)-.03,KZ),.028); tr((1.42,yr(KZ)-.03,KZ),(5.6,yr(KZ)-.03,KZ),.028)
for x0,x1 in ((-5.8,-1.2),(1.55,5.8)): box(x0,x1,-.45,-.33,2.64,2.75,'trim',.03); box(x0,x1,-.36,.0,2.655,2.685,'trim')
# the opening in the slope, edged like a clean cut
box(HL-.02,HR+.02,yr(HT)-.05,yr(HT)+.16,HT-.09,HT+.05,'cut',.006)
for x in (HL,HR): xprism([(yr(KZ)-.05,KZ),(yr(HT)-.05,HT),(yr(HT)+.12,HT-.02),(yr(KZ)+.12,KZ-.02)],x-.05,x+.05,'cut')
# bedroom under the roof
BB=3.1
for x0,x1 in ((HL-.1,HL),(HR,HR+.1)): xprism([(.05,2.95),(yr(KZ)+.04,KZ),(yr(HT)+.06,HT),(BB,HT),(BB,2.95)],x0,x1,'bed')
box(HL,HR,BB,BB+.1,2.95,HT,'bed'); box(HL,HR,yr(HT),BB,HT-.08,HT,'ceil'); box(HL,HR,BB-.02,BB,2.98,3.1,'trim',.005)
# ---- the big stone chimney, sliced off above the living room ceiling
soot=lambda x,z: max(0,min(.85,(z-6.1)*.45))*(1 if x>-3.1 else .45)
box(-3.72,-2.42,-.2,.9,2.72,4.75,'mortar'); box(-3.6,-2.55,-.2,.9,4.75,7.88,'mortar')
ledge(lambda z:[(-3.78,-2.36)] if z<4.75 else [(-3.66,-2.49)],2.70,7.88,-.26,STONE,7,soot)
box(-3.82,-2.32,-.36,.3,4.72,4.80,'st2',.02); box(-3.76,-2.39,-.38,1.0,7.88,8.0,'conc',.02)
for x in (-3.4,-2.78): box(x-.13,x+.13,.1,.4,7.98,8.2,'terra',.02)
# ---- the stone entry: steep little gable, its left side sweeping down to the lawn, red door
AX,AZ=.12,5.75; GS=2.05
gl=lambda z: AX-(AZ-z)/GS if z>.75 else AX-(AZ-.75)/GS-(.75-z)**1.6*.62
gr=lambda z: min(1.5,AX+(AZ-z)/GS)
d0,d1,dz=-.18,.86,2.18
zs=[-.3,-.1,.1,.3,.5,.75,AZ]
prism([(gl(z),z) for z in zs]+[(1.5,AZ-(1.5-AX)*GS),(1.5,-.3)],-.02,.05,'mortar')
def sp(z):
    a_,b_=gl(z)+.02,gr(z)-.01
    return [(a_,d0),(d1,b_)] if z<dz else [(a_,b_)]
ledge(sp,-.3,AZ-.12,-.1,STONE,3)
def gtrim(p,q):   # charcoal rake board plus the edge of its roof running back to the main slope
    (xa,za),(xb,zb)=p,q; d=Vector((xb-xa,0,zb-za)).normalized(); nrm=Vector((-d.z,0,d.x)); nrm=nrm if nrm.z>0 else -nrm
    P=[Vector((xa,0,za)),Vector((xb,0,zb))]; V=[]
    for y in (-.32,-.12):
        for c_ in P: V+=[tuple(c_-nrm*.10+Vector((0,y,0))),tuple(c_+nrm*.045+Vector((0,y,0)))]
    add('rake',V,[(0,2,3,1),(4,5,7,6),(0,1,5,4),(2,6,7,3),(1,3,7,5),(0,4,6,2)],'metal2',bevel=.008)
    add('groof',[tuple(c_+nrm*.045+Vector((0,y,0))) for c_,y in ((P[0],-.33),(P[1],-.33),(P[1],max(yr(max(zb,2.72)),0)+.12),(P[0],max(yr(max(za,2.72)),0)+.12))],[(0,1,2,3)],'metal')
gtrim((AX,AZ),(1.66,AZ-(1.66-AX)*GS)); gtrim((AX,AZ),(gl(.75),.75))
for a_,b_ in zip((.75,.5,.3,.1,-.1),(.5,.3,.1,-.1,-.25)): gtrim((gl(a_),a_),(gl(b_),b_))
box(d0,d0+.11,-.17,.02,0,dz,'trim',.01); box(d1-.11,d1,-.17,.02,0,dz,'trim',.01); box(d0-.005,d1+.005,-.176,.02,dz-.112,dz+.004,'trim',.01); box(d0-.02,d1+.02,-.2,.02,-.07,.0,'brass',.01)
box(d0+.11,d1-.11,-.08,-.03,0,dz-.11,'reddoor'); box(d0+.24,d1-.24,-.1,-.07,.98,1.92,'reddoor',.012); box(d0+.28,d1-.28,-.108,-.09,1.02,1.88,'glassd')
for x in (d0+.42,d0+.62): cyl((x,-.11,1.04),(x,-.11,1.86),.006,'brass',n=6)
for z in (1.2,1.45,1.7): cyl((d0+.29,-.11,z),(d1-.29,-.11,z),.006,'brass',n=6)
for x in (d0+.24,.37): box(x,x+.25,-.1,-.07,.2,.8,'reddoor',.02)
cyl((d0+.17,-.13,.98),(d0+.17,-.13,1.16),.014,'brass'); box(d0-.25,d1+.25,-.28,.02,-.3,-.07,'step',.03)
box(1.08,1.2,-.3,-.16,1.66,1.94,'bulb2',.02); box(1.05,1.23,-.33,-.14,1.93,1.98,'black',.01); cyl((1.14,-.23,1.98),(1.14,-.23,2.1),.05,'black',.008); box(1.06,1.22,-.32,-.14,1.62,1.66,'black',.01)
for x in (1.075,1.195):
    for y in (-.305,-.165): box(x-.008,x+.008,y-.008,y+.008,1.66,1.94,'black')
# lamp post and clipped boxwoods on the lawn
G=-.18
cyl((5.98,.7,G),(5.98,.7,1.75),.045,'black'); cyl((5.98,.7,G),(5.98,.7,.05),.075,'black',.05); box(5.88,6.08,.6,.8,1.78,2.06,'bulb2',.01); cyl((5.98,.7,2.06),(5.98,.7,2.2),.2,'black',.03); box(5.86,6.10,.58,.82,1.74,1.78,'black',.01)
for dx,dy in ((-.1,-.1),(.1,-.1),(-.1,.1),(.1,.1)): cyl((5.98+dx,.7+dy,1.78),(5.98+dx,.7+dy,2.06),.009,'black',n=6)
def bush(x,y,rx,rz,n,seed):
    R_=np.random.default_rng(seed); u=R_.normal(size=(n,3)); u/=np.linalg.norm(u,axis=1)[:,None]; r=R_.uniform(.86,1.05,n)[:,None]
    sg=lambda q: np.sign(q)*np.abs(q)**.72
    p=sg(u)*r*np.array([rx,rx*.8,rz]); p=p+np.array([x,y,G+rz*.8]); a_=R_.normal(size=(n,3))*.045; b_=R_.normal(size=(n,3))*.045
    v=np.stack([p-a_,p+b_,p+a_,p-b_],1).reshape(-1,3); add('bush',v.tolist(),np.arange(4*n).reshape(-1,4).tolist(),'boxw')
    ball(x,y,G+rz*.8,1,'boxw'); o=bpy.context.object; o.scale=(rx*.8,rx*.64,rz*.8)
bush(-6.05,1.0,.55,.62,9000,1); bush(6.75,1.2,.6,.6,9000,2)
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
FC=-3.42   # hearth, mantel and TV all line up here
ledge(lambda z:[(FC-.95,FC-.42),(FC+.42,FC+.95)] if .1<z<.8 else [(FC-.95,FC+.95)],0,1.14,LB-.22,('st1','st2','st3','st4'),11)
box(FC-.9,FC+.9,LB-.12,LB,0,1.14,'mortar'); box(FC-.44,FC+.44,LB-.13,LB-.1,.1,.8,'soot')
box(FC-1.12,FC+1.12,LB-.42,LB,1.14,1.23,'walnut',.015); box(FC-1.02,FC+1.02,LB-.34,LB,1.09,1.15,'walnut',.02)
box(FC-1.1,FC+1.1,LB-.7,LB-.2,0,.06,'tile',.006)
for x,z in ((-.2,.17),(.12,.17),(-.02,.27)): cyl((FC+x-.18,LB-.2,z),(FC+x+.2,LB-.17,z+.02),.055,'bark')
box(FC-1.33,FC+1.33,LB-.12,LB-.03,1.30,2.56,'black',.012); box(FC-1.30,FC+1.30,LB-.125,LB-.115,1.33,2.53,'screen')
# brown leather sofa along the left wall, and its mate in the near corner
soft(-4.86,-3.98,.75,2.1,.1,.46,'leather',.07); soft(-4.88,-4.55,.75,2.1,.3,.98,'leather',.1)
for y in (.62,1.98): soft(-4.86,-3.94,y,y+.24,.1,.64,'leather',.08)
for y in (.86,1.42): soft(-4.6,-3.95,y,y+.56,.4,.56,'leather',.07)
soft(-2.62,-2.0,1.15,1.95,.1,.46,'leather',.08); soft(-2.2,-1.9,1.1,2.0,.3,.95,'leather',.1); soft(-2.64,-2.0,1.0,1.2,.1,.62,'leather',.07); soft(-2.64,-2.0,1.9,2.1,.1,.62,'leather',.07)
box(-3.95,-1.5,.35,2.0,.0,.02,'greyrug',.005)
cyl((-1.82,2.35,0),(-1.82,2.35,.03),.14,'black'); cyl((-1.82,2.35,.03),(-1.82,2.35,1.78),.014,'black'); cyl((-1.82,2.35,1.76),(-1.82,2.35,1.9),.07,'shade',.17)
# ---------- kitchen and dining ----------
for x0,x1 in ((1.8,2.08),(2.67,2.95)):   # curtains
    n=40; add('cur',[(x0+(x1-x0)*i/(n-1),D-.1+.03*math.sin(i*1.05),z) for z in (.75,2.38) for i in range(n)],[(i,i+1,i+1+n,i+n) for i in range(n-1)],'curtain',True)
cyl((1.72,D-.11,2.38),(3.03,D-.11,2.38),.015,'black')
box(1.72,3.0,2.1,3.0,.70,.75,'oak',.015)
for x in (1.82,2.9):
    for y in (2.2,2.9): cyl((x,y,0),(x,y,.7),.03,'oak',.04)
def windsor(x,y,sgn):
    cyl((x,y,.42),(x,y,.46),.2,'oak',.19)
    for t in (.8,2.35,3.9,5.5): cyl((x+math.cos(t)*.2,y+math.sin(t)*.2,0),(x+math.cos(t)*.12,y+math.sin(t)*.12,.43),.016,'oak',n=10)
    pts=[Vector((x+.19*math.cos(t),y+sgn*.17,.46+.58*math.sin(t)**.6)) for t in np.linspace(.0,math.pi,14)]
    for p,q in zip(pts,pts[1:]): cyl(p,q,.015,'oak',n=8)
    for k_ in (-.11,-.055,0,.055,.11): cyl((x+k_*.8,y+sgn*.17,.46),(x+k_,y+sgn*.17,.46+.58*(1-(k_/.19)**2)**.4),.008,'oak',n=6)
windsor(2.05,1.75,-1); windsor(2.68,1.75,-1); windsor(2.36,3.3,1)
ball(2.36,2.5,.8,.12,'pot',.5); [ball(2.36+dx,2.5+dy,.86,.045,'cush') for dx,dy in ((-.05,0),(.05,.03),(0,-.05))]
cyl((2.36,2.55,2.25),(2.36,2.55,2.7),.012,'brass',n=8); ball(2.36,2.55,2.2,.06,'brass')
for t in (.4,1.65,2.9,4.2,5.4): cyl((2.36,2.55,2.18),(2.36+.24*math.cos(t),2.55+.24*math.sin(t),2.14),.01,'brass',n=8); ball(2.36+.26*math.cos(t),2.55+.26*math.sin(t),2.08,.055,'bulb')
box(3.22,4.82,1.25,2.05,.04,2.1,'steel',.02); box(3.23,4.81,1.21,1.26,.07,.80,'steel',.016); box(3.23,4.005,1.21,1.26,.83,2.08,'steel',.016); box(4.035,4.81,1.21,1.26,.83,2.08,'steel',.016)
for x in (3.93,4.11): cyl((x,1.16,.93),(x,1.16,1.35),.013,'black')
cyl((3.5,1.16,.71),(4.54,1.16,.71),.013,'black')
# ---------- bedroom ----------
F=2.98
box(2.62,4.0,1.45,2.9,F+.12,F+.34,'walnut',.02); soft(2.64,3.98,1.47,2.88,F+.32,F+.56,'linen',.06); soft(2.6,4.02,1.42,2.4,F+.40,F+.66,'duvet',.09); soft(2.58,4.04,1.4,1.75,F+.43,F+.685,'throw',.05)
for x in (2.72,3.36): soft(x,x+.58,2.55,2.86,F+.6,F+.92,'pillow',.1)
soft(2.56,4.06,2.92,3.05,F+.1,F+1.05,'walnut2',.05)
box(4.08,4.38,2.5,2.9,F,F+.5,'walnut',.012); cyl((4.22,2.7,F+.5),(4.22,2.7,F+.68),.04,'brass',.025); cyl((4.22,2.7,F+.66),(4.22,2.7,F+.88),.14,'shade',.1)
box(1.1,4.3,.5,2.6,F,F+.018,'rug2',.005)
for i in range(8): soft(1.72+i*.085,1.78+i*.085,1.2,1.45,F+.1,F+.72,'cream',.025)   # oil radiator
box(1.64,1.72,1.21,1.44,F+.1,F+.7,'black',.015); [cyl((x,1.21,F+.04),(x,1.45,F+.04),.035,'black') for x in (1.78,2.34)]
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
M['soil']=soil()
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
light(-3.1,1.2,2.62,105*k,3.0,warm,1.4); light(3.2,2.2,2.62,125*k,2.4,(1,.8,.6),2); light(2.75,2.0,5.08,62*k,2.4,warm,1.4)
light(-2.2,2.0,-.56,120*k,3.4,(1,.84,.66),2); light(3.4,1.6,-.42,60*k,2.4,(1,.82,.62),1.6); point(2.0,2.0,-.8,8*k)
light(3.4,.35,2.55,34*k,1.8,(1,.86,.7),.3,(math.radians(38),0,0)); light(-3.2,.3,2.55,22*k,3,warm,.3,(math.radians(40),0,0)); light(-2,.35,-.58,22*k,4,(1,.86,.7),.3,(math.radians(40),0,0)); light(3.2,.6,-.5,14*k,2.4,(1,.86,.7),.3,(math.radians(40),0,0))
point(-1.82,2.35,2.0,16*k); point(4.22,2.7,F+.78,12*k); point(2.36,2.55,2.0,22*k)
if MODE!='day': point(1.14,-.42,1.8,14); point(5.98,.45,1.95,16)
if MODE=='night':
    ramp_sky([(0,'#8A7C80'),(.10,'#5A6A86'),(.28,'#33496A'),(.6,'#1B2C49'),(1,'#0D1830')],.62,4); sun(math.radians(52),math.radians(-38),.5,(.62,.75,1),.02)
elif MODE=='dusk':
    ramp_sky([(0,'#F3B27A'),(.14,'#E08E6E'),(.34,'#9A6F86'),(.62,'#4E557F'),(1,'#27355C')],1.0,1.2); sun(math.radians(78),math.radians(-60),.55,(1,.74,.6),.05)
else:
    ramp_sky([(0,'#DCE8F0'),(.2,'#B5D0E4'),(.55,'#6FA3CC'),(1,'#3A76AE')],1.25); sun(math.radians(50),math.radians(-42),3.6,(1,.93,.82),.012)
light(-6,-11,3,{'night':290,'dusk':330,'day':200}[MODE],7,{'night':(.72,.82,1),'dusk':(.86,.86,1),'day':(1,1,1)}[MODE],rot=(math.radians(82),0,math.radians(-26)))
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
M['screen'].node_tree.nodes['Principled BSDF'].inputs['Specular IOR Level'].default_value=.12
import json; bpy.context.view_layer.update()
A=dict(bed_l=(HL,yr(HT),HT-.08),bed_r=(HR,0,KZ),tv0=(FC-1.3,LB-.12,2.53),tv1=(FC+1.3,LB-.12,1.33),live_l=(-4.92,0,2.66),live_r=(-1.5,0,0),kit_l=(1.64,0,2.64),kit_r=(4.92,0,0),base_l=(-4.92,0,-.52),base_r=(1.3,0,-2.93),crawl_l=(1.58,0,-.52),crawl_r=(4.92,0,-2.4),fan=(fx,fy,fz),fanr=(fx+.27,fy,fz),rad=(2.05,1.3,F+.4),pipe0=(1.58,.3,-.62),pipe1=(4.92,.3,-.62),pipe2=(1.58,.5,-.75),pipe3=(4.92,.5,-.75),fridge0=(3.22,1.21,2.1),fridge1=(4.82,1.21,.04),chim=(-3.1,0,8.2),ridge=(0,2.2,7.0),grade=(0,0,-.18),bot=(0,0,-3.2))
json.dump({k_:[round(wv(S,cam,Vector(p)).x*100,2),round(100-wv(S,cam,Vector(p)).y*100,2)] for k_,p in A.items()},open(OUT+'.json','w'))
if SPP: bpy.ops.render.render(write_still=True)
