# Photo-real Ansari House: builds the house from house.json (exported from ansari-house.html) and renders Cycles stills.
# usage: python3 build.py [view ...] [--res W H] [--samples N] [--save]
import bpy, bmesh, json, math, random, sys, os
from mathutils import Vector, Matrix, Euler

HERE = os.path.dirname(os.path.abspath(__file__))
HOUSE = json.load(open(os.path.join(HERE, 'house.json')))
FT = 0.3048
H, SLAB, G0 = HOUSE['H'], HOUSE['SLAB'], HOUSE['G0']
FLOORS = HOUSE['FLOORS']
ST = HOUSE['ST']
LV = [f['L'] for f in FLOORS]
rnd = random.Random(7)

args = sys.argv[1:]
RES = (1600, 1000); SAMPLES = 160; SAVE = False; VIEWS = []
i = 0
while i < len(args):
    a = args[i]
    if a == '--res': RES = (int(args[i+1]), int(args[i+2])); i += 3; continue
    if a == '--samples': SAMPLES = int(args[i+1]); i += 2; continue
    if a == '--save': SAVE = True; i += 1; continue
    VIEWS.append(a); i += 1

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
coll = scene.collection

# ------------------------------------------------------------------ materials
MATS = {}
def node_mat(name):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    return m, nt, out

def hexrgb(h, a=1.0):
    h = h.lstrip('#'); c = [int(h[i:i+2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return (*c, a)

def principled(nt, **kw):
    b = nt.nodes.new('ShaderNodeBsdfPrincipled')
    names = {'color': 'Base Color', 'rough': 'Roughness', 'metal': 'Metallic', 'trans': 'Transmission Weight',
             'coat': 'Coat Weight', 'coat_rough': 'Coat Roughness', 'sheen': 'Sheen Weight', 'emit': 'Emission Color',
             'emit_s': 'Emission Strength', 'ior': 'IOR', 'alpha': 'Alpha', 'sss': 'Subsurface Weight', 'spec': 'Specular IOR Level'}
    for k, v in kw.items():
        if v is None: continue
        if k == 'color' and isinstance(v, str): v = hexrgb(v)
        if k == 'emit' and isinstance(v, str): v = hexrgb(v)
        b.inputs[names[k]].default_value = v
    return b

def coords(nt, mode='Object'):
    tc = nt.nodes.new('ShaderNodeTexCoord'); return tc.outputs[mode]

def simple(name, color, rough=0.5, metal=0.0, bump=0.0, bscale=40.0, **kw):
    if name in MATS: return MATS[name]
    m, nt, out = node_mat(name)
    b = principled(nt, color=color, rough=rough, metal=metal, **kw)
    if bump:
        n = nt.nodes.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = bscale; n.inputs['Detail'].default_value = 8
        nt.links.new(coords(nt), n.inputs['Vector'])
        bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = bump; bp.inputs['Distance'].default_value = 0.002
        nt.links.new(n.outputs['Fac'], bp.inputs['Height']); nt.links.new(bp.outputs['Normal'], b.inputs['Normal'])
    nt.links.new(b.outputs[0], out.inputs[0]); MATS[name] = m; return m

def ramp(nt, fac, stops):
    r = nt.nodes.new('ShaderNodeValToRGB'); cr = r.color_ramp
    cr.elements[0].position, cr.elements[0].color = stops[0][0], hexrgb(stops[0][1])
    cr.elements[1].position, cr.elements[1].color = stops[-1][0], hexrgb(stops[-1][1])
    for p, c in stops[1:-1]:
        e = cr.elements.new(p); e.color = hexrgb(c)
    nt.links.new(fac, r.inputs['Fac']); return r.outputs['Color']

def wallvec(nt):
    # (x+y, z) so tiles/grain run correctly on both wall orientations
    s = nt.nodes.new('ShaderNodeSeparateXYZ'); nt.links.new(coords(nt), s.inputs[0])
    ad = nt.nodes.new('ShaderNodeMath'); ad.operation = 'ADD'
    nt.links.new(s.outputs[0], ad.inputs[0]); nt.links.new(s.outputs[1], ad.inputs[1])
    c = nt.nodes.new('ShaderNodeCombineXYZ'); nt.links.new(ad.outputs[0], c.inputs[0]); nt.links.new(s.outputs[2], c.inputs[1])
    return c.outputs[0]

def wood(name, c1='#8a5a35', c2='#5e3a20', rough=0.45, scale=6.0, axis='X', planks=None, coat=0.0):
    if name in MATS: return MATS[name]
    m, nt, out = node_mat(name)
    vec = coords(nt)
    mp = nt.nodes.new('ShaderNodeMapping'); nt.links.new(vec, mp.inputs[0])
    sc = {'X': (1.5, 70, 70), 'Y': (70, 1.5, 70), 'Z': (70, 70, 1.5)}[axis]
    mp.inputs['Scale'].default_value = sc
    n = nt.nodes.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = 1.0; n.inputs['Detail'].default_value = 6
    n.inputs['Roughness'].default_value = .6; nt.links.new(mp.outputs[0], n.inputs['Vector'])
    n2 = nt.nodes.new('ShaderNodeTexNoise'); n2.inputs['Scale'].default_value = 4; nt.links.new(vec, n2.inputs['Vector'])
    mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'FLOAT'; mx.inputs[0].default_value = .3
    nt.links.new(n.outputs['Fac'], mx.inputs[2]); nt.links.new(n2.outputs['Fac'], mx.inputs[3])
    col = ramp(nt, mx.outputs[0], [(0.3, c2), (0.7, c1)])
    b = principled(nt, rough=rough, coat=coat)
    bp0 = nt.nodes.new('ShaderNodeBump'); bp0.inputs['Strength'].default_value = .15; bp0.inputs['Distance'].default_value = .0005
    nt.links.new(n.outputs['Fac'], bp0.inputs['Height'])
    if planks:
        br = nt.nodes.new('ShaderNodeTexBrick'); br.offset = 0.5; br.inputs['Scale'].default_value = 1
        br.inputs['Brick Width'].default_value = planks[0]; br.inputs['Row Height'].default_value = planks[1]
        br.inputs['Mortar Size'].default_value = 0.0015; br.inputs['Bias'].default_value = 0
        nt.links.new(vec, br.inputs['Vector'])
        dk = nt.nodes.new('ShaderNodeMix'); dk.data_type = 'RGBA'; dk.blend_type = 'MULTIPLY'; dk.inputs[0].default_value = 1
        nt.links.new(col, dk.inputs[6]); nt.links.new(br.outputs['Color'], dk.inputs[7])
        br.inputs['Color1'].default_value = (1, 1, 1, 1); br.inputs['Color2'].default_value = (.78, .74, .7, 1)
        br.inputs['Mortar'].default_value = (.25, .2, .17, 1)
        col = dk.outputs[2]
        bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = .4; bp.invert = True
        nt.links.new(br.outputs['Fac'], bp.inputs['Height']); nt.links.new(bp0.outputs['Normal'], bp.inputs['Normal'])
        nt.links.new(bp.outputs['Normal'], b.inputs['Normal'])
    else:
        nt.links.new(bp0.outputs['Normal'], b.inputs['Normal'])
    nt.links.new(col, b.inputs['Base Color'])
    nt.links.new(b.outputs[0], out.inputs[0]); MATS[name] = m; return m

def tiles(name, c1, c2, size=(0.6, 0.6), grout='#bdb6aa', rough=0.18, wall=False, marble=True, gw=0.0025):
    if name in MATS: return MATS[name]
    m, nt, out = node_mat(name)
    vec = wallvec(nt) if wall else coords(nt)
    br = nt.nodes.new('ShaderNodeTexBrick'); br.offset = 0.0; br.inputs['Scale'].default_value = 1
    br.inputs['Brick Width'].default_value = size[0]; br.inputs['Row Height'].default_value = size[1]
    br.inputs['Mortar Size'].default_value = gw; br.inputs['Mortar Smooth'].default_value = .2
    nt.links.new(vec, br.inputs['Vector'])
    if marble:
        n = nt.nodes.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = 3.5; n.inputs['Detail'].default_value = 12
        n.inputs['Distortion'].default_value = 1.2; nt.links.new(vec, n.inputs['Vector'])
        v = ramp(nt, n.outputs['Fac'], [(0.47, c1), (0.5, c2), (0.53, c1)])
        br.inputs['Color1'].default_value = (1, 1, 1, 1); br.inputs['Color2'].default_value = (.93, .92, .9, 1)
        mul = nt.nodes.new('ShaderNodeMix'); mul.data_type = 'RGBA'; mul.blend_type = 'MULTIPLY'; mul.inputs[0].default_value = 1
        nt.links.new(v, mul.inputs[6]); nt.links.new(br.outputs['Color'], mul.inputs[7])
        base = mul.outputs[2]
    else:
        br.inputs['Color1'].default_value = hexrgb(c1); br.inputs['Color2'].default_value = hexrgb(c2)
        base = br.outputs['Color']
    br.inputs['Mortar'].default_value = (1, 1, 1, 1)
    gm = nt.nodes.new('ShaderNodeMix'); gm.data_type = 'RGBA'
    nt.links.new(br.outputs['Fac'], gm.inputs[0]); nt.links.new(base, gm.inputs[6]); gm.inputs[7].default_value = hexrgb(grout)
    b = principled(nt, rough=rough)
    nt.links.new(gm.outputs[2], b.inputs['Base Color'])
    rr = nt.nodes.new('ShaderNodeMapRange'); nt.links.new(br.outputs['Fac'], rr.inputs[0]); rr.inputs[3].default_value = rough; rr.inputs[4].default_value = .8
    nt.links.new(rr.outputs[0], b.inputs['Roughness'])
    bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = .5; bp.inputs['Distance'].default_value = .001; bp.invert = True
    nt.links.new(br.outputs['Fac'], bp.inputs['Height']); nt.links.new(bp.outputs['Normal'], b.inputs['Normal'])
    nt.links.new(b.outputs[0], out.inputs[0]); MATS[name] = m; return m

def stone(name='stone'):
    if name in MATS: return MATS[name]
    m, nt, out = node_mat(name)
    vec = wallvec(nt)
    br = nt.nodes.new('ShaderNodeTexBrick'); br.offset = .5; br.inputs['Scale'].default_value = 1
    br.inputs['Brick Width'].default_value = .6; br.inputs['Row Height'].default_value = .15; br.inputs['Mortar Size'].default_value = .004
    br.inputs['Bias'].default_value = 0
    br.inputs['Color1'].default_value = hexrgb('#6f655b'); br.inputs['Color2'].default_value = hexrgb('#4a433d'); br.inputs['Mortar'].default_value = hexrgb('#2a2622')
    nt.links.new(vec, br.inputs['Vector'])
    n = nt.nodes.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = 25; n.inputs['Detail'].default_value = 10; nt.links.new(vec, n.inputs['Vector'])
    mul = nt.nodes.new('ShaderNodeMix'); mul.data_type = 'RGBA'; mul.blend_type = 'OVERLAY'; mul.inputs[0].default_value = .5
    nt.links.new(br.outputs['Color'], mul.inputs[6]); nt.links.new(n.outputs['Color'], mul.inputs[7])
    b = principled(nt, rough=.85); nt.links.new(mul.outputs[2], b.inputs['Base Color'])
    ad = nt.nodes.new('ShaderNodeMath'); ad.operation = 'SUBTRACT'
    nt.links.new(n.outputs['Fac'], ad.inputs[0]); nt.links.new(br.outputs['Fac'], ad.inputs[1])
    bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = .9; bp.inputs['Distance'].default_value = .01
    nt.links.new(ad.outputs[0], bp.inputs['Height']); nt.links.new(bp.outputs['Normal'], b.inputs['Normal'])
    nt.links.new(b.outputs[0], out.inputs[0]); MATS[name] = m; return m

def granite(name='granite', c1='#1b1a1a', c2='#4a4644', rough=.15):
    if name in MATS: return MATS[name]
    m, nt, out = node_mat(name)
    v = nt.nodes.new('ShaderNodeTexVoronoi'); v.inputs['Scale'].default_value = 300; nt.links.new(coords(nt), v.inputs['Vector'])
    n = nt.nodes.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = 120; nt.links.new(coords(nt), n.inputs['Vector'])
    mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'FLOAT'; mx.inputs[0].default_value = .5
    nt.links.new(v.outputs['Distance'], mx.inputs[2]); nt.links.new(n.outputs['Fac'], mx.inputs[3])
    col = ramp(nt, mx.outputs[0], [(0.35, c1), (0.6, c2), (0.62, '#c9c3bc')])
    b = principled(nt, rough=rough); nt.links.new(col, b.inputs['Base Color'])
    nt.links.new(b.outputs[0], out.inputs[0]); MATS[name] = m; return m

def fabric(name, color, bump=.35, sheen=.6):
    if name in MATS: return MATS[name]
    m, nt, out = node_mat(name)
    b = principled(nt, color=color, rough=.9, sheen=sheen)
    wv = nt.nodes.new('ShaderNodeTexWave'); wv.inputs['Scale'].default_value = 900; nt.links.new(coords(nt), wv.inputs['Vector'])
    n = nt.nodes.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = 60; nt.links.new(coords(nt), n.inputs['Vector'])
    mx = nt.nodes.new('ShaderNodeMath'); mx.operation = 'ADD'
    nt.links.new(wv.outputs['Fac'], mx.inputs[0]); nt.links.new(n.outputs['Fac'], mx.inputs[1])
    bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = bump; bp.inputs['Distance'].default_value = .002
    nt.links.new(mx.outputs[0], bp.inputs['Height']); nt.links.new(bp.outputs['Normal'], b.inputs['Normal'])
    nt.links.new(b.outputs[0], out.inputs[0]); MATS[name] = m; return m

def glass(name='glass', tint='#e8f0ee', rough=0.0):
    if name in MATS: return MATS[name]
    m, nt, out = node_mat(name)
    b = principled(nt, color=tint, rough=rough, trans=1.0, ior=1.45)
    nt.links.new(b.outputs[0], out.inputs[0]); MATS[name] = m; return m

def emit(name, color, strength):
    if name in MATS: return MATS[name]
    m, nt, out = node_mat(name)
    e = nt.nodes.new('ShaderNodeEmission'); e.inputs[0].default_value = hexrgb(color); e.inputs[1].default_value = strength
    nt.links.new(e.outputs[0], out.inputs[0]); MATS[name] = m; return m

def leaf(name='leaf', c='#3e6b2a'):
    if name in MATS: return MATS[name]
    m, nt, out = node_mat(name)
    n = nt.nodes.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = 8; nt.links.new(coords(nt), n.inputs['Vector'])
    col = ramp(nt, n.outputs['Fac'], [(0.3, '#2c4f1c'), (0.7, c)])
    b = principled(nt, rough=.45, sss=.0); nt.links.new(col, b.inputs['Base Color'])
    tr = nt.nodes.new('ShaderNodeBsdfTranslucent'); nt.links.new(col, tr.inputs[0])
    mx = nt.nodes.new('ShaderNodeMixShader'); mx.inputs[0].default_value = .25
    nt.links.new(b.outputs[0], mx.inputs[1]); nt.links.new(tr.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs[0]); MATS[name] = m; return m

def carpaint(name, color):
    if name in MATS: return MATS[name]
    m, nt, out = node_mat(name)
    b = principled(nt, color=color, rough=.32, metal=.55, coat=1.0, coat_rough=.03)
    n = nt.nodes.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = 3000; nt.links.new(coords(nt), n.inputs['Vector'])
    bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = .04
    nt.links.new(n.outputs['Fac'], bp.inputs['Height']); nt.links.new(bp.outputs['Normal'], b.inputs['Normal'])
    nt.links.new(b.outputs[0], out.inputs[0]); MATS[name] = m; return m

def curtain_mat(name='sheer'):
    if name in MATS: return MATS[name]
    m, nt, out = node_mat(name)
    tr = nt.nodes.new('ShaderNodeBsdfTranslucent'); tr.inputs[0].default_value = hexrgb('#f3eee4')
    df = nt.nodes.new('ShaderNodeBsdfDiffuse'); df.inputs[0].default_value = hexrgb('#efe9de')
    tp = nt.nodes.new('ShaderNodeBsdfTransparent')
    m1 = nt.nodes.new('ShaderNodeMixShader'); m1.inputs[0].default_value = .5
    nt.links.new(tr.outputs[0], m1.inputs[1]); nt.links.new(df.outputs[0], m1.inputs[2])
    m2 = nt.nodes.new('ShaderNodeMixShader'); m2.inputs[0].default_value = .45
    nt.links.new(m1.outputs[0], m2.inputs[1]); nt.links.new(tp.outputs[0], m2.inputs[2])
    nt.links.new(m2.outputs[0], out.inputs[0]); MATS[name] = m; return m

M = dict(
    ext=simple('ext', '#ece6db', .85, bump=.25, bscale=60),
    ext2=simple('ext2', '#d9cfc0', .85, bump=.25, bscale=60),
    paint=simple('paint', '#f1ede6', .8, bump=.08, bscale=30),
    accent=simple('accent', '#c9b49a', .85, bump=.08),
    ceil=simple('ceil', '#f6f4ef', .9),
    slab=simple('slab', '#e9e4dc', .9, bump=.15),
    stone=stone(),
    vit=tiles('vit', '#e9e2d6', '#bcae9c', (1.2, 0.6), '#d9d2c5', .12, gw=.0012),
    kota=tiles('kota', '#8c8a83', '#77756f', (.6, .6), '#5a5852', .4, marble=False),
    plank=wood('plank', '#a87a52', '#6e4a2c', .38, 4, 'X', planks=(1.2, .19)),
    btile=tiles('btile', '#c9c4bc', '#a7a29b', (.6, .6), '#9c968e', .3, marble=False, gw=.002),
    wtile=tiles('wtile', '#e9e5de', '#e2ddd5', (.3, .6), '#d9d3c9', .08, wall=True, marble=False, gw=.0015),
    wtile2=tiles('wtile2', '#3f4a4c', '#384244', (.075, .3), '#2b3233', .15, wall=True, marble=False, gw=.002),
    deck=wood('deck', '#8c6a4c', '#5a3f2a', .7, 3, 'X', planks=(1.8, .14)),
    granite=granite(),
    wood=wood('wood', '#9a6b42', '#6b4426', .4, 5, 'Z'),
    woodl=wood('woodl', '#c9a27a', '#a07a55', .45, 5, 'X'),
    woodd=wood('woodd', '#5b3a22', '#3a2414', .35, 5, 'Z', coat=.3),
    black=simple('black', '#1d1e20', .4, .6),
    steel=simple('steel', '#c8c9cc', .18, 1.0),
    chrome=simple('chrome', '#eeeeee', .05, 1.0),
    brass=simple('brass', '#d6a65b', .25, 1.0),
    glass=glass(),
    glassC=glass('glassC', '#dfe8e6', .05),
    frost=glass('frost', '#f2f4f3', .35),
    mirror=simple('mirror', '#f4f4f4', .0, 1.0),
    ceramic=simple('ceramic', '#f7f7f5', .08, coat=.6),
    quartz=granite('quartz', '#eceae6', '#d7d3cd', .2),
    shutter=simple('shutter', '#e7e2da', .35, coat=.4),
    shutter2=simple('shutter2', '#3f4b45', .4, coat=.3),
    tv=simple('tv', '#050606', .05, coat=1),
    sofa=fabric('sofa', '#b9ad9b'), sofa2=fabric('sofa2', '#6f6457'), cush=fabric('cush', '#8a5a3c'), cush2=fabric('cush2', '#3f5962'),
    rug=fabric('rug', '#a08f7a', .8, .3), linen=fabric('linen', '#f2efe9', .2, .4), duvet=fabric('duvet', '#d8cfc2', .25, .4),
    throw=fabric('throw', '#7d8a75', .4), head=fabric('head', '#8f7f6d', .5),
    soil=simple('soil', '#3b2c22', .95, bump=.6, bscale=80), pot=simple('pot', '#b9b2a8', .7, bump=.2),
    pot2=simple('pot2', '#2c2b2a', .6),
    leaf=leaf(), leaf2=leaf('leaf2', '#557d32'), bark=simple('bark', '#4a3a2c', .9, bump=.6, bscale=30),
    rubber=simple('rubber', '#141414', .8), asphalt=simple('asphalt', '#3a3a3b', .9, bump=.8, bscale=200),
    paver=tiles('paver', '#a59d92', '#8f877c', (.2, .1), '#6d675f', .85, marble=False),
    kerb=simple('kerb', '#b9b4aa', .8, bump=.3), grass=simple('grass', '#4c6b2c', .9, bump=1, bscale=300),
    nb1=simple('nb1', '#c4b8a6', .9, bump=.2), nb2=simple('nb2', '#a9a49c', .9, bump=.2), nb3=simple('nb3', '#d2b99a', .9, bump=.2),
    lightpanel=emit('lightpanel', '#fff1dc', 12), cove=emit('cove', '#ffcf8a', 8), lamp=emit('lamp', '#ffd9a0', 6),
    screen=simple('screen', '#141618', .1, coat=1),
    pv=simple('pv', '#1d2c4a', .15, .3, coat=1), white=simple('white', '#f2f2f0', .35),
    plate=simple('plate', '#f0f0f0', .4), redlens=simple('redlens', '#8a0505', .1, trans=.3, coat=1),
    headlens=simple('headlens', '#ffffff', .02, trans=.9), grille=simple('grille', '#0c0c0d', .35, .5),
    carpaint=carpaint('carpaint', '#8c1016'), tint=simple('tint', '#050707', .03, coat=1.0),
    scooter=carpaint('scooter', '#e8e6e2'), scooter2=carpaint('scooter2', '#2a3a55'),
    sheer=curtain_mat(),
)

# ------------------------------------------------------------------ geometry helpers (feet in, metres out)
def mkobj(name, verts, faces, mat, smooth=False):
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    if smooth:
        for p in me.polygons: p.use_smooth = True
    ob = bpy.data.objects.new(name, me); coll.objects.link(ob)
    if mat: me.materials.append(mat)
    return ob

def bevel(ob, w=0.01, seg=2):
    md = ob.modifiers.new('bv', 'BEVEL'); md.width = w; md.segments = seg; md.limit_method = 'ANGLE'; md.harden_normals = False
    return ob

def box(x1, y1, x2, y2, z0, z1, mat, bv=0.0, name='box', seg=2):
    if x2 < x1: x1, x2 = x2, x1
    if y2 < y1: y1, y2 = y2, y1
    if z1 < z0: z0, z1 = z1, z0
    a = [x1 * FT, y1 * FT, z0 * FT]; b = [x2 * FT, y2 * FT, z1 * FT]
    if b[0] - a[0] < 1e-4 or b[1] - a[1] < 1e-4 or b[2] - a[2] < 1e-4: return None
    v = [(a[0], a[1], a[2]), (b[0], a[1], a[2]), (b[0], b[1], a[2]), (a[0], b[1], a[2]),
         (a[0], a[1], b[2]), (b[0], a[1], b[2]), (b[0], b[1], b[2]), (a[0], b[1], b[2])]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    ob = mkobj(name, v, f, mat)
    if bv: bevel(ob, min(bv * FT, (b[0]-a[0])/2.1, (b[1]-a[1])/2.1, (b[2]-a[2])/2.1), seg)
    return ob

def cyl(x, y, z0, z1, r, mat, seg=32, r2=None, axis='Z', name='cyl', smooth=True, cap=True):
    r2 = r if r2 is None else r2
    v = []; f = []
    for k in range(seg):
        a = 2 * math.pi * k / seg
        v.append((math.cos(a) * r * FT, math.sin(a) * r * FT, 0))
    for k in range(seg):
        a = 2 * math.pi * k / seg
        v.append((math.cos(a) * r2 * FT, math.sin(a) * r2 * FT, (z1 - z0) * FT))
    for k in range(seg):
        n = (k + 1) % seg; f.append((k, n, seg + n, seg + k))
    if cap: f.append(tuple(range(seg - 1, -1, -1))); f.append(tuple(range(seg, 2 * seg)))
    ob = mkobj(name, v, f, mat, smooth)
    if axis == 'Z': ob.location = (x * FT, y * FT, z0 * FT)
    elif axis == 'X': ob.rotation_euler = (0, math.pi / 2, 0); ob.location = (z0 * FT, x * FT, y * FT)  # (x->y, y->z) along X from z0..z1
    elif axis == 'Y': ob.rotation_euler = (-math.pi / 2, 0, 0); ob.location = (x * FT, z0 * FT, y * FT)
    if smooth:
        for p in ob.data.polygons[-2:] if cap else []: p.use_smooth = False
    return ob

def sphere(x, y, z, r, mat, scale=(1, 1, 1), seg=24, ring=12, name='sph'):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=ring, radius=r * FT)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    ob = bpy.data.objects.new(name, me); coll.objects.link(ob); me.materials.append(mat)
    ob.location = (x * FT, y * FT, z * FT); ob.scale = scale; return ob

def subsurf(ob, lv=2):
    md = ob.modifiers.new('ss', 'SUBSURF'); md.levels = lv; md.render_levels = lv
    for p in ob.data.polygons: p.use_smooth = True
    return ob

def soft(x1, y1, x2, y2, z0, z1, mat, r=0.25, name='soft'):
    """cushion: box with rounded edges via bevel + subsurf"""
    ob = box(x1, y1, x2, y2, z0, z1, mat, name=name)
    if not ob: return None
    md = ob.modifiers.new('bv', 'BEVEL'); md.width = min(r * FT, abs(x2-x1)*FT/2.2, abs(y2-y1)*FT/2.2, abs(z1-z0)*FT/2.2); md.segments = 3
    subsurf(ob, 2); return ob

class Frame:
    """local frame for furniture: u across the width, v from the back (0) to the front (D)"""
    def __init__(self, r, o='+y'):
        self.r = r; self.o = o or '+y'; x0, y0, x1, y1 = r
        if self.o in ('+y', '-y'): self.W, self.D = x1 - x0, y1 - y0
        else: self.W, self.D = y1 - y0, x1 - x0
    def pt(self, u, v):
        x0, y0, x1, y1 = self.r; o = self.o
        if o == '+y': return x0 + u, y0 + v
        if o == '-y': return x1 - u, y1 - v
        if o == '+x': return x0 + v, y1 - u
        return x1 - v, y0 + u  # -x
    def rect(self, u0, u1, v0, v1):
        a = self.pt(u0, v0); b = self.pt(u1, v1); return min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])
    def box(self, u0, u1, v0, v1, z0, z1, mat, bv=0, name='fb'):
        return box(*self.rect(u0, u1, v0, v1), z0, z1, mat, bv, name)
    def soft(self, u0, u1, v0, v1, z0, z1, mat, r=.25):
        return soft(*self.rect(u0, u1, v0, v1), z0, z1, mat, r)
    def rot(self):  # z rotation that maps local +v (front) to world
        return {'+y': math.pi/2, '-y': -math.pi/2, '+x': 0, '-x': math.pi}[self.o]

def foliage(cx, cy, cz, rx, ry, rz, n, size, mats, name='foliage', droop=0.0):
    """one mesh of n small leaf blades scattered in an ellipsoid (feet)"""
    out = []
    for mi, mat in enumerate(mats):
        v = []; f = []
        for k in range(n // len(mats)):
            while True:
                p = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-1, 1)))
                if p.length <= 1: break
            p = Vector((cx + p.x * rx, cy + p.y * ry, cz + p.z * rz)) * FT
            s = size * rnd.uniform(.7, 1.3) * FT
            e = Euler((rnd.uniform(-1.2, 1.2) - droop, rnd.uniform(-1.2, 1.2), rnd.uniform(0, 6.28)))
            m = e.to_matrix()
            pts = [Vector((0, -s, 0)), Vector((s * .35, 0, s * .08)), Vector((0, s, 0)), Vector((-s * .35, 0, s * .08))]
            i0 = len(v); v += [tuple(p + m @ q) for q in pts]; f.append((i0, i0 + 1, i0 + 2, i0 + 3))
        out.append(mkobj(name, v, f, mat))
    return out

# ------------------------------------------------------------------ furniture
FU = {}
def fu(fn): FU[fn.__name__] = fn; return fn

@fu
def sofa(L, d):
    F = Frame(d['r'], d.get('o', '+y')); W, D = F.W, F.D
    fm = M['sofa2'] if d.get('c') else M['sofa']
    for u in (.25, W - .25):
        for v in (.25, D - .3): F.box(u - .08, u + .08, v - .08, v + .08, L, L + .35, M['black'])
    F.box(0.05, W - .05, .05, D - .05, L + .35, L + 1.05, fm, .08)          # base
    F.soft(0, .65, 0, D, L + .35, L + 2.0, fm, .2); F.soft(W - .65, W, 0, D, L + .35, L + 2.0, fm, .2)  # arms
    F.soft(.55, W - .55, 0, .85, L + 1.0, L + 2.85, fm, .3)                  # back
    n = 2 if W < 6 else 3; sw = (W - 1.3) / n
    for k in range(n):
        u0 = .65 + k * sw
        F.soft(u0 + .02, u0 + sw - .02, .75, D - .05, L + 1.05, L + 1.55, fm, .22)   # seat
        F.soft(u0 + .04, u0 + sw - .04, .45, .95, L + 1.5, L + 2.75, fm, .25)        # back cushion
    # throw pillows
    for k, (u, c) in enumerate([(.75, M['cush']), (W - 1.95, M['cush2'])]):
        p = F.soft(u, u + 1.2, .85, 1.25, L + 1.55, L + 2.65, c, .3)
        if p: p.rotation_euler = (0, 0, 0)

@fu
def coffee(L, d):
    x0, y0, x1, y1 = d['r']; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2; r = min(x1 - x0, y1 - y0) / 2
    t = cyl(cx, cy, L + 1.25, L + 1.35, r, granite('marble', '#f1eeea', '#9a948e', .12), 64)
    cyl(cx, cy, L, L + 1.25, .22, M['brass'], 24)
    cyl(cx, cy, L, L + .05, r * .5, M['brass'], 32)
    cyl(cx + r * .4, cy - r * .2, L + 1.35, L + 1.75, .28, M['ceramic'], 24, .22)  # vase
    box(cx - .6, cy + .1, cx + .1, cy + .6, L + 1.35, L + 1.45, M['woodd'], .02)    # book

@fu
def rug(L, d):
    x0, y0, x1, y1 = d['r']; box(x0, y0, x1, y1, L + .03, L + .07, M['rug'], .02)
    box(x0 + .3, y0 + .3, x1 - .3, y1 - .3, L + .07, L + .072, fabric('rug2', '#c6b8a3', .8, .3))

@fu
def tv(L, d):
    x0, y0, x1, y1 = d['r']
    # fluted wood wall panel behind and a floating unit
    for k in range(int((y1 - y0 + 2) / .25)):
        y = y0 - 1 + k * .25; box(.75, y + .02, .85, y + .23, L, L + 9.2, M['woodd'], .02)
    box(.85, y0 + .2, 2.2, y1 - .2, L + 1.0, L + 1.8, M['woodd'], .03)
    box(2.15, y0 + .3, 2.2, y1 - .3, L + 1.05, L + 1.75, M['woodd'])
    box(.95, y0 + .3, 1.05, y1 - .3, L + 3.2, L + 6.1, M['black'], .02)
    box(1.05, y0 + .35, 1.07, y1 - .35, L + 3.25, L + 6.05, M['tv'])
    cyl(1.6, y0 + .8, L + 1.8, L + 2.6, .18, M['ceramic'], 20, .12)
    box(.9, y1 - 1.0, 2.0, y1 - .5, L + 1.8, L + 2.15, M['woodl'], .02)

@fu
def plant(L, d):
    x0, y0, x1, y1 = d['r']; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2; r = min(x1 - x0, y1 - y0) / 2
    cyl(cx, cy, L, L + r * 1.4, r * .62, M['pot'], 32, r * .78)
    cyl(cx, cy, L + r * 1.3, L + r * 1.36, r * .72, M['soil'], 32)
    for k in range(3): cyl(cx + rnd.uniform(-.1, .1), cy + rnd.uniform(-.1, .1), L + r, L + r * 1.4 + 2.5, .04, M['bark'], 6)
    foliage(cx, cy, L + r * 1.4 + 2.6, r * 1.15, r * 1.15, 1.7, 260, .32, [M['leaf'], M['leaf2']])

@fu
def planter(L, d):
    x0, y0, x1, y1 = d['r']; h = d.get('h', 1.6)
    box(x0, y0, x1, y1, L, L + h, M['ext2'], .03); box(x0 + .1, y0 + .1, x1 - .1, y1 - .1, L + h - .2, L + h - .1, M['soil'])
    n = int(((x1 - x0) + (y1 - y0)) * 3.5)
    for k in range(n):
        x = rnd.uniform(x0 + .2, x1 - .2); y = rnd.uniform(y0 + .15, y1 - .15); s = rnd.uniform(.35, .6)
        if k % 3 == 0: foliage(x, y, L + h + s * .5, s * 1.3, s * 1.3, s * .9, 90, .18, [M['leaf'], M['leaf2']])
    for k in range(int((x1 - x0) / 1.3)):  # some flowers
        x = rnd.uniform(x0 + .3, x1 - .3); y = rnd.uniform(y0 + .15, y1 - .15)
        sphere(x, y, L + h + .7, .08, simple('flower', '#d8455a', .5), (1, 1, 1), 8, 5)

@fu
def curtain(L, d):
    x0, y0, x1, y1 = d['r']; top = (FLOORS[[f['L'] for f in FLOORS].index(L)]['top']) - .1
    # wavy sheer drawn to the sides; leave the middle open
    for (a, b) in ((x0 + .2, x0 + 2.6), (x1 - 2.6, x1 - .2)):
        n = 40; v = []; f = []
        for k in range(n + 1):
            x = a + (b - a) * k / n; y = (y0 + y1) / 2 + math.sin(k * .9) * .12
            v += [(x * FT, y * FT, (L + .05) * FT), (x * FT, y * FT, top * FT)]
        for k in range(n): f.append((2 * k, 2 * k + 2, 2 * k + 3, 2 * k + 1))
        mkobj('curtain', v, f, M['sheer'], True)
    box(x0 + .1, (y0 + y1) / 2 - .05, x1 - .1, (y0 + y1) / 2 + .05, top, top + .08, M['black'])

@fu
def dining(L, d):
    x0, y0, x1, y1 = d['r']
    box(x0, y0, x1, y1, L + 2.4, L + 2.55, M['woodl'], .03)
    for (x, y) in ((x0 + .3, y0 + .3), (x1 - .3, y0 + .3), (x0 + .3, y1 - .3), (x1 - .3, y1 - .3)):
        box(x - .08, y - .08, x + .08, y + .08, L, L + 2.4, M['woodd'], .02)
    cx = (x0 + x1) / 2
    def chair(x, y, o):
        Fc = Frame((x - .8, y - .8, x + .8, y + .8), o)
        for u in (.2, 1.4):
            for v in (.2, 1.4): Fc.box(u - .06, u + .06, v - .06, v + .06, L, L + 1.5, M['woodd'], .02)
        Fc.soft(.1, 1.5, .1, 1.5, L + 1.45, L + 1.7, fabric('chair', '#cbbfae'), .12)
        Fc.box(.15, 1.45, .1, .22, L + 1.7, L + 3.0, M['woodd'], .04)
        Fc.soft(.25, 1.35, .2, .3, L + 2.1, L + 2.9, fabric('chair', '#cbbfae'), .06)
    w = x1 - x0
    for x in (x0 + w * .27, x0 + w * .73):
        chair(x, y0 - .55, '+y'); chair(x, y1 + .55, '-y')
    # tableware
    for x in (x0 + w * .27, x0 + w * .73):
        for y in (y0 + .55, y1 - .55): cyl(x, y, L + 2.55, L + 2.58, .38, M['ceramic'], 32)
    cyl(cx, (y0 + y1) / 2, L + 2.55, L + 3.0, .35, M['glassC'], 32, .45)
    for k in range(4): sphere(cx + rnd.uniform(-.15, .15), (y0 + y1) / 2 + rnd.uniform(-.15, .15), L + 2.85, .14, simple('orange', '#e07a1f', .4))

@fu
def pendant(L, d):
    x, y = d['r'][:2]; top = FLOORS[[f['L'] for f in FLOORS].index(L)]['top']
    for k, dx in enumerate((-1.2, 0, 1.2)):
        cyl(x + dx, y, L + 5.6, top, .015, M['black'], 6)
        cyl(x + dx, y, L + 5.3, L + 5.9, .45, M['brass'], 32, .08, cap=False).data.materials[0] = M['brass']
        sphere(x + dx, y, L + 5.4, .13, M['lamp'])
        add_point(x + dx, y, L + 5.2, 18, '#ffd29a', .15)

@fu
def cab(L, d):
    x0, y0, x1, y1 = d['r']; h = d.get('h', 3); c = d.get('c')
    m = M['wood'] if c == 'wood' else (M['shutter2'] if c == '#3f4b45' else (simple('cabg', '#8d9196', .4, .5) if c else M['shutter']))
    box(x0, y0, x1, y1, L, L + h, m, .02)
    # shutter grooves on the long face
    if x1 - x0 > y1 - y0:
        n = max(1, round((x1 - x0) / 1.5))
        for k in range(1, n): xx = x0 + (x1 - x0) * k / n; box(xx - .01, y0 - .005, xx + .01, y1 + .005, L + .3, L + h - .05, M['black'])
    else:
        n = max(1, round((y1 - y0) / 1.5))
        for k in range(1, n): yy = y0 + (y1 - y0) * k / n; box(x0 - .005, yy - .01, x1 + .005, yy + .01, L + .3, L + h - .05, M['black'])
    box(x0 + .03, y0 + .03, x1 - .03, y1 - .03, L, L + .3, M['black'])

@fu
def kitchen(L, d):
    F = Frame(d['r'], d.get('o', '+y')); W, D = F.W, F.D
    F.box(0, W, 0, D - .1, L + .3, L + 2.85, M['shutter2'], .01)            # base units
    F.box(0, W, 0, D - .2, L, L + .3, M['black'])                             # plinth
    n = max(1, round(W / 2))
    for k in range(1, n): u = W * k / n; F.box(u - .01, u + .01, D - .11, D - .09, L + .35, L + 2.8, M['black'])
    F.box(0, W, D - .1, D - .09, L + 2.45, L + 2.47, M['black'])              # drawer line
    F.box(0, W, 0, D + .05, L + 2.85, L + 3.0, M['quartz'], .02)             # counter
    F.box(0, W, 0, .04, L + 3.0, L + 4.6, M['wtile2'])                       # backsplash
    if d.get('hob'):
        u = W * .45; F.box(u - 1, u + 1, .35, 1.65, L + 3.0, L + 3.03, M['tv'], .01)
        for (du, dv) in ((-.5, .65), (.5, .65), (-.5, 1.35), (.5, 1.35)):
            x, y = F.pt(u + du, dv); cyl(x, y, L + 3.03, L + 3.07, .22, M['black'], 24); cyl(x, y, L + 3.07, L + 3.1, .1, M['steel'], 16)
        F.box(u - 1.2, u + 1.2, 0, 1.6, L + 5.6, L + 6.2, M['steel'], .03)    # hood
        F.box(u - .4, u + .4, 0, .8, L + 6.2, L + 8.2, M['steel'], .02)
        # kettle
        x, y = F.pt(u + .5, .65); cyl(x, y, L + 3.1, L + 3.7, .3, M['steel'], 24, .22)
    if d.get('sink'):
        u = W * .5; F.box(u - .9, u + .9, .35, 1.6, L + 2.99, L + 3.01, M['steel'])
        F.box(u - .85, u + .85, .4, 1.55, L + 2.7, L + 2.99, M['steel'])
        x, y = F.pt(u, .2); cyl(x, y, L + 3.0, L + 4.1, .06, M['chrome'], 12)
        x2, y2 = F.pt(u, .7); box(min(x, x2) - .04, min(y, y2) - .04, max(x, x2) + .04, max(y, y2) + .04, L + 4.0, L + 4.1, M['chrome'])
        for k in range(3):
            x, y = F.pt(u - 2.2 + k * .3, .5); cyl(x, y, L + 3.0, L + 3.5, .12, simple('jar%d' % k, ['#c9a36a', '#9db1a1', '#d8d3c8'][k], .3), 16)
    if d.get('wall'):
        F.box(0, W, 0, 1.15, L + 5.0, L + 7.9, M['shutter'], .01)
        n = max(1, round(W / 1.6))
        for k in range(1, n): u = W * k / n; F.box(u - .01, u + .01, 1.15, 1.17, L + 5.05, L + 7.85, M['black'])
        F.box(0, W, 1.1, 1.12, L + 4.98, L + 5.0, M['cove'])
        add_area(*F.pt(W / 2, .6), L + 4.9, W * .9, .4, 25, '#ffe2b8', F.o)
    # handles
    n = max(1, round(W / 1.5))
    for k in range(n):
        u = W * (k + .5) / n; F.box(u - .35, u + .35, D - .09, D - .05, L + 2.6, L + 2.65, M['steel'])

@fu
def fridge(L, d):
    x0, y0, x1, y1 = d['r']
    box(x0, y0, x1, y1, L, L + 6.0, simple('fridgeb', '#cfd0d0', .25, .8), .05)
    box(x0 + .97, y1 - .02, x1, y1 + .01, L + .2, L + 5.9, M['black'])
    box((x0+x1)/2 - .01, y1, (x0+x1)/2 + .01, y1 + .01, L + .1, L + 5.95, M['black'])
    for xx in ((x0 + x1) / 2 - .15, (x0 + x1) / 2 + .15): box(xx - .03, y1 + .02, xx + .03, y1 + .1, L + 2.6, L + 4.2, M['steel'], .01)

@fu
def wc(L, d):
    F = Frame(d['r'], d.get('o', '+y')); W, D = F.W, F.D
    F.box(0, W, 0, .5, L, L + 3.5, M['quartz'], .02)          # concealed cistern ledge
    u = W / 2; F.box(u - .35, u + .35, .5, .52, L + 2.9, L + 3.35, M['chrome'], .01)
    x, y = F.pt(u, 1.25); rot = F.rot()
    b = sphere(x, y, L + 1.15, 1, M['ceramic'], (.55 * FT, .8 * FT, .42 * FT), 32, 16, 'bowl'); b.rotation_euler = (0, 0, rot - math.pi / 2)
    b.scale = (.8 * FT, .55 * FT, .42 * FT); b.rotation_euler = (0, 0, rot)
    sx, sy = F.pt(u, 1.28)
    seat = sphere(sx, sy, L + 1.5, 1, M['ceramic'], (.84 * FT, .58 * FT, .06 * FT), 32, 10, 'seat'); seat.rotation_euler = (0, 0, rot)
    x2, y2 = F.pt(u, .62); bk = box(-.3, -.35, .3, .35, 0, .5, M['ceramic'], .1); bk.location = (x2 * FT, y2 * FT, (L + .95) * FT); bk.rotation_euler = (0, 0, rot)
    tp = box(*F.rect(W - .2, W, .55, .75), L + 2.6, L + 2.9, M['chrome'], .02)

@fu
def basin(L, d):
    F = Frame(d['r'], d.get('o', '+y')); W, D = F.W, F.D
    F.box(0, W, 0, D - .1, L + 2.0, L + 2.8, M['woodd'], .02)                # floating vanity
    F.box(0, W, 0, D, L + 2.8, L + 2.9, M['quartz'], .02)
    u = W / 2; x, y = F.pt(u, D * .55)
    cyl(x, y, L + 2.9, L + 3.35, .55, M['ceramic'], 48, .62)
    cyl(x, y, L + 3.05, L + 3.36, .5, simple('bowlin', '#f2f2f0', .05), 48, .57)
    xf, yf = F.pt(u, .2); cyl(xf, yf, L + 2.9, L + 3.9, .05, M['chrome'], 16)
    x2, y2 = F.pt(u, .55); box(min(xf, x2) - .035, min(yf, y2) - .035, max(xf, x2) + .035, max(yf, y2) + .035, L + 3.83, L + 3.9, M['chrome'])
    F.box(.05, W - .05, 0, .05, L + 4.2, L + 6.6, M['mirror'])                 # mirror with backlight
    F.box(.15, W - .15, 0, .02, L + 4.1, L + 4.15, M['cove'])
    x, y = F.pt(W - .35, D * .4); cyl(x, y, L + 2.9, L + 3.35, .1, simple('soap', '#c8b89c', .3), 16)

@fu
def shower(L, d):
    x0, y0, x1, y1 = d['r']
    box(x0 + .05, y0 + .05, x1 - .05, y1 - .05, L + .01, L + .04, M['btile'])
    box(x0, y0, x0 + .04, y1, L, L + 6.8, M['glass'])                          # glass screen on the open side
    box(x0, y0, x0 + .05, y0 + .05, L, L + 6.8, M['chrome'])
    cyl((x0 + x1) / 2 + .4, y1 - 1.2, L + 7.2, L + 7.3, .45, M['chrome'], 32)    # rain head
    box((x0 + x1) / 2 + .37, y1 - 1.2, (x0 + x1) / 2 + .43, y1 - .25, L + 7.3, L + 7.36, M['chrome'])
    box(x1 - .45, y1 - .2, x1 - .25, y1 - .05, L + 3.6, L + 4.0, M['chrome'], .02)
    box(x1 - 1.5, y1 - .26, x1 - .9, y1 - .25, L + 4.4, L + 5.3, M['black'])   # niche
    cyl((x0 + x1) / 2, (y0 + y1) / 2, L + .04, L + .05, .2, M['steel'], 20)

@fu
def bed(L, d):
    F = Frame(d['r'], d.get('o', '+y')); W, D = F.W, F.D
    F.box(0, W, 0, .35, L, L + 4.2, M['head'], .1)                             # upholstered headboard
    for k in range(6): F.box(W * k / 6 + .03, W * (k + 1) / 6 - .03, .35, .4, L + 1.6, L + 4.0, M['head'], .1)
    F.box(.05, W - .05, .4, D, L + .3, L + 1.2, M['woodd'], .04)               # bed frame
    F.soft(.15, W - .15, .5, D - .1, L + 1.2, L + 1.95, M['linen'], .15)       # mattress
    F.soft(.05, W - .05, 2.0, D, L + 1.6, L + 2.15, M['duvet'], .12)           # duvet
    F.soft(.1, W - .1, D - 1.2, D + .05, L + 1.9, L + 2.2, M['throw'], .08)    # runner
    for u in (W * .26, W * .74): F.soft(u - 1.1, u + 1.1, .55, 1.6, L + 1.9, L + 2.65, M['linen'], .25)
    F.soft(W / 2 - .7, W / 2 + .7, 1.4, 1.75, L + 1.95, L + 2.75, M['cush'], .2)
    # bedside tables + lamps (outside the bed rect, along the wall)
    for s in (-1, 1):
        u0 = -1.6 if s < 0 else W + .1; u1 = u0 + 1.5
        F.box(u0, u1, .1, 1.5, L + 1.2, L + 2.2, M['woodd'], .03)
        F.box(u0 + .1, u1 - .1, .2, 1.4, L, L + 1.2, M['black'])
        x, y = F.pt((u0 + u1) / 2, .8)
        cyl(x, y, L + 2.2, L + 3.1, .12, M['brass'], 16); cyl(x, y, L + 3.1, L + 3.8, .45, simple('shade', '#f3e6cf', .9, trans=.4), 32, .35)
        add_point(x, y, L + 3.4, 6, '#ffcf8a', .2)

@fu
def ward(L, d):
    F = Frame(d['r'], d.get('o', '+y')); W, D = F.W, F.D
    top = FLOORS[[f['L'] for f in FLOORS].index(L)]['top']
    F.box(0, W, 0, D - .05, L, top - .1, M['woodl'], .02)
    n = max(1, round(W / 1.5))
    for k in range(n):
        F.box(W * k / n + .02, W * (k + 1) / n - .02, D - .05, D, L + .2, top - .2, M['woodl'], .02)
        u = W * (k + .5) / n + (.25 if k % 2 else -.25); F.box(u - .03, u + .03, D, D + .08, L + 2.5, L + 5.5, M['black'])

@fu
def desk(L, d):
    F = Frame(d['r'], d.get('o', '+y')); W, D = F.W, F.D
    F.box(0, W, 0, 1.9, L + 2.4, L + 2.55, M['woodl'], .02)
    F.box(0, .1, 0, 1.9, L, L + 2.4, M['black']); F.box(W - .1, W, 0, 1.9, L, L + 2.4, M['black'])
    F.box(W * .3, W * .7, .2, .3, L + 2.55, L + 3.7, M['black'], .02)          # monitor
    F.box(W * .31, W * .69, .3, .31, L + 2.62, L + 3.63, M['screen'])
    x, y = F.pt(W * .5, 2.6)
    cyl(x, y, L, L + .1, .9, M['black'], 5); cyl(x, y, L + .1, L + 1.4, .1, M['chrome'], 12)
    soft(x - .8, y - .8, x + .8, y + .8, L + 1.4, L + 1.75, fabric('chairf', '#3b3b3d'), .2)
    F.soft(W * .5 - .8, W * .5 + .8, 3.2, 3.35, L + 1.9, L + 3.6, fabric('chairf', '#3b3b3d'), .1)
    F.box(.2, 1.4, 0, .6, L + 4.5, L + 4.6, M['woodl'])                       # wall shelf
    for k in range(5): F.box(.25 + k * .2, .4 + k * .2, .05, .55, L + 4.6, L + 5.4 - k * .05, simple('bk%d' % k, ['#6b2b2b', '#2d4a5a', '#d1b26f', '#3d5a3d', '#7a6a5a'][k], .6))

@fu
def washer(L, d):
    x0, y0, x1, y1 = d['r']
    box(x0, y0, x1, y1, L, L + 2.8, M['white'], .05)
    cyl((x0 + x1) / 2, y0, L + 1.3, L + 1.3, 0, M['white'], 8)  # placeholder (no-op)
    c = cyl((x0 + x1) / 2, L + 1.35, y0 - .05, y0 + .01, .6, M['chrome'], 40, axis='Y')
    cyl((x0 + x1) / 2, L + 1.35, y0 - .06, y0 - .04, .48, M['tint'], 40, axis='Y')
    box(x0 + .2, y0 - .02, x1 - .2, y0, L + 2.4, L + 2.65, M['black'])

@fu
def bistro(L, d):
    x0, y0, x1, y1 = d['r']; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    cyl(cx, cy, L + 2.4, L + 2.5, 1.1, M['woodl'], 48); cyl(cx, cy, L, L + 2.4, .08, M['black'], 12); cyl(cx, cy, L, L + .05, .7, M['black'], 32)
    for dx in (-1.6, 1.6):
        Fc = Frame((cx + dx - .8, cy - .8, cx + dx + .8, cy + .8), '+x' if dx < 0 else '-x')
        for u in (.2, 1.4):
            for v in (.2, 1.4): Fc.box(u - .05, u + .05, v - .05, v + .05, L, L + 1.5, M['black'])
        Fc.box(.1, 1.5, .1, 1.5, L + 1.45, L + 1.55, M['woodl'], .03)
        Fc.box(.1, 1.5, .05, .15, L + 1.55, L + 2.9, M['black'], .02)
    cyl(cx, cy, L + 2.5, L + 2.9, .2, M['ceramic'], 20, .15)

@fu
def desk2(L, d): pass

@fu
def bike(L, d):
    """scooter, long axis along y, front towards the road (-y)"""
    x0, y0, x1, y1 = d['r']; cx = (x0 + x1) / 2
    wr = .85; fy, ry = y0 + 1.0, y1 - 1.1
    for y in (fy, ry):
        cyl(y, L + wr, cx - .25, cx + .25, wr, M['rubber'], 40, axis='X').location.x = (cx - .25) * FT
        t = cyl(y, L + wr, cx - .27, cx + .27, wr * .6, M['steel'], 32, axis='X')
    # body: rear cowl, floorboard, apron
    body = box(cx - .65, ry - 1.6, cx + .65, ry + .6, L + 1.2, L + 2.6, M['scooter'], name='cowl'); bevel(body, .12, 3); subsurf(body, 2)
    box(cx - .55, fy + .9, cx + .55, ry - 1.4, L + .9, L + 1.25, M['black'], .05)
    ap = box(cx - .6, fy - .2, cx + .6, fy + 1.0, L + 1.1, L + 3.6, M['scooter'], name='apron'); bevel(ap, .15, 3); subsurf(ap, 2)
    seat = box(cx - .5, ry - 1.9, cx + .5, ry + .3, L + 2.6, L + 2.95, M['rubber'], name='seat'); bevel(seat, .1, 3); subsurf(seat, 2)
    box(cx - 1.0, fy + .2, cx + 1.0, fy + .45, L + 3.75, L + 3.9, M['black'], .03)   # handlebar
    box(cx - .35, fy - .3, cx + .35, fy + .3, L + 3.6, L + 4.0, M['scooter'], .1)
    box(cx - .2, fy - .32, cx + .2, fy - .28, L + 3.7, L + 3.85, M['headlens'])
    sphere(cx, fy - .1, L + 2.9, .2, M['headlens'], (1.2, .4, 1))

@fu
def car(L, d):
    build_car(d['r'], L)

# ------------------------------------------------------------------ the car (procedural compact SUV, front to the road)
def loft(name, sections, mat, close_ends=True):
    """sections: list of rings (lists of (x,y,z) in metres), same length each"""
    n = len(sections[0]); v = [p for s in sections for p in s]; f = []
    for i in range(len(sections) - 1):
        for k in range(n):
            a = i * n + k; b = i * n + (k + 1) % n; f.append((a, b, b + n, a + n))
    if close_ends: f.append(tuple(range(n - 1, -1, -1))); f.append(tuple(range((len(sections) - 1) * n, len(sections) * n)))
    return mkobj(name, v, f, mat, True)

def pw(tab, t):
    for i in range(len(tab) - 1):
        (a, va), (b, vb) = tab[i], tab[i + 1]
        if a <= t <= b: return va + (vb - va) * (t - a) / (b - a) if b > a else va
    return tab[0][1] if t < tab[0][0] else tab[-1][1]

def build_car(r, L):
    x0, y0, x1, y1 = r; cx = (x0 + x1) / 2 * FT
    Lc = 4.25; front = (y0 + .3) * FT; zg = L * FT
    WF, WR, RA, WRAD = .85, 3.45, .41, .335
    TOP = [(0, .72), (.015, .76), (.05, .79), (.2, .83), (.6, .89), (.95, .96), (1.25, 1.24), (1.55, 1.47), (1.8, 1.54), (3.5, 1.53), (3.8, 1.49), (3.98, 1.42), (4.1, 1.2), (4.2, .98), (4.25, .86)]
    HW = [(0, .80), (.015, .85), (.05, .875), (.25, .885), (3.9, .885), (4.2, .87), (4.25, .83)]
    HWT = [(1.0, .80), (1.55, .70), (3.6, .69), (4.1, .66)]
    def zb(y):
        z = pw([(0, .33), (.03, .30), (.35, .27), (3.95, .29), (4.25, .38)], y)
        for yc in (WF, WR):
            if abs(y - yc) < RA: z = max(z, WRAD + math.sqrt(RA * RA - (y - yc) ** 2) - .005)
        return z
    ys = sorted(set([0, .012, .03, .06, .12, .2, .3, .45, .6, .75, .95, 1.05, 1.15, 1.3, 1.45, 1.55, 1.62, 1.75, 1.9, 2.1, 2.3, 2.5, 2.56, 2.64, 2.7, 2.9,
                     3.1, 3.3, 3.5, 3.65, 3.8, 3.9, 3.98, 4.04, 4.1, 4.16, 4.2, 4.23, 4.25] +
                    [yc + RA * math.cos(math.radians(t)) for yc in (WF, WR) for t in range(0, 181, 15)]))
    v = []; rings = []
    for y in ys:
        zt = pw(TOP, y); hw = pw(HW, y); b = zb(y); belt = min(.99, zt - .1)
        cab = zt - belt > .12
        hwt = pw(HWT, y) if cab else hw * .9
        if not cab: belt = zt - .1
        right = [(hw * .9, b), (hw, b + .1), (hw, belt - .07), (hw * .99, belt), (hwt, zt - .06), (hwt * .86, zt)]
        ring = [(0, b - .005)] + right + [(0, zt + .012)] + [(-x, z) for (x, z) in reversed(right)]
        rings.append(len(v)); v += [(cx + x, front + y, zg + z) for (x, z) in ring]
    n = 14; f = []; mats = []
    def mi(y, seg):
        side = seg in (4, 11); roof = seg in (5, 6, 7, 8, 9, 10)
        if side and 1.58 <= y < 3.9 and not (2.52 <= y < 2.68): return 1
        if side and 3.9 <= y < 4.12: return 1
        if roof and 1.0 <= y < 1.52: return 1
        if roof and 3.97 <= y < 4.18: return 1
        if side and 1.0 <= y < 1.58: return 2
        if side and 2.52 <= y < 2.68: return 2
        return 0
    for i in range(len(ys) - 1):
        for k in range(n):
            a = rings[i] + k; b = rings[i] + (k + 1) % n
            f.append((a, b, b + n, a + n)); mats.append(mi((ys[i] + ys[i + 1]) / 2, k))
    f.append(tuple(range(n - 1, -1, -1))); mats.append(0)
    f.append(tuple(range(rings[-1], rings[-1] + n))); mats.append(0)
    me = bpy.data.meshes.new('car'); me.from_pydata(v, [], f); me.update()
    for m in (M['carpaint'], M['tint'], M['black']): me.materials.append(m)
    for p, m in zip(me.polygons, mats): p.material_index = m; p.use_smooth = True
    body = bpy.data.objects.new('car', me); coll.objects.link(body)
    md = body.modifiers.new('ss', 'SUBSURF'); md.levels = md.render_levels = 2
    def mbox(x0m, y0m, x1m, y1m, z0m, z1m, mat, bv=0):
        return box(x0m / FT, (front + y0m) / FT, x1m / FT, (front + y1m) / FT, (zg + z0m) / FT, (zg + z1m) / FT, mat, bv)
    # cabin interior mass (seats/dash) + underbody / wheel wells
    mbox(cx - .62, 1.45, cx + .62, 3.85, .5, 1.05, M['black'])
    mbox(cx - .72, .25, cx + .72, Lc - .25, .2, .62, M['grille'])
    for yc in (WF, WR):
        for sgn in (-1, 1):
            # tyre + alloy
            xo = cx + sgn * (.885 - .13)
            ty = cyl(0, 0, -.11 / FT, .11 / FT, WRAD / FT, M['rubber'], 48, name='tyre'); bevel(ty, .045, 4)
            ty.rotation_euler = (0, math.pi / 2, 0); ty.location = (xo, front + yc, zg + WRAD)
            face = xo + sgn * .112
            for (rr, th, mat) in ((WRAD - .085, .012, M['steel']), (WRAD - .1, .02, M['grille']), (.07, .03, M['chrome'])):
                c = cyl(0, 0, -th / 2 / FT, th / 2 / FT, rr / FT, mat, 48); c.rotation_euler = (0, math.pi / 2, 0); c.location = (face - sgn * .004, front + yc, zg + WRAD)
            for k in range(10):
                a = k * 2 * math.pi / 10 + (.18 if k % 2 else 0)
                if k % 2: continue
                for off in (-.09, .09):
                    sp = box(-.008 / FT, -.022 / FT, .008 / FT, .022 / FT, .06 / FT, (WRAD - .09) / FT, M['steel'], .003)
                    sp.location = (face + sgn * .004, front + yc, zg + WRAD); sp.rotation_euler = (a + off, 0, 0)
            cal = box(-.02 / FT, -.08 / FT, .02 / FT, .08 / FT, -.12 / FT, .02 / FT, simple('caliper', '#a01818', .3), .005)
            cal.location = (face - sgn * .03, front + yc + .12, zg + WRAD + .1)
    # face
    for sgn in (-1, 1):
        hl = mbox(cx + sgn * .8 - .26 * (sgn > 0), -.012, cx + sgn * .8 + .26 * (sgn < 0), .06, .63, .71, M['headlens'], .008)
        mbox(cx + sgn * .8 - .24 * (sgn > 0), -.005, cx + sgn * .8 + .24 * (sgn < 0), .062, .645, .695, M['chrome'], .005)
        mbox(cx + sgn * .8 - .27 * (sgn > 0), -.016, cx + sgn * .8 + .27 * (sgn < 0), .05, .712, .726, emit('drl', '#eef4ff', 30))
        mbox(cx + sgn * .66 - .1, -.012, cx + sgn * .66 + .1, .05, .36, .42, M['grille'], .01)
        # mirror, door handles, belt chrome
        mr = mbox(cx + sgn * .95 - .09, 1.55, cx + sgn * .95 + .09, 1.72, 1.0, 1.13, M['carpaint'], .03)
        mbox(cx + sgn * .9 - .03, 1.6, cx + sgn * .9 + .03, 1.7, .98, 1.02, M['black'])
        for y in (2.1, 3.1): mbox(cx + sgn * .888 - .012, y, cx + sgn * .888 + .012, y + .16, .9, .93, M['chrome'], .004)
        mbox(cx + sgn * .893 - .006, 1.0, cx + sgn * .893 + .006, 3.9, .3, .42, M['grille'])  # side sill cladding
        mbox(cx + sgn * .885 - .005, 2.58, cx + sgn * .885 + .005, 2.6, .45, .97, M['black'])   # door shut line
        mbox(cx + sgn * .885 - .005, 1.52, cx + sgn * .885 + .005, 1.54, .45, .97, M['black'])
        mbox(cx + sgn * .885 - .005, 3.55, cx + sgn * .885 + .005, 3.57, .5, .97, M['black'])
        # taillights
        mbox(cx + sgn * .62 - .22, Lc - .09, cx + sgn * .62 + .22, Lc - .02, .95, 1.03, M['redlens'], .008)
    mbox(cx - .5, -.015, cx + .5, .05, .44, .63, M['grille'], .02)            # grille
    for k in range(5): mbox(cx - .47, -.022, cx + .47, -.012, .465 + k * .033, .472 + k * .033, M['chrome'])
    mbox(cx - .52, -.02, cx + .52, .0, .628, .638, M['chrome'])
    mbox(cx - .26, -.03, cx + .26, .02, .3, .41, M['plate'])
    mbox(cx - .75, -.01, cx + .75, .1, .25, .3, M['grille'])
    mbox(cx - .26, Lc - .03, cx + .26, Lc + .0, .55, .66, M['plate'])
    mbox(cx - .55, Lc - .05, cx + .55, Lc + .01, .99, 1.0, M['chrome'])

# ------------------------------------------------------------------ lights
def add_point(x, y, z, watts, color, radius=.1):
    ld = bpy.data.lights.new('pt', 'POINT'); ld.energy = watts; ld.color = hexrgb(color)[:3]; ld.shadow_soft_size = radius * FT
    ob = bpy.data.objects.new('pt', ld); ob.location = (x * FT, y * FT, z * FT); coll.objects.link(ob); INTERIOR_LIGHTS.append(ob); return ob

def add_area(x, y, z, w, d, watts, color, o='+y'):
    ld = bpy.data.lights.new('ar', 'AREA'); ld.shape = 'RECTANGLE'; ld.size = w * FT; ld.size_y = d * FT; ld.energy = watts; ld.color = hexrgb(color)[:3]
    ob = bpy.data.objects.new('ar', ld); ob.location = (x * FT, y * FT, z * FT); coll.objects.link(ob)
    if o in ('+x', '-x'): ob.rotation_euler = (0, 0, math.pi / 2)
    INTERIOR_LIGHTS.append(ob); return ob

INTERIOR_LIGHTS = []

# ------------------------------------------------------------------ walls with openings
OPH = {'d': (0, 7), 'link': (0, 7), 'w': (3, 7), 'v': (5.5, 7), 'o': (0, 7.5), 's': (0, 7.5)}

def wall_top(fi, w):
    f = FLOORS[fi]; L = f['L']; typ = w[4] if len(w) > 4 else None
    if typ in ('rail', 'para'): return L + 3.5
    if fi == 3: return L + H - SLAB
    return f['top']

def build_wall(fi, w):
    f = FLOORS[fi]; L = f['L']; x0, y0, x1, y1 = w[:4]; typ = w[4] if len(w) > 4 else None
    zt = wall_top(fi, w); zb = 0 if fi == 0 else L
    along_x = (x1 - x0) >= (y1 - y0)
    if typ == 'gate' and x0 > 4:
        box(x1 - .2, y0, x1, y1, .45, 6.65, M['black']); return  # car gate slid open behind the right pier
    if typ == 'gate':
        # powder-coated slatted gate on a frame
        h = 6.2; zb = 0.45
        box(x0, y0, x1, y1, zb, zb + .2, M['black']); box(x0, y0, x1, y1, zb + h - .2, zb + h, M['black'])
        for e in (x0, x1): box(e - .08 if e == x1 else e, y0, e + .08 if e == x0 else e, y1, zb, zb + h, M['black'])
        z = zb + .3
        while z < zb + h - .3:
            box(x0 + .08, y0 + .05, x1 - .08, y1 - .05, z, z + .32, M['woodd'] if True else M['black']); z += .4
        return
    if typ == 'screen':
        # vertical timber fins between the flights, floor to slab
        n = int((x1 - x0) / .45)
        for k in range(n + 1):
            x = x0 + k * (x1 - x0) / n; box(x - .06, y0, x + .06, y1, L, zt, M['wood'], .01)
        box(x0, y0, x1, y1, zt - .25, zt, M['wood'])
        return
    if typ == 'glass':
        box(x0, y0 + .1, x1, y1 - .1, L, zt, M['glass'])
        for e in (x0, x1): box(e - .05, y0 + .05, e + .05, y1 - .05, L, zt, M['black'])
        box(x0, y0 + .05, x1, y1 - .05, L, L + .1, M['black']); box(x0, y0 + .05, x1, y1 - .05, zt - .1, zt, M['black'])
        n = max(1, round((x1 - x0) / 3.5))
        for k in range(1, n): x = x0 + (x1 - x0) * k / n; box(x - .04, y0 + .05, x + .04, y1 - .05, L, zt, M['black'])
        return
    if typ == 'rail':
        if along_x: box(x0, y0 + .1, x1, y1 - .1, L, L + 3.4, M['glass']); box(x0, y0 + .05, x1, y1 - .05, L + 3.4, L + 3.5, M['steel'], .02)
        else: box(x0 + .1, y0, x1 - .1, y1, L, L + 3.4, M['glass']); box(x0 + .05, y0, x1 - .05, y1, L + 3.4, L + 3.5, M['steel'], .02)
        return
    mat = M['ext'] if typ == 'para' else M['paint']
    ops = []
    for op in f['ops']:
        a = op['r']
        if a[0] < x1 - .01 and a[2] > x0 + .01 and a[1] < y1 - .01 and a[3] > y0 + .01 and op['t'] in OPH and not op.get('gate'):
            ops.append(op)
    s0, s1 = (x0, x1) if along_x else (y0, y1)
    def seg(a, b, z0, z1):
        if b - a < .005 or z1 - z0 < .005: return
        if along_x: box(a, y0, b, y1, z0, z1, mat)
        else: box(x0, a, x1, b, z0, z1, mat)
    ivs = sorted([(op['r'][0], op['r'][2], op) if along_x else (op['r'][1], op['r'][3], op) for op in ops], key=lambda t: t[0])
    cur = s0
    for a, b, op in ivs:
        a = max(a, s0); b = min(b, s1)
        seg(cur, a, zb, zt)
        lo, hi = OPH[op['t']]
        seg(a, b, zb, L + lo); seg(a, b, L + hi, zt)
        build_opening(fi, op, along_x, (x0, y0, x1, y1), a, b, L + lo, L + hi)
        cur = b
    seg(cur, s1, zb, zt)

def build_opening(fi, op, along_x, w, a, b, z0, z1):
    x0, y0, x1, y1 = w; t = op['t']; th = (y1 - y0) if along_x else (x1 - x0)
    def rect(p, q, d0, d1):  # p..q along wall, d0..d1 across thickness (0..th)
        if along_x: return (p, y0 + d0, q, y0 + d1)
        return (x0 + d0, p, x0 + d1, q)
    fw = .17  # frame width
    if t in ('w', 's', 'v'):
        mid = th / 2
        # frame
        box(*rect(a, b, mid - .1, mid + .1), z0, z0 + fw, M['black']); box(*rect(a, b, mid - .1, mid + .1), z1 - fw, z1, M['black'])
        box(*rect(a, a + fw, mid - .1, mid + .1), z0, z1, M['black']); box(*rect(b - fw, b, mid - .1, mid + .1), z0, z1, M['black'])
        if t == 'v':
            z = z0 + .15
            while z < z1 - .15: box(*rect(a + fw, b - fw, mid - .08, mid + .08), z, z + .06, M['frost']); z += .18
            return
        n = max(2, round((b - a) / 2.6)) if t == 'w' else 2
        for k in range(1, n):
            p = a + (b - a) * k / n; box(*rect(p - .06, p + .06, mid - .12, mid + .12), z0, z1, M['black'])
        box(*rect(a + fw, b - fw, mid - .02, mid + .02), z0 + fw, z1 - fw, M['glass'])
        # sill + chajja-style lip on the outside of external windows
        box(*rect(a - .1, b + .1, -.05, th + .05), z0 - .12, z0, M['granite'])
        return
    if t in ('d', 'link'):
        # wooden frame + leaf (closed) + handle
        box(*rect(a, a + .15, -.02, th + .02), z0, z1, M['woodd']); box(*rect(b - .15, b, -.02, th + .02), z0, z1, M['woodd'])
        box(*rect(a, b, -.02, th + .02), z1 - .15, z1, M['woodd'])
        mid = th / 2
        box(*rect(a + .15, b - .15, mid - .08, mid + .08), z0, z1 - .15, M['wood'] if t == 'd' else M['woodd'])
        for side in (mid - .1, mid + .1):
            q = b - .5 if op.get('dir', 1) > 0 else a + .5
            box(*rect(q - .25, q + .25, side - .02, side + .02), z0 + 3.4, z0 + 3.5, M['steel'])
        return

# ------------------------------------------------------------------ build the house
FIN = {'live': M['vit'], 'sleep': M['plank'], 'wet': M['btile'], 'serv': M['vit'], 'out': M['deck']}
SL = [[0, 0, 15, 22.25], [0, 22.25, 4.25, 30], [14.25, 22.25, 15, 30], [4.25, 29.25, 14.25, 30]]
T = .25 / FT; R = H / 16; sx0, sxl = ST['x0'], ST['xl']

def build():
    for fi, f in enumerate(FLOORS):
        L = f['L']
        if fi == 0:
            box(0, 0, 15, 30, 0, L, M['kota'])
        else:
            for r in SL: box(*r, L - SLAB, L, M['slab'])
            for r in SL: box(*r, L - SLAB - .001, L - SLAB, M['ceil'])
        for r in f['rooms']:
            k = r.get('k'); n = r['n']
            if k == 'stair': continue
            if fi == 0 and k != 'wet' and n != 'Stair lobby': continue
            m = M['granite'] if n == 'Stair lobby' else FIN.get(k, M['vit'])
            box(*r['r'], L, L + .03, m)
            if k == 'wet':  # tiled walls to 7 ft
                x0, y0, x1, y1 = r['r']
                for rr in ((x0, y0, x1, y0 + .02), (x0, y1 - .02, x1, y1), (x0, y0, x0 + .02, y1), (x1 - .02, y0, x1, y1)):
                    box(*rr, L, L + 7.5, M['wtile'])
        for w in f['walls']: build_wall(fi, w)
        for d in f['furn']:
            fn = FU.get(d['t'])
            if fn:
                try: fn(L, d)
                except Exception as e: print('furn fail', d['t'], e)
        # beams under the slab above (inside), ceiling lights
        if fi < 3:
            for y in HOUSE['BEAMS']: box(.75, y - .375, 14.25, y + .375, f['top'] - 1.0, f['top'], M['ceil'])
            for r in f['rooms']:
                k = r.get('k')
                if k in ('out', 'stair') or fi == 0 and k != 'wet': continue
                x0, y0, x1, y1 = r['r']; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
                for (dx, dy) in ((-1, -1), (1, -1), (-1, 1), (1, 1)) if (x1 - x0) * (y1 - y0) > 40 else ((0, 0),):
                    px, py = cx + dx * (x1 - x0) / 4, cy + dy * (y1 - y0) / 4
                    cyl(px, py, f['top'] - .03, f['top'] - .005, .22, M['lightpanel'], 24)
                    add_point(px, py, f['top'] - .4, 9 if fi else 6, '#ffe2bd', .2)
        # stair
        if fi < 3:
            for k in range(8):
                zA = L + (k + 1) * R; xa = sx0 + k * T
                box(min(xa, sxl - T), 22.25, min(xa + T, sxl), 25.625, zA - R - .3, zA, M['slab'])
                box(min(xa, sxl - T) - .05, 22.25, min(xa + T, sxl), 25.625, zA - .1, zA + .02, M['granite'])
            for k in range(8):
                zB = L + H / 2 + (k + 1) * R; xb = sxl - (k + 1) * T
                box(max(xb, sx0), 25.875, max(xb + T, sx0 + T), 29.25, zB - R - .3, zB, M['slab'])
                box(max(xb, sx0), 25.875, max(xb + T, sx0 + T) + .05, 29.25, zB - .1, zB + .02, M['granite'])
            box(sxl, 22.25, 14.25, 29.25, L + H / 2 - .5, L + H / 2, M['slab'])
            box(sxl, 22.25, 14.25, 29.25, L + H / 2 - .08, L + H / 2 + .02, M['granite'])
            plant(L + H / 2, {'r': [12.7, 27.7, 14.1, 29.1]})
            # inclined waists
            run = sxl - sx0; ang = math.atan2(H / 2, run); ln = math.hypot(run, H / 2)
            for (yc, z, sgn) in ((23.94, L + H / 4 - .55, 1), (27.56, L + H * .75 - .55, -1)):
                wb = box(-ln / 2, -1.69, ln / 2, 1.69, -.25, .25, M['slab'])
                wb.location = ((sx0 + sxl) / 2 * FT, yc * FT, z * FT); wb.rotation_euler = (0, -ang * sgn, 0)
            # handrails on the walls
            def hr(y, z0, z1, xa, xb):
                ln = math.hypot(xb - xa, z1 - z0) * FT
                c = cyl(0, 0, -ln / 2 / FT, ln / 2 / FT, .07, M['steel'], 12)
                c.location = ((xa + xb) / 2 * FT, y * FT, (z0 + z1) / 2 * FT); c.rotation_euler = (0, math.pi / 2 - math.atan2(z1 - z0, xb - xa), 0)
            hr(22.4, L + 3, L + H / 2 + 3, sx0, sxl); hr(29.1, L + H / 2 + 3, L + H + 3, sxl, sx0)
            # strip light under each tread nosing on the wall side
            for k in range(8):
                zA = L + (k + 1) * R; xa = sx0 + k * T
                box(xa + .1, 22.26, xa + T - .1, 22.3, zA - .5, zA - .45, M['cove'])
    # sky court roof
    L3 = LV[3]; RT = L3 + H - SLAB
    for r in ([0, 22, 4.25, 30], [4.25, 22, 14.25, 22.25], [14.25, 22, 15, 30], [4.25, 29.25, 14.25, 30]): box(*r, RT, RT + SLAB, M['slab'])
    for r in ([0, 22, 4.25, 22.25], [0, 29.75, 4.25, 30], [0, 22, .25, 30]): box(*r, RT + SLAB, RT + SLAB + 1.5, M['ext'])
    for (x, y) in ((4.25, 22), (14.4, 22), (4.25, 29.4), (14.4, 29.4)): box(x, y, x + .35, y + .35, RT, RT + 3, M['black'])
    box(4, 21.9, 15, 29.9, RT + 3, RT + 3.08, M['glassC'])
    for r in ((4, 21.9, 15, 22.15), (4, 29.65, 15, 29.9)): box(*r, RT + 2.8, RT + 3, M['black'])
    x = 5.0
    while x < 14.6: box(x, 21.9, x + .12, 29.9, RT + 2.85, RT + 3, M['black']); x += 1.6
    cyl(2.1, 26, RT + SLAB + .3, RT + SLAB + 4.5, 1.5, simple('tank', '#1f2224', .5), 40); cyl(2.1, 26, RT + SLAB, RT + SLAB + .3, 1.6, M['slab'], 32)
    # roof pergola with solar panels, washing canopy, clothes lines
    for (x, y) in ((1, 5.6), (13.9, 5.6), (1, 12.6), (13.9, 12.6)): box(x, y, x + .35, y + .35, L3, L3 + 8.6, M['black'])
    box(.9, 5.6, 14.35, 5.95, L3 + 8.3, L3 + 8.6, M['black']); box(.9, 12.6, 14.35, 12.95, L3 + 8.3, L3 + 8.6, M['black'])
    x = 1.2
    while x < 14.2: box(x, 5.6, x + .2, 12.95, L3 + 8.6, L3 + 8.85, M['black']); x += 1.3
    y = 5.75
    while y < 12.6:
        p = box(1, -1.65, 14.3, 1.65, -.05, .05, M['pv']); p.location = (0, (y + 1.65) * FT, (L3 + 9.0) * FT); p.rotation_euler = (.12, 0, 0)
        for k in range(1, 6): q = box(1 + k * 13.3 / 6 - .02, -1.65, 1 + k * 13.3 / 6 + .02, 1.65, .05, .06, M['steel']); q.location = p.location; q.rotation_euler = p.rotation_euler
        y += 3.45
    for (x, y) in ((8.4, 13.1), (13.9, 13.1)): box(x, y, x + .25, y + .25, L3, L3 + 7.8, M['black'])
    box(8.25, 13, 14.25, 22, L3 + 7.8, L3 + 7.88, M['glassC']); box(8.25, 13, 14.25, 13.3, L3 + 7.6, L3 + 7.8, M['black'])
    y = 16.5
    while y < 21.6: box(8.6, y - .02, 13.9, y + .02, L3 + 5.6, L3 + 5.64, M['steel']); y += 1.2
    box(8.5, 16.3, 8.65, 21.7, L3, L3 + 5.8, M['steel']); box(13.85, 16.3, 14, 21.7, L3, L3 + 5.8, M['steel'])
    for k, y in enumerate((16.5, 17.7, 18.9)):  # laundry
        for j in range(3):
            xx = 9.2 + j * 1.6 + k * .4
            mkobj('cloth', [(xx * FT, y * FT, (L3 + 5.6) * FT), ((xx + 1.1) * FT, y * FT, (L3 + 5.6) * FT), ((xx + 1.1) * FT, y * FT, (L3 + 3.6) * FT), (xx * FT, y * FT, (L3 + 3.6) * FT)],
                  [(0, 1, 2, 3)], fabric('cl%d' % ((k + j) % 4), ['#c94f4f', '#e8e2d0', '#4f74a8', '#d9b44a'][(k + j) % 4], .2))
    # front elevation features
    for fi in range(4):
        z0 = 0 if fi == 0 else LV[fi] - SLAB; z1 = LV[fi] + H - SLAB if fi < 3 else LV[3] + 3.7
        box(0, -.22, 1, 0, z0, z1, M['stone'])
    def fr(x1, x2, z1, z2, d, y0=0):
        m = M['ext']; box(x1 - .3, -d, x1, y0, z1 - .3, z2 + .3, m); box(x2, -d, x2 + .3, y0, z1 - .3, z2 + .3, m)
        box(x1 - .3, -d, x2 + .3, y0, z2, z2 + .3, m); box(x1 - .3, -d, x2 + .3, y0, z1 - .3, z1, m)
    fr(2.5, 13.5, LV[1] + 3, LV[1] + 7, .9, .25)
    box(1, -1.25, 1.6, 0, LV[2] - SLAB - .6, LV[2] + H - SLAB, M['ext']); box(14.4, -1.25, 15, 0, LV[2] - SLAB - .6, LV[2] + H - SLAB, M['ext'])
    box(1, -1.25, 15, 0, LV[3] - SLAB, LV[3] + 3.5, M['ext'])
    box(1.6, -1.25, 14.4, 0, LV[3] - SLAB - .08, LV[3] - SLAB, M['wood'])
    box(1.7, -1.2, 14.3, -1.05, LV[3] - SLAB - .12, LV[3] - SLAB - .08, M['cove'])
    box(1.6, -.9, 14.4, 0, LV[2] - SLAB - .6, LV[2], M['ext']); box(1.7, -.85, 14.3, -.7, LV[2] - SLAB - .64, LV[2] - SLAB - .6, M['cove'])
    box(1, -.6, 15, 0, LV[1] - SLAB - 1.15, LV[1], M['ext']); box(1.1, -.55, 14.9, -.4, LV[1] - SLAB - 1.19, LV[1] - SLAB - 1.15, M['cove'])
    # stilt soffit + downlights
    box(.75, 0, 14.25, 22, LV[1] - SLAB - .02, LV[1] - SLAB, M['wood'])
    for (x, y) in ((2.5, 4), (2.5, 12), (2.5, 19), (7, 5), (11.5, 5), (7, 12), (11.5, 12)):
        cyl(x, y, LV[1] - SLAB - .04, LV[1] - SLAB - .02, .2, M['lightpanel'], 20); add_point(x, y, LV[1] - SLAB - .4, 12, '#ffe2bd', .15)
    for z in (LV[0] + 7.4, LV[1] + 6.8, LV[2] + 6.8):
        box(.2, -.6, .8, -.22, z, z + .45, M['black']); box(.25, -.58, .75, -.24, z - .02, z, M['cove']); box(.25, -.58, .75, -.24, z + .45, z + .47, M['cove'])
        sp = bpy.data.lights.new('wash', 'SPOT'); sp.energy = 30; sp.color = hexrgb('#ffc27a')[:3]; sp.spot_size = 1.2; sp.shadow_soft_size = .02
        o = bpy.data.objects.new('wash', sp); coll.objects.link(o); o.location = (.5 * FT, -.4 * FT, (z - .05) * FT); o.rotation_euler = (math.pi, 0, 0); INTERIOR_LIGHTS.append(o)
        o2 = bpy.data.objects.new('wash2', sp); coll.objects.link(o2); o2.location = (.5 * FT, -.4 * FT, (z + .5) * FT); INTERIOR_LIGHTS.append(o2)
    # name plate
    cu = bpy.data.curves.new('name', 'FONT'); cu.body = 'ANSARI HOUSE'; cu.size = .85 * FT; cu.align_x = 'CENTER'; cu.extrude = .01
    t = bpy.data.objects.new('name', cu); coll.objects.link(t); t.data.materials.append(M['brass'])
    t.location = (8 * FT, -.61 * FT, (LV[1] - SLAB - .9) * FT); t.rotation_euler = (math.pi / 2, 0, 0)
    # house number
    box(4.3, -.05, 4.45, .05, .45, 6.2, M['black'])

def context():
    box(-80, -30, 100, -4, -.3, 0, M['asphalt'])
    for x in range(-75, 95, 10): box(x, -17.2, x + 5, -16.8, 0, .01, simple('paintw', '#ece8da', .6))
    box(-80, -4, 100, 0, 0, .45, M['paver']); box(-80, -4.3, 100, -4, 0, .5, M['kerb'])
    box(-80, -60, 100, -30, -.3, .45, M['paver'])
    # driveway ramp + entry path
    box(4.5, -4, 14.25, 0, .45, .5, M['kota']); box(1, -4, 4.25, 0, .45, .5, M['granite'])
    # neighbours with windows and parapets
    nbs = [(-24, 0, 0, 30, 28, 'nb1'), (15, 0, 37, 30, 22, 'nb2'), (-48, 0, -24.5, 30, 20, 'nb3'), (37.5, 0, 61, 30, 28, 'nb1'),
           (-24, 30, 0, 60, 24, 'nb2'), (15, 30, 37, 60, 26, 'nb3'), (0, 30, 15, 60, 30, 'nb1'), (61.5, 0, 80, 30, 18, 'nb2'), (-70, 0, -48.5, 30, 25, 'nb3')]
    for (a, b, c, d, h, m) in nbs:
        box(a, b, c, d, 0, h, M[m]); box(a, b - .3, c, b, h, h + 3, M[m]); box(a, b, c, d, h + 2.8, h + 3, M['slab'])
        if b == 0:
            # front windows with sunshades, ground floor shutter
            fl = 10
            z = fl
            while z + 7 < h:
                n = max(1, int((c - a) / 8))
                for k in range(n):
                    wx = a + (c - a) * (k + .5) / n
                    box(wx - 2.2, -.05, wx + 2.2, .02, z + 3, z + 7, M['tint'])
                    box(wx - 2.4, -.12, wx + 2.4, -.05, z + 2.9, z + 3, M['black'])
                    box(wx - 2.6, -1.5, wx + 2.6, 0, z + 7.2, z + 7.5, M[m])
                z += fl
            box(a + 2, -.05, c - 2, .01, 0, 8, simple('rshutter', '#8e9296', .4, .7))
    # street trees + a lamp post
    for (x, y) in ((-10, -2.2), (26, -2.2), (52, -2.2), (-38, -2.2)):
        cyl(x, y, .45, 9, .35, M['bark'], 12, .25)
        for k in range(4):
            a = rnd.uniform(0, 6.28); cyl(x, y, 7, 7.1, .1, M['bark'], 4)
            foliage(x + math.cos(a) * 2, y + math.sin(a) * 2, rnd.uniform(11, 15), rnd.uniform(3, 4.5), rnd.uniform(3, 4.5), rnd.uniform(2.2, 3.2), 1800, .5, [M['leaf'], M['leaf2']])
        for k in range(5):
            a = k * 1.25; br = cyl(0, 0, 0, 5, .12, M['bark'], 6, .05); br.location = (x * FT, y * FT, 8.5 * FT); br.rotation_euler = (.7, 0, a)
    for x in (-20, 40):
        cyl(x, -3.4, .45, 24, .25, M['black'], 12, .15); box(x - .3, -3.4, x + .3, -1, 23.6, 24, M['black']); box(x - .25, -1.6, x + .25, -1, 23.55, 23.6, M['lightpanel'])
    # parked car across the road (simple silhouette) skipped; distant ground
    box(-300, -300, 300, 300, -.35, -.3, simple('ground', '#8b8379', .95, bump=.3, bscale=50))
    for k in range(40):
        a = rnd.uniform(-90, 100); b = rnd.choice([rnd.uniform(-160, -70), rnd.uniform(70, 160)]); w = rnd.uniform(15, 30); h = rnd.uniform(18, 40)
        box(a, b, a + w, b + rnd.uniform(20, 40), 0, h, M[rnd.choice(['nb1', 'nb2', 'nb3'])])

# ------------------------------------------------------------------ world / render
def setup_world(mode):
    w = bpy.data.worlds.new('w'); scene.world = w; w.use_nodes = True; nt = w.node_tree; nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputWorld'); bg = nt.nodes.new('ShaderNodeBackground')
    sky = nt.nodes.new('ShaderNodeTexSky'); sky.sky_type = 'MULTIPLE_SCATTERING'
    elev, rot, strength = {'day': (38, 200, .45), 'dusk': (1.5, 245, .6), 'int': (45, 200, .5)}[mode]
    sky.sun_elevation = math.radians(elev); sky.sun_rotation = math.radians(rot); sky.altitude = 200; sky.air_density = 1.2; sky.aerosol_density = 1.4
    sky.sun_disc = False
    nt.links.new(sky.outputs[0], bg.inputs[0]); bg.inputs[1].default_value = strength
    nt.links.new(bg.outputs[0], out.inputs[0])
    # sun lamp (sharp shadows), matched to the sky
    sd = bpy.data.lights.new('sun', 'SUN'); sd.angle = math.radians(.6)
    sd.energy = {'day': 3.2, 'dusk': .0, 'int': 3.2}[mode]; sd.color = (1, .95, .88)
    so = bpy.data.objects.new('sun', sd); coll.objects.link(so)
    # sun from front-left-above: rotation so the sun shines from -y,-x
    so.rotation_euler = Euler((math.radians(90 - elev), 0, math.radians(rot - 180 + 180)), 'XYZ')
    so.rotation_euler = (math.radians(90 - elev), 0, math.radians(-150))
    return sky, bg

def set_interior(on, scale=1.0):
    for o in INTERIOR_LIGHTS:
        o.hide_render = not on
        if on and o.data.type in ('POINT', 'AREA', 'SPOT'):
            o.data['base'] = o.data.get('base', o.data.energy); o.data.energy = o.data['base'] * scale
    for n in ('lightpanel', 'cove', 'lamp', 'drl'):
        m = MATS.get(n)
        if m:
            e = [x for x in m.node_tree.nodes if x.type == 'EMISSION'][0]
            e['base'] = e.get('base', e.inputs[1].default_value); e.inputs[1].default_value = e['base'] * (scale if on else 0)

def camera(pos, target, lens=24, shift_y=0.0):
    cd = bpy.data.cameras.new('cam'); cd.lens = lens; cd.shift_y = shift_y; cd.clip_start = .05; cd.clip_end = 500
    co = bpy.data.objects.new('cam', cd); coll.objects.link(co)
    p = Vector([c * FT for c in pos]); t = Vector([c * FT for c in target])
    co.location = p; d = t - p
    # keep verticals straight: level camera, use shift for framing
    yaw = math.atan2(d.y, d.x) - math.pi / 2; pitch = math.atan2(d.z, math.hypot(d.x, d.y))
    co.rotation_euler = (math.pi / 2 + pitch, 0, yaw)
    scene.camera = co; return co

def render(name, res, samples, exposure=0.0, look='None'):
    s = scene; s.render.engine = 'CYCLES'; s.cycles.device = 'CPU'; s.cycles.samples = samples
    s.cycles.use_adaptive_sampling = True; s.cycles.adaptive_threshold = .02
    s.cycles.use_denoising = True; s.cycles.denoiser = 'OPENIMAGEDENOISE'
    s.cycles.max_bounces = 8; s.cycles.diffuse_bounces = 4; s.cycles.glossy_bounces = 4; s.cycles.transmission_bounces = 8
    s.cycles.caustics_reflective = False; s.cycles.caustics_refractive = False; s.cycles.blur_glossy = 1.0
    s.cycles.sample_clamp_indirect = 6
    s.render.resolution_x, s.render.resolution_y = res; s.render.resolution_percentage = 100
    s.view_settings.view_transform = 'AgX'; s.view_settings.exposure = exposure
    try: s.view_settings.look = look
    except Exception: pass
    s.render.image_settings.file_format = 'JPEG'; s.render.image_settings.quality = 88
    s.render.filepath = os.path.join(HERE, 'out', name + '.jpg')
    bpy.ops.render.render(write_still=True)

build(); context()
if SAVE: bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'house.blend'))

VIEWS_DEF = {
    # name: (world, interior lights scale, cam pos ft, target ft, lens, exposure, shift, portrait)
    'front':   ('day', .0, (7.5, -36, 5.4), (7.5, 0, 5.4), 24, -0.5, .22, 1),
    'dusk':    ('dusk', 1.0, (-4, -36, 5.2), (7.5, 0, 5.2), 24, 1.0, .22, 1),
    'car':     ('day', .6, (3.2, -9, 4.4), (8.5, 6, 2.6), 35, .1, 0, 0),
    'living':  ('int', .8, (12.3, 10.7, 5.2), (1.5, 3, 3.5), 16, .6, 0, 0),
    'kitchen': ('int', .8, (1.2, 21.6, 5.2), (11, 14, 4.0), 16, .8, 0, 0),
    'master':  ('int', .8, (1.6, 9.7, 5.0), (12, 5.5, 3.0), 16, .6, 0, 0),
    'bath':    ('int', 1.0, (4.4, 10.5, 5.2), (12, 13, 3.6), 14, .6, 0, 0),
    'stair':   ('int', .8, (12.8, 23.0, 5.0), (6, 27.5, 13), 14, .7, 0, 1),
    'stair2':  ('int', .8, (2.0, 23.2, 5.0), (12, 26, 7), 14, .7, 0, 0),
    'bed2':    ('int', .8, (4.7, 14.8, 5.0), (14, 19.5, 3.3), 16, .7, 0, 0),
    'parking': ('day', .6, (2.4, -6, 4.6), (9, 8, 3.0), 18, .1, 0, 0),
    'roof':    ('day', .0, (4.2, 4.4, 5.6), (9.5, 20, 3.5), 16, 0.0, 0, 0),
    'aerial':  ('day', .0, (55, -55, 80), (7.5, 14, 22), 30, -0.3, 0, 0),
}
PANOS = {
    # name: (floor index or None, x, y, eye height above that floor, world, interior light scale, exposure, yaw deg so the view opens facing +y)
    'p_street':  (None, 7.5, -14, 5.4, 'day', .0, -.4, 0),
    'p_parking': (0, 2.6, 9, 5.0, 'day', .7, .2, 0),
    'p_living':  (1, 8.5, 7.4, 5.0, 'int', .8, .6, 180),
    'p_kitchen': (1, 10.2, 16.4, 5.0, 'int', .8, .7, 90),
    'p_stair':   (1, 2.5, 25.5, 5.0, 'int', .8, .7, -90),
    'p_master':  (2, 5.2, 6.6, 5.0, 'int', .8, .6, -90),
    'p_bed2':    (2, 6.0, 16.6, 5.0, 'int', .8, .7, -90),
    'p_bath':    (2, 6.9, 12.6, 5.0, 'int', 1.0, .6, -90),
    'p_roof':    (3, 7.8, 11.8, 5.2, 'day', .0, .0, 0),
}
def pano(name, res, samples):
    fl, x, y, eye, world, il, exp, yaw = PANOS[name]
    for o in list(bpy.data.objects):
        if o.type == 'CAMERA' or o.name.startswith('sun'): bpy.data.objects.remove(o)
    setup_world(world); set_interior(il > 0, il if il > 0 else 1)
    cd = bpy.data.cameras.new('pano'); cd.type = 'PANO'; cd.panorama_type = 'EQUIRECTANGULAR'; cd.clip_start = .05
    co = bpy.data.objects.new('pano', cd); coll.objects.link(co)
    z = (0.45 if fl is None else LV[fl]) + eye
    co.location = (x * FT, y * FT, z * FT); co.rotation_euler = (math.pi / 2, 0, math.radians(yaw)); scene.camera = co
    render(name, res, samples, exp)

def turntable(n, res, samples, start=0):
    for o in list(bpy.data.objects):
        if o.type == 'CAMERA' or o.name.startswith('sun'): bpy.data.objects.remove(o)
    setup_world('day'); set_interior(False)
    for k in range(start, n):
        a = math.radians(-60 + 120 * k / (n - 1))
        for o in list(bpy.data.objects):
            if o.type == 'CAMERA': bpy.data.objects.remove(o)
        pos = (7.5 + 72 * math.sin(a), 12 - 72 * math.cos(a), 58)
        camera(pos, (7.5, 12, 20), 34, 0)
        render('t%02d' % k, res, samples, -.3)
        print('turn', k, flush=True)

for v in VIEWS:
    if v.startswith('p_'):
        pano(v, (RES[0], RES[0] // 2), SAMPLES); print('rendered', v, flush=True); continue
    if v.startswith('turn'):
        turntable(int(v[4:] or 30), RES, SAMPLES, int(os.environ.get('TT_START', 0))); continue
    world, il, pos, tgt, lens, exp, sh, por = VIEWS_DEF[v]
    for o in list(bpy.data.objects):
        if o.type == 'CAMERA' or o.name.startswith('sun'): bpy.data.objects.remove(o)
    LVL = {'living': 1, 'kitchen': 1, 'master': 2, 'bath': 2, 'bed2': 2, 'stair': 1, 'stair2': 1, 'roof': 3}.get(v)
    pos = list(pos); tgt = list(tgt)
    if LVL is not None: pos[2] += LV[LVL]; tgt[2] += LV[LVL]
    if v == 'stair': pos[2] = LV[1] + H / 2 + 5.0; tgt[2] = LV[3] + 6
    setup_world(world); set_interior(il > 0, il if il > 0 else 1)
    camera(pos, tgt, lens, sh)
    render(v, (RES[1], int(RES[1] * 1.3)) if por else RES, SAMPLES, exp)
    print('rendered', v)
