# Ansari House 15x31 - Blender scene builder
# Run:  blender -b -P build_house.py -- --view front --out renders/front.png [--res 1200x1600] [--samples 64] [--save file.blend]
# Plan coordinates are in feet (x: left->right facing the house from the road, y: road->back).
# Heights are in metres. 1 Blender unit = 1 m.
import bpy, bmesh, math, sys, os, random
from mathutils import Vector

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
def arg(k, d):
    return argv[argv.index(k) + 1] if k in argv else d
VIEW = arg('--view', 'front')
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = arg('--out', os.path.join(HERE, '..', 'renders', VIEW + '.png'))
RES = [int(v) for v in arg('--res', '1200x1600').split('x')]
SAMPLES = int(arg('--samples', '64'))
SAVE = arg('--save', '')
ENGINE = arg('--engine', 'eevee')          # eevee | cycles
CARF = arg('--car', '')                    # optional car model (.glb/.gltf/.fbx/.obj) to place in the parking
ASSETS = os.path.join(HERE, 'assets')      # Poly Haven CC0 models, textures and HDRIs
if not CARF and os.path.exists(os.path.join(ASSETS, 'car', 'CarConcept.glb')): CARF = os.path.join(ASSETS, 'car', 'CarConcept.glb')
if CARF == 'none': CARF = ''
HDRI_STR = float(arg('--hdri', '0.9'))
HDRI_ROT = float(arg('--hdri-rot', '0'))
EXPO = arg('--exposure', '')
random.seed(7)

FT = 0.3048
H, G0, SLAB = 3.0, 0.18, 0.125
LV = [G0 + i * H for i in range(4)]
def f(v): return v * FT

bpy.ops.wm.read_factory_settings(use_empty=True)
SC = bpy.context.scene

# ---------------------------------------------------------------- collections
def coll(name):
    c = bpy.data.collections.new(name); SC.collection.children.link(c); return c
CUR = [coll('House')]

# ---------------------------------------------------------------- materials
def bsdf_mat(name, color=(0.8, 0.8, 0.8), rough=0.5, metal=0.0, trans=0.0, ior=1.45, coat=0.0, emit=None, estr=0.0, alpha=1.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; p = nt.nodes.get('Principled BSDF')
    def s(k, v):
        if k in p.inputs: p.inputs[k].default_value = v
    s('Base Color', (*color, 1)); s('Roughness', rough); s('Metallic', metal)
    s('Transmission Weight', trans); s('IOR', ior); s('Coat Weight', coat)
    if emit: s('Emission Color', (*emit, 1)); s('Emission Strength', estr)
    if alpha < 1: s('Alpha', alpha)
    if trans > 0:
        for k, v in (('surface_render_method', 'DITHERED'), ('use_raytrace_refraction', True), ('use_screen_refraction', True), ('blend_method', 'HASHED')):
            try: setattr(m, k, v)
            except Exception: pass
    return m, nt, p

def srgb(h):
    h = h.lstrip('#'); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c)

def add_noise_bump(nt, p, scale=40, strength=0.15, dist=0.002):
    tc = nt.nodes.new('ShaderNodeTexCoord'); nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = scale
    bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = strength; bp.inputs['Distance'].default_value = dist
    nt.links.new(tc.outputs['Object'], nz.inputs['Vector']); nt.links.new(nz.outputs['Fac'], bp.inputs['Height']); nt.links.new(bp.outputs['Normal'], p.inputs['Normal'])

def color_var(nt, p, c1, c2, scale=3, detail=4):
    tc = nt.nodes.new('ShaderNodeTexCoord'); nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = scale; nz.inputs['Detail'].default_value = detail
    cr = nt.nodes.new('ShaderNodeValToRGB'); cr.color_ramp.elements[0].color = (*c1, 1); cr.color_ramp.elements[1].color = (*c2, 1)
    nt.links.new(tc.outputs['Object'], nz.inputs['Vector']); nt.links.new(nz.outputs['Fac'], cr.inputs['Fac']); nt.links.new(cr.outputs['Color'], p.inputs['Base Color'])

def tiles_mat(name, c1, c2, grout, size_m, rough=0.25, axis='XY'):
    m, nt, p = bsdf_mat(name, c1, rough)
    tc = nt.nodes.new('ShaderNodeTexCoord'); mp = nt.nodes.new('ShaderNodeMapping')
    if axis == 'XZ': mp.inputs['Rotation'].default_value = (math.pi / 2, 0, 0)
    br = nt.nodes.new('ShaderNodeTexBrick'); br.inputs['Scale'].default_value = 1.0 / size_m
    br.inputs['Color1'].default_value = (*c1, 1); br.inputs['Color2'].default_value = (*c2, 1); br.inputs['Mortar'].default_value = (*grout, 1)
    br.inputs['Mortar Size'].default_value = 0.004 / size_m if size_m > 0.3 else 0.02; br.offset = 0.0 if size_m > 0.3 else 0.5
    br.inputs['Brick Width'].default_value = 1.0; br.inputs['Row Height'].default_value = 1.0 if size_m > 0.3 else 0.5
    nt.links.new(tc.outputs['Object'], mp.inputs['Vector']); nt.links.new(mp.outputs['Vector'], br.inputs['Vector']); nt.links.new(br.outputs['Color'], p.inputs['Base Color'])
    bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.25; bp.invert = True
    nt.links.new(br.outputs['Fac'], bp.inputs['Height']); nt.links.new(bp.outputs['Normal'], p.inputs['Normal'])
    return m

def wood_mat(name, c1, c2, rough=0.45, scale=6):
    m, nt, p = bsdf_mat(name, c1, rough)
    tc = nt.nodes.new('ShaderNodeTexCoord'); mp = nt.nodes.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (1, 12, 1)
    wv = nt.nodes.new('ShaderNodeTexWave'); wv.inputs['Scale'].default_value = scale; wv.inputs['Distortion'].default_value = 6; wv.inputs['Detail'].default_value = 3
    cr = nt.nodes.new('ShaderNodeValToRGB'); cr.color_ramp.elements[0].color = (*c1, 1); cr.color_ramp.elements[1].color = (*c2, 1)
    nt.links.new(tc.outputs['Object'], mp.inputs['Vector']); nt.links.new(mp.outputs['Vector'], wv.inputs['Vector']); nt.links.new(wv.outputs['Fac'], cr.inputs['Fac']); nt.links.new(cr.outputs['Color'], p.inputs['Base Color'])
    return m

def planks_mat(name, c1, c2):
    m, nt, p = bsdf_mat(name, c1, 0.35)
    tc = nt.nodes.new('ShaderNodeTexCoord'); br = nt.nodes.new('ShaderNodeTexBrick'); br.inputs['Scale'].default_value = 0.8
    br.inputs['Brick Width'].default_value = 1.2; br.inputs['Row Height'].default_value = 0.16; br.inputs['Mortar Size'].default_value = 0.004
    br.inputs['Color1'].default_value = (*c1, 1); br.inputs['Color2'].default_value = (*c2, 1); br.inputs['Mortar'].default_value = (*[x * 0.5 for x in c1], 1)
    nt.links.new(tc.outputs['Object'], br.inputs['Vector']); nt.links.new(br.outputs['Color'], p.inputs['Base Color'])
    return m

def stone_mat(name):
    m, nt, p = bsdf_mat(name, srgb('#8d7f6e'), 0.85)
    tc = nt.nodes.new('ShaderNodeTexCoord'); mp = nt.nodes.new('ShaderNodeMapping'); mp.inputs['Rotation'].default_value = (math.pi / 2, 0, 0)
    br = nt.nodes.new('ShaderNodeTexBrick'); br.inputs['Scale'].default_value = 5.5; br.inputs['Brick Width'].default_value = 0.9; br.inputs['Row Height'].default_value = 0.18
    br.inputs['Mortar Size'].default_value = 0.012; br.inputs['Bias'].default_value = 0.0; br.offset = 0.37
    br.inputs['Color1'].default_value = (*srgb('#a6957f'), 1); br.inputs['Color2'].default_value = (*srgb('#6e604f'), 1); br.inputs['Mortar'].default_value = (*srgb('#3a332b'), 1)
    nt.links.new(tc.outputs['Object'], mp.inputs['Vector']); nt.links.new(mp.outputs['Vector'], br.inputs['Vector']); nt.links.new(br.outputs['Color'], p.inputs['Base Color'])
    nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 25
    mx = nt.nodes.new('ShaderNodeMath'); mx.operation = 'ADD'
    nt.links.new(tc.outputs['Object'], nz.inputs['Vector']); nt.links.new(br.outputs['Fac'], mx.inputs[0]); nt.links.new(nz.outputs['Fac'], mx.inputs[1])
    bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.6; bp.invert = True
    nt.links.new(mx.outputs['Value'], bp.inputs['Height']); nt.links.new(bp.outputs['Normal'], p.inputs['Normal'])
    return m

M = {}
def mk():
    m, nt, p = bsdf_mat('Plaster', srgb('#eeebe5'), 0.85); add_noise_bump(nt, p, 60, 0.08); M['wall'] = m
    m, nt, p = bsdf_mat('Exterior', srgb('#e2ded6'), 0.8); add_noise_bump(nt, p, 30, 0.12); M['ext'] = m
    m, nt, p = bsdf_mat('Grey render', srgb('#4a4e52'), 0.7); add_noise_bump(nt, p, 30, 0.1); M['grey'] = m
    M['stone'] = stone_mat('Stone cladding')
    M['vit'] = tiles_mat('Vitrified tiles', srgb('#e4ddd2'), srgb('#ddd5c8'), srgb('#c9c1b4'), 0.6, 0.18)
    M['plank'] = planks_mat('Wood floor', srgb('#9a7353'), srgb('#86613f'))
    M['btile'] = tiles_mat('Bath tiles', srgb('#b9bcbd'), srgb('#b0b3b4'), srgb('#e8e8e6'), 0.3, 0.35)
    M['kota'] = tiles_mat('Stilt stone', srgb('#7d837c'), srgb('#747a72'), srgb('#5d625c'), 0.6, 0.7)
    M['deck'] = planks_mat('Deck', srgb('#7a5638'), srgb('#6a4a2f'))
    M['granite'], nt, p = bsdf_mat('Granite', srgb('#2a2a2c'), 0.22)[0:3]; color_var(nt, p, srgb('#1e1e20'), srgb('#4a4a4e'), 60, 8)
    M['quartz'], nt, p = bsdf_mat('Quartz', srgb('#efede8'), 0.15)[0:3]; color_var(nt, p, srgb('#f2f0eb'), srgb('#d8d5ce'), 8, 6)
    M['marble'], nt, p = bsdf_mat('Marble', srgb('#f1efea'), 0.12)[0:3]; color_var(nt, p, srgb('#f4f2ee'), srgb('#bdb8ae'), 3, 12)
    M['wood'] = wood_mat('Teak', srgb('#74492a'), srgb('#5e3a20'), 0.45, 3.0)
    M['oak'] = wood_mat('Oak', srgb('#b5916a'), srgb('#a5825c'), 0.5, 2.5)
    M['walnut'] = wood_mat('Walnut', srgb('#5e3e2a'), srgb('#4e3222'), 0.4, 2.0)
    M['glass'] = bsdf_mat('Glass', (0.9, 0.95, 0.97), 0.02, 0, 1.0, 1.45)[0]
    M['tint'] = bsdf_mat('Tinted glass', srgb('#2b3236'), 0.03, 0, 0.92, 1.5)[0]
    M['frost'] = bsdf_mat('Frosted glass', (0.92, 0.95, 0.96), 0.35, 0, 0.85, 1.45)[0]
    M['black'] = bsdf_mat('Black metal', srgb('#17181a'), 0.38, 0.6)[0]
    M['steel'] = bsdf_mat('Steel', srgb('#c9ccce'), 0.2, 1.0)[0]
    M['chrome'] = bsdf_mat('Chrome', (0.95, 0.95, 0.95), 0.06, 1.0)[0]
    M['ceramic'] = bsdf_mat('Ceramic', srgb('#f6f6f4'), 0.08, 0, 0, 1.5, 0.6)[0]
    M['fabric'] = bsdf_mat('Sofa fabric', srgb('#8a8378'), 0.95)[0]; add_noise_bump(M['fabric'].node_tree, M['fabric'].node_tree.nodes['Principled BSDF'], 400, 0.2)
    M['fabric2'] = bsdf_mat('Cushion fabric', srgb('#c9bfae'), 0.95)[0]
    M['accent'] = bsdf_mat('Accent cushion', srgb('#b5652e'), 0.9)[0]
    M['linen'] = bsdf_mat('Bed linen', srgb('#f2efe8'), 0.9)[0]
    M['throw'] = bsdf_mat('Throw', srgb('#3e5a6b'), 0.9)[0]
    M['leather'] = bsdf_mat('Leather', srgb('#5c3b26'), 0.45)[0]
    M['cab'] = bsdf_mat('Kitchen shutters', srgb('#2f3b36'), 0.35)[0]
    M['cab2'] = bsdf_mat('Upper cabinets', srgb('#e7e2d8'), 0.3)[0]
    M['ward'] = bsdf_mat('Wardrobe laminate', srgb('#d9cdb9'), 0.4)[0]
    M['rubber'] = bsdf_mat('Tyre', srgb('#151515'), 0.7)[0]
    M['paint'] = bsdf_mat('Car paint', srgb('#7a1621'), 0.25, 0.4, 0, 1.45, 1.0)[0]
    M['carglass'] = bsdf_mat('Car glass', srgb('#121619'), 0.03, 0.3, 0.3, 1.5)[0]
    M['plastic'] = bsdf_mat('Black plastic', srgb('#111213'), 0.5)[0]
    M['headl'] = bsdf_mat('Headlight', (1, 1, 1), 0.05, 0, 0, 1.45, 0, (1, 0.97, 0.9), 4.0)[0]
    M['taill'] = bsdf_mat('Taillight', srgb('#a01010'), 0.2, 0, 0, 1.45, 0, (1, 0.05, 0.02), 2.0)[0]
    M['asphalt'], nt, p = bsdf_mat('Asphalt', srgb('#3c3e40'), 0.9)[0:3]; color_var(nt, p, srgb('#333537'), srgb('#4a4c4f'), 80, 10); add_noise_bump(nt, p, 200, 0.3)
    M['paver'] = tiles_mat('Pavers', srgb('#9a8f86'), srgb('#8a7f76'), srgb('#5c564f'), 0.2, 0.85)
    M['kerb'] = bsdf_mat('Kerb', srgb('#bdb8ae'), 0.85)[0]
    M['leaf'], nt, p = bsdf_mat('Leaves', srgb('#3f6b32'), 0.6)[0:3]; color_var(nt, p, srgb('#2f5a26'), srgb('#6f9a44'), 6, 4)
    M['soil'] = bsdf_mat('Soil', srgb('#3a2a1e'), 0.95)[0]
    M['pot'] = bsdf_mat('Planter', srgb('#4d4f52'), 0.7)[0]
    M['tv'] = bsdf_mat('TV screen', srgb('#050607'), 0.05, 0.2)[0]
    M['lamp'] = bsdf_mat('Light panel', (1, 1, 1), 0.5, 0, 0, 1.45, 0, (1, 0.88, 0.72), 6.0)[0]
    M['cove'] = bsdf_mat('Cove LED', (1, 1, 1), 0.5, 0, 0, 1.45, 0, (1, 0.8, 0.55), 0.0)[0]
    M['brass'] = bsdf_mat('Brass', srgb('#c9a24a'), 0.25, 1.0, 0, 1.45, 0, (1, 0.78, 0.4), 0.0)[0]
    M['nb1'], nt, p = bsdf_mat('Neighbour A', srgb('#bdb4a6'), 0.9)[0:3]; add_noise_bump(nt, p, 20, 0.1)
    M['nb2'], nt, p = bsdf_mat('Neighbour B', srgb('#a9a399'), 0.9)[0:3]; add_noise_bump(nt, p, 20, 0.1)
    M['nbwin'] = bsdf_mat('Neighbour window', srgb('#1e2a30'), 0.1, 0.4)[0]
    M['tank'] = bsdf_mat('Water tank', srgb('#1c1d1f'), 0.5)[0]
    M['nbframe'] = bsdf_mat('Window frame', srgb('#26282a'), 0.45, 0.3)[0]
    M['shutter'] = bsdf_mat('Shutter', srgb('#6b6e70'), 0.45, 0.6)[0]
    M['winlit'] = bsdf_mat('Lit window', srgb('#20262b'), 0.1, 0.2, 0, 1.45, 0, (1, .78, .5), 0.0)[0]
    M['rug'], nt, p = bsdf_mat('Rug', srgb('#9a8f80'), 1.0)[0:3]; color_var(nt, p, srgb('#8e8374'), srgb('#a89d8c'), 30, 2)
    M['curtain'] = bsdf_mat('Curtain', srgb('#e6dfd2'), 0.95, 0, 0.15)[0]
mk()

# ---------------------------------------------------------------- real (photo-scanned) PBR textures
def pbr(name, tex, size_m, tint=None, rough_add=0.0, nstr=1.0, rot=0.0, coat=0.0, gray=False):
    d = os.path.join(ASSETS, 'textures', tex)
    if not os.path.exists(os.path.join(d, 'diff.jpg')): return None
    m, nt, p = bsdf_mat(name)
    if coat and 'Coat Weight' in p.inputs: p.inputs['Coat Weight'].default_value = coat; p.inputs['Coat Roughness'].default_value = 0.05
    tc = nt.nodes.new('ShaderNodeTexCoord'); mp = nt.nodes.new('ShaderNodeMapping')
    s = 1.0 / size_m; mp.inputs['Scale'].default_value = (s, s, s); mp.inputs['Rotation'].default_value = (0, 0, rot)
    nt.links.new(tc.outputs['Object'], mp.inputs['Vector'])
    def img(fn, color):
        fp = os.path.join(d, fn)
        if not os.path.exists(fp): return None
        n = nt.nodes.new('ShaderNodeTexImage'); n.image = bpy.data.images.load(fp, check_existing=True)
        if not color: n.image.colorspace_settings.name = 'Non-Color'
        n.projection = 'BOX'; n.projection_blend = 0.15
        nt.links.new(mp.outputs['Vector'], n.inputs['Vector']); return n
    dif = img('diff.jpg', True)
    if tint:
        vm = nt.nodes.new('ShaderNodeVectorMath'); vm.operation = 'MULTIPLY'; vm.inputs[1].default_value = tint
        src = dif.outputs['Color']
        if gray:
            bw = nt.nodes.new('ShaderNodeRGBToBW'); nt.links.new(src, bw.inputs['Color']); src = bw.outputs['Val']
        nt.links.new(src, vm.inputs[0]); nt.links.new(vm.outputs['Vector'], p.inputs['Base Color'])
    else:
        nt.links.new(dif.outputs['Color'], p.inputs['Base Color'])
    rg = img('rough.jpg', False)
    if rg:
        if rough_add:
            ma = nt.nodes.new('ShaderNodeMath'); ma.operation = 'ADD'; ma.use_clamp = True; ma.inputs[1].default_value = rough_add
            nt.links.new(rg.outputs['Color'], ma.inputs[0]); nt.links.new(ma.outputs['Value'], p.inputs['Roughness'])
        else:
            nt.links.new(rg.outputs['Color'], p.inputs['Roughness'])
    # our procedural meshes have no UVs, so tangent-space normal maps break; use the texture as a height bump instead
    if nstr > 0:
        bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.35 * nstr; bp.inputs['Distance'].default_value = 0.002 * size_m
        nt.links.new(dif.outputs['Color'], bp.inputs['Height']); nt.links.new(bp.outputs['Normal'], p.inputs['Normal'])
    return m

PBR_INFO = {}
def use_real_textures():
    T = {
        'ext':     ('white_plaster_02', 2.5, (0.95, 0.93, 0.89), 0.0, 0.3),
        'grey':    ('plaster_grey_04', 2.0, (0.62, 0.63, 0.66), 0.0, 0.8),
        'stone':   ('stacked_stone_wall', 1.6, None, 0.0, 1.0),
        'vit':     ('marble_01', 1.5, (0.97, 0.96, 0.94), 0.0, 0.3),
        'plank':   ('laminate_floor_02', 1.7, None, 0.0, 0.6),
        'btile':   ('anti_skid_tiles', 1.8, None, 0.0, 1.0),
        'kota':    ('concrete_floor_01', 2.0, (0.85, 0.85, 0.85), 0.0, 0.8),
        'deck':    ('wood_floor_deck', 1.8, None, 0.0, 1.0),
        'granite': ('granite_tile', 2.3, (0.8, 0.8, 0.8), 0.0, 0.5),
        'wood':    ('oak_veneer_01', 1.8, (0.62, 0.46, 0.32), 0.0, 0.5),
        'oak':     ('oak_veneer_01', 1.8, None, 0.0, 0.5),
        'walnut':  ('walnut_veneer', 1.8, None, 0.0, 0.5),
        'asphalt': ('asphalt_02', 3.0, None, 0.0, 1.0),
        'paver':   ('interlocking_concrete_pavers', 1.8, None, 0.0, 1.0),
        'fabric':  ('rough_linen', 0.35, (0.55, 0.47, 0.38), 0.1, 0.0, True),
        'fabric2': ('rough_linen', 0.35, (1.15, 1.02, 0.85), 0.1, 0.0, True),
        'linen':   ('rough_linen', 0.35, (1.9, 1.85, 1.75), 0.05, 0.0, True),
        'throw':   ('rough_linen', 0.30, (0.30, 0.42, 0.48), 0.1, 0.0, True),
        'nb1':     ('concrete_wall_008', 2.7, (0.36, 0.34, 0.31), 0.0, 0.6),
        'nb2':     ('concrete_wall_008', 2.7, (0.30, 0.30, 0.29), 0.0, 0.6),
    }
    for k, v in T.items():
        tex, size, tint, ra, ns = v[:5]
        m = pbr('PBR ' + k, tex, size, tint, ra, ns, gray=(len(v) > 5 and v[5]))
        if m: M[k] = m; PBR_INFO[m.name] = (tex, size, tint, bool(len(v) > 5 and v[5]))
    M['frame'] = pbr('PBR frame', 'concrete_wall_008', 2.2, (0.05, 0.05, 0.055), 0.05, 0.8) or bsdf_mat('Frame', srgb('#2d2f32'), 0.6)[0]
    PBR_INFO[M['frame'].name] = ('concrete_wall_008', 2.2, (0.05, 0.05, 0.055), False)
    if 'oak' in M:
        M['ward'] = pbr('PBR wardrobe', 'oak_veneer_01', 1.8, (1.1, 1.05, 0.98), 0.0, 0.3) or M['ward']
        PBR_INFO[M['ward'].name] = ('oak_veneer_01', 1.8, (1.1, 1.05, 0.98), False)
use_real_textures()

def shadow_clear_glass():
    # Cycles: let sunlight pass through window glass (real windows let light in; refractive glass would block direct sun)
    for k in ('glass', 'tint', 'frost', 'carglass'):
        m = M[k]; nt = m.node_tree; out = nt.nodes['Material Output']; p = nt.nodes['Principled BSDF']
        lp = nt.nodes.new('ShaderNodeLightPath'); tr = nt.nodes.new('ShaderNodeBsdfTransparent'); mx = nt.nodes.new('ShaderNodeMixShader')
        nt.links.new(lp.outputs['Is Shadow Ray'], mx.inputs['Fac']); nt.links.new(p.outputs['BSDF'], mx.inputs[1]); nt.links.new(tr.outputs['BSDF'], mx.inputs[2])
        nt.links.new(mx.outputs['Shader'], out.inputs['Surface'])
if ENGINE == 'cycles': shadow_clear_glass()

# ---------------------------------------------------------------- mesh helpers
def link(ob, c=None):
    (c or CUR[0]).objects.link(ob); return ob

def boxm(X1, Y1, X2, Y2, z0, z1, m, name='box', bevel=0.0, seg=3, subd=0, smooth=False):
    if X2 < X1: X1, X2 = X2, X1
    if Y2 < Y1: Y1, Y2 = Y2, Y1
    v = [(X1, Y1, z0), (X2, Y1, z0), (X2, Y2, z0), (X1, Y2, z0), (X1, Y1, z1), (X2, Y1, z1), (X2, Y2, z1), (X1, Y2, z1)]
    fc = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    me = bpy.data.meshes.new(name); me.from_pydata(v, [], fc); me.update(); me.materials.append(m)
    ob = bpy.data.objects.new(name, me); link(ob)
    if bevel > 0:
        b = ob.modifiers.new('bev', 'BEVEL'); b.width = bevel; b.segments = seg; b.harden_normals = True
        smooth = True
    if subd:
        s = ob.modifiers.new('sub', 'SUBSURF'); s.levels = subd; s.render_levels = subd; smooth = True
    if smooth:
        for pl in me.polygons: pl.use_smooth = True
    return ob

def box(x1, y1, x2, y2, z0, z1, m, name='box', **kw):
    return boxm(f(x1), f(y1), f(x2), f(y2), z0, z1, m, name, **kw)

def cylm(x, y, z0, z1, r, m, name='cyl', seg=32, r2=None, axis='Z', bevel=0.0):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=(r if r2 is None else r2), depth=(z1 - z0))
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); me.materials.append(m)
    for pl in me.polygons: pl.use_smooth = True
    ob = bpy.data.objects.new(name, me); link(ob)
    if axis == 'Z': ob.location = (x, y, (z0 + z1) / 2)
    elif axis == 'X': ob.rotation_euler = (0, math.pi / 2, 0); ob.location = (x, y, z0)
    if bevel:
        b = ob.modifiers.new('bev', 'BEVEL'); b.width = bevel; b.segments = 3; b.harden_normals = True
    return ob

def ico(x, y, z, r, m, name='ico', sub=3, sx=1, sy=1, sz=1, disp=0.0):
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); me.materials.append(m)
    for pl in me.polygons: pl.use_smooth = True
    ob = bpy.data.objects.new(name, me); link(ob); ob.location = (x, y, z); ob.scale = (sx, sy, sz)
    if disp:
        t = bpy.data.textures.get('leafclouds') or bpy.data.textures.new('leafclouds', 'CLOUDS'); t.noise_scale = 0.12
        d = ob.modifiers.new('disp', 'DISPLACE'); d.texture = t; d.strength = disp
    return ob

# ---------------------------------------------------------------- real models (Poly Haven glTF)
_ASSET_CACHE = {}
def _import_model(path):
    before = set(bpy.data.objects)
    ext = path.lower().rsplit('.', 1)[-1]
    if ext in ('gltf', 'glb'): bpy.ops.import_scene.gltf(filepath=path)
    elif ext == 'fbx': bpy.ops.import_scene.fbx(filepath=path)
    elif ext == 'obj': bpy.ops.wm.obj_import(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    for o in new:
        for c in list(o.users_collection): c.objects.unlink(o)
    return new

def asset(name, x, y, z, rz=0.0, h=None, w=None, keep=None, path=None):
    """Place a model with its bottom-centre at plan point (x, y) feet, height z metres.
    rz: degrees; 0 = model faces the road (-y), 90 = faces +x (right), 180 = faces back, -90 = faces left.
    h / w: scale so the model is h metres tall / w metres wide (its own x size)."""
    if path is None:
        d = os.path.join(ASSETS, 'models', name)
        if not os.path.isdir(d): print('asset missing', name); return None
        path = os.path.join(d, [fn for fn in os.listdir(d) if fn.endswith('.gltf')][0])
    key = (path, tuple(keep) if keep else None)
    if key not in _ASSET_CACHE:
        objs = _import_model(path)
        if keep:
            for o in [o for o in objs if o.type == 'MESH' and not any(k in o.name for k in keep)]:
                objs.remove(o); bpy.data.objects.remove(o)
        _ASSET_CACHE[key] = (objs, True)
    objs, fresh = _ASSET_CACHE[key]
    if not fresh:
        mp = {}
        for o in objs:
            c = o.copy(); mp[o] = c
        for o, c in mp.items():
            if o.parent in mp: c.parent = mp[o.parent]
        objs = list(mp.values())
    else:
        _ASSET_CACHE[key] = (objs, False)
    root = bpy.data.objects.new(name + '_root', None); link(root)
    for o in objs:
        CUR[0].objects.link(o)
        if o.parent is None or o.parent not in objs: o.parent = root
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in objs if o.type == 'MESH' for c in o.bound_box]
    if not pts: return root
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    s = 1.0
    if h: s = h / max(1e-4, mx.z - mn.z)
    if w: s = w / max(1e-4, mx.x - mn.x)
    c = Vector(((mn.x + mx.x) / 2, (mn.y + mx.y) / 2, mn.z)) * s
    a = math.radians(rz)
    rc = Vector((c.x * math.cos(a) - c.y * math.sin(a), c.x * math.sin(a) + c.y * math.cos(a), c.z))
    root.scale = (s, s, s); root.rotation_euler = (0, 0, a)
    root.location = Vector((f(x), f(y), z)) - rc
    return root

# ---------------------------------------------------------------- plan data (feet)
SIDE = [[0, 0, .75, 31], [14.25, 0, 15, 31], [0, 30.25, 15, 31]]
BW = [[5.25, 24, 14.25, 24.25], [5.25, 27.2, 11, 27.3, 'rail']]
DCT = [13.5, 14, 14.25, 14.75]
LNK = {'r': [1.5, 30.25, 4.5, 31], 't': 'link'}
FLOORS = [
 dict(rooms=[('serv', [.75, .25, 14.25, 19.5]), ('serv', [.75, 19.5, 5.25, 24]), ('serv', [5.5, 19.75, 10, 24]), ('wet', [10.25, 19.75, 14.25, 24]), ('lobby', [.75, 24.25, 5.25, 30.25])],
      walls=SIDE + BW + [[5.5, 19.5, 14.25, 19.75], [5.25, 19.5, 5.5, 24], [10, 19.75, 10.25, 24], DCT],
      ops=[{'r': [10.75, 19.5, 13.25, 19.75], 't': 'd', 'dir': 1}, {'r': [6, 19.5, 9.5, 19.75], 't': 'o'}, LNK]),
 dict(rooms=[('out', [.75, 0, 14.25, 2.5]), ('live', [.75, 2.5, 14.25, 11.25]), ('live', [4.33, 11.25, 14.25, 17.6]), ('live', [.75, 11.25, 4.33, 11.5]), ('wet', [.75, 11.5, 4.08, 15.25]), ('live', [.75, 15.25, 4.33, 24]), ('serv', [4.33, 17.6, 14.25, 24]), ('lobby', [.75, 24.25, 5.25, 30.25])],
      walls=SIDE + BW + [[.75, 2.5, 14.25, 2.75, 'glass'], [.75, 0, 14.25, .25, 'rail'], [.75, 11.25, 4.08, 11.5], [4.08, 11.5, 4.33, 15.25], [.75, 15.25, 4.33, 15.5], [4.08, 17.6, 4.33, 24], DCT],
      ops=[{'r': [.9, 2.5, 14.1, 2.75], 't': 'fold'}, {'r': [4.08, 12, 4.33, 14.5], 't': 'p'}, {'r': [6.5, 24, 12.5, 24.25], 't': 'hw'}, LNK]),
 dict(rooms=[('sleep', [.75, .75, 14.25, 10.75]), ('live', [.75, 11, 3.75, 24]), ('wet', [4, 11, 9, 14.75]), ('wet', [9.25, 11, 14.25, 14.75]), ('sleep', [4, 15, 14.25, 24]), ('lobby', [.75, 24.25, 5.25, 30.25])],
      walls=SIDE + BW + [[4, 24, 5.25, 24.25], [.75, .25, 14.25, .75], [.75, 10.75, 14.25, 11], [3.75, 11, 4, 24], [9, 11, 9.25, 14.75], [4, 14.75, 14.25, 15], DCT],
      ops=[{'r': [2, .25, 13, .75], 't': 'bigw'}, {'r': [1, 10.75, 3.5, 11], 't': 'd', 'dir': -1}, {'r': [10, 10.75, 12.5, 11], 't': 'p'}, {'r': [5, 14.75, 7.5, 15], 't': 'p'}, {'r': [3.75, 16, 4, 18.5], 't': 'd', 'dir': 1}, {'r': [6.5, 24, 12.5, 24.25], 't': 'hw'}]),
 dict(rooms=[('out', [.75, .25, 14.25, 24]), ('lobby', [.75, 24.25, 5.25, 30.25])],
      walls=[[0, 0, .75, 24, 'para'], [14.25, 0, 15, 24, 'para'], [.75, 0, 14.25, .25, 'para'], [0, 24, .75, 31], [14.25, 24, 15, 31], [0, 30.25, 15, 31]] + BW + [[.75, 24, 5.25, 24.25], [5, 24.25, 5.25, 27.2, 'rail'], DCT],
      ops=[{'r': [1.25, 24, 4.25, 24.25], 't': 'd', 'dir': -1}]),
]
FIN = {'live': 'vit', 'sleep': 'plank', 'wet': 'btile', 'serv': 'vit', 'out': 'deck', 'lobby': 'granite'}

# ---------------------------------------------------------------- walls with openings
def wall(w, ops, L, top, cut=None):
    x1, y1, x2, y2 = w[:4]; t = w[4] if len(w) > 4 else 'solid'
    hor = (x2 - x1) >= (y2 - y1)
    outer = x1 <= 0.01 or x2 >= 14.99 or y2 >= 30.99
    wm = M['ext'] if t == 'para' else M['wall']  # side/back walls are hidden outside by neighbours; inside they are painted
    lo = L; hi = L + 1.07 if t == 'para' else (L + 1.0 if t == 'rail' else top)
    if cut is not None: hi = min(hi, cut)
    if hi <= lo + 0.01: return
    mine = [o for o in ops if o['r'][0] < x2 - .01 and o['r'][2] > x1 + .01 and o['r'][1] < y2 - .01 and o['r'][3] > y1 + .01]
    segs = sorted([((o['r'][0], o['r'][2]) if hor else (o['r'][1], o['r'][3])) + (o,) for o in mine], key=lambda s: s[0])
    R = (lambda a, b: (a, y1, b, y2)) if hor else (lambda a, b: (x1, a, x2, b))
    def piece(a, b, z0, z1, m):
        z1 = min(z1, hi)
        if z1 > z0 + 0.005: box(*R(a, b), z0, z1, m, 'wall')
    def solid(a, b):
        if t in ('solid', 'para'):
            piece(a, b, lo, hi, wm)
            if t == 'para' and (cut is None or cut > hi): box(*R(a, b), hi, hi + 0.04, M['grey'], 'coping')
        elif t == 'glass':
            piece(a, b, lo, L + 2.4, M['glass']); piece(a, b, L + 2.4, hi, M['wall'])
        elif t == 'rail':
            inset = R(a, b)
            if hor: inset = (a, y1 + .05, b, y2 - .05)
            box(*inset, L + .05, min(hi, L + 1.0), M['glass'], 'rail')
            if cut is None or cut > L + 1.0: box(*R(a, b), L + 1.0, L + 1.04, M['steel'], 'handrail')
    pos = x1 if hor else y1; end = x2 if hor else y2
    for a, b, o in segs:
        a = max(a, pos); b = min(b, end)
        if a > pos + .01: solid(pos, a)
        ty = o['t']
        if ty in ('w', 'hw', 'bigw'):
            s0, s1 = {'w': (0.9, 2.1), 'hw': (1.5, 2.1), 'bigw': (0.6, 2.4)}[ty]
            piece(a, b, lo, L + s0, wm); piece(a, b, L + s1, hi, wm)
            gz1 = min(L + s1, hi)
            if gz1 > L + s0:
                gr = R(a, b)
                mid = ((gr[1] + gr[3]) / 2) if hor else ((gr[0] + gr[2]) / 2)
                gl = (a, mid - .03, b, mid + .03) if hor else (mid - .03, a, mid + .03, b)
                box(*gl, L + s0, gz1, M['glass'] if ty != 'hw' else M['frost'], 'glass')
                for c in (a, b - .15):
                    fr = (c, gl[1] - .05, c + .15, gl[3] + .05) if hor else (gl[0] - .05, c, gl[2] + .05, c + .15)
                    box(*fr, L + s0, gz1, M['black'], 'frame')
                fz = (gl[0], gl[1] - .05, gl[2], gl[3] + .05) if hor else (gl[0] - .05, gl[1], gl[2] + .05, gl[3])
                box(*fz, L + s0, L + s0 + .05, M['black'], 'frame'); box(*fz, gz1 - .05, gz1, M['black'], 'frame')
                if ty != 'hw':
                    sill = (a - .1, y1 - .25, b + .1, y1 + .05) if (hor and y1 < 1) else None
                    if sill and (cut is None or cut > L + s0): box(*sill, L + s0 - .04, L + s0, M['granite'], 'sill')
        elif ty == 'fold':
            head = L + 2.4; piece(a, b, head, hi, M['wall'])
            n = 6; w_ = (b - a) / n
            if cut is None or cut > L:
                for k in range(n):
                    p0 = a + k * w_
                    gl = (p0 + .05, y1 + .1, p0 + w_ - .05, y1 + .16) if hor else None
                    box(*gl, L + .05, min(head - .05, hi), M['glass'], 'fold')
                    box(p0, y1 + .07, p0 + .08, y1 + .19, L, min(head, hi), M['black'], 'foldframe')
                box(a, y1 + .07, b, y1 + .19, L, L + .05, M['black'], 'track')
                if hi >= head: box(a, y1 + .07, b, y1 + .19, head - .06, head, M['black'], 'track')
        elif ty in ('d', 'p', 'link', 'o'):
            head = L + 2.1
            piece(a, b, head, hi, wm)
            if ty in ('d', 'link') and (cut is None or cut > L + .3):
                th = (y1 - .03, y2 + .03) if hor else (x1 - .03, x2 + .03)
                fm = M['wood']
                if hor:
                    box(a, th[0], a + .15, th[1], L, min(head, hi), fm, 'jamb'); box(b - .15, th[0], b, th[1], L, min(head, hi), fm, 'jamb')
                else:
                    box(th[0], a, th[1], a + .15, L, min(head, hi), fm, 'jamb'); box(th[0], b - .15, th[1], b, L, min(head, hi), fm, 'jamb')
                Ld = b - a - .3; d = o.get('dir', 1 if ty == 'd' else -1)
                if hor:
                    yf = y2 if d > 0 else y1
                    box(a + .15, min(yf, yf + d * Ld), a + .27, max(yf, yf + d * Ld), L + .02, min(head - .02, hi), M['oak'] if ty == 'd' else M['wood'], 'leaf')
                else:
                    xf = x2 if d > 0 else x1
                    box(min(xf, xf + d * Ld), a + .15, max(xf, xf + d * Ld), a + .27, L + .02, min(head - .02, hi), M['oak'], 'leaf')
        pos = b
    if end > pos + .01: solid(pos, end)

def special_walls(i, L, top, cut):
    if i == 1:  # black glass sliding wall: 4 panels, two slid to the right to show it open
        y = 17.5; hi = top if cut is None else min(top, cut)
        panels = [(9.29, 11.77, 0), (11.77, 14.25, 0), (9.29, 11.77, .12), (11.77, 14.25, .12)]
        for a, b, off in panels:
            box(a + .04, y - .04 + off, b - .04, y + .04 + off, L + .03, min(L + 2.4, hi), M['tint'], 'blackglass')
            for c in (a, b - .12):
                box(c, y - .06 + off, c + .12, y + .06 + off, L, min(L + 2.4, hi), M['black'], 'bgframe')
        if cut is None:
            box(4.08, y - .2, 14.25, y + .3, L + 2.4, L + 2.5, M['black'], 'track')
            box(4.08, y - .2, 14.25, y + .3, L + 2.5, top, M['wall'], 'bulkhead')

# ---------------------------------------------------------------- slabs, floors, stair
def slab_pieces(i):
    base = [[0, 0, 15, 24.25], [0, 24.25, 5.25, 31], [14.25, 24.25, 15, 31], [5.25, 30.25, 14.25, 31]]
    if i == 3:
        base = [[0, 0, 15, 11.25], [0, 14.5, 15, 24.25], [0, 11.25, 4.5, 14.5], [8.5, 11.25, 9.75, 14.5], [13.75, 11.25, 15, 14.5]] + base[1:]
    return base

def stair(L, cut=None):
    T = 0.25 / FT; R = H / 16
    for k in range(7):
        z = L + (k + 1) * R; xa = 5.25 + k * T
        if cut is None or z <= cut: box(xa, 24.25, xa + T, 27.2, z - R, z, M['granite'], 'tread', bevel=0.005)
        zb = L + H / 2 + (k + 1) * R; xb = 11.0 - (k + 1) * T
        if cut is None: box(xb, 27.3, xb + T, 30.25, zb - R, zb, M['granite'], 'tread', bevel=0.005)
    if cut is None or L + H / 2 <= cut: box(11.0, 24.25, 14.25, 30.25, L + H / 2 - .15, L + H / 2, M['granite'], 'landing')
    if cut is not None: return
    for (y0, y1, z0, z1, x0, x1) in [(24.25, 27.2, L, L + H / 2, 5.25, 11.0), (27.3, 30.25, L + H / 2, L + H, 11.0, 5.25)]:
        ln = math.hypot(f(abs(x1 - x0)), z1 - z0); ang = math.atan2(z1 - z0, f(x1 - x0))
        ob = boxm(-ln / 2, f(y0), ln / 2, f(y1), -0.15, 0, M['wall'], 'waist')
        ob.data.transform(__import__('mathutils').Matrix.Translation((0, 0, 0)))
        ob.rotation_euler = (0, -ang, 0); ob.location = (f((x0 + x1) / 2), 0, (z0 + z1) / 2 - 0.12)

# ---------------------------------------------------------------- furniture
def sofa(x1, y1, x2, y2, face, arms=(True, True)):
    X1, Y1, X2, Y2 = f(x1), f(y1), f(x2), f(y2)
    L = CURL[0]; fab = M['fabric']
    def B(a, b, c, d, z0, z1, m=fab, bev=0.04, sub=0):
        boxm(a, b, c, d, z0, z1, m, 'sofa', bevel=bev, seg=4, subd=sub)
    back = 0.2; arm = 0.16
    e = .012  # keep the base just inside the arms so faces never overlap
    if face == '+x':
        B(X1 + e, Y1 + e, X2 - e, Y2 - e, L + .1, L + .42); B(X1, Y1 + e, X1 + back, Y2 - e, L + .42, L + .82)
        n = 3; ln = (Y2 - Y1 - (arm if arms[0] else 0) - (arm if arms[1] else 0)) / n; s0 = Y1 + (arm if arms[0] else 0)
        for k in range(n):
            B(X1 + back + .02, s0 + k * ln + .01, X2 - .02, s0 + (k + 1) * ln - .01, L + .42, L + .56, M['fabric2'], .05, 1)
            B(X1 + back, s0 + k * ln + .02, X1 + back + .16, s0 + (k + 1) * ln - .02, L + .5, L + .9, M['fabric2'], .06, 1)
        if arms[0]: B(X1, Y1, X2, Y1 + arm, L + .1, L + .64)
        if arms[1]: B(X1, Y2 - arm, X2, Y2, L + .1, L + .64)
        cylm(X1 + back + .25, s0 + .3, L + .55, L + .85, .14, M['accent'], 'pillow', 24).rotation_euler = (0.3, 0, 0)
    elif face == '-y':
        B(X1 + e, Y1 + e, X2 - e, Y2 - e, L + .1, L + .42); B(X1 + e, Y2 - back, X2 - e, Y2, L + .42, L + .82)
        n = 2; ln = (X2 - X1 - (arm if arms[1] else 0)) / n
        for k in range(n):
            B(X1 + k * ln + .01, Y1 + .02, X1 + (k + 1) * ln - .01, Y2 - back - .02, L + .42, L + .56, M['fabric2'], .05, 1)
            B(X1 + k * ln + .02, Y2 - back - .16, X1 + (k + 1) * ln - .02, Y2 - back, L + .5, L + .9, M['fabric2'], .06, 1)
        if arms[1]: B(X2 - arm, Y1, X2, Y2, L + .1, L + .64)
    for (lx, ly) in [(X1 + .06, Y1 + .06), (X2 - .06, Y1 + .06), (X1 + .06, Y2 - .06), (X2 - .06, Y2 - .06)]:
        cylm(lx, ly, L, L + .1, .02, M['black'], 'leg', 12)

def table(x1, y1, x2, y2, top_m, h=0.75, th=0.04, leg=M and None):
    L = CURL[0]; box(x1, y1, x2, y2, L + h - th, L + h, top_m, 'top', bevel=.006)
    for (lx, ly) in [(x1 + .25, y1 + .25), (x2 - .25, y1 + .25), (x1 + .25, y2 - .25), (x2 - .25, y2 - .25)]:
        box(lx - .1, ly - .1, lx + .1, ly + .1, L, L + h - th, M['black'], 'leg')

def chair(cx, cy, face):
    L = CURL[0]; X, Y = f(cx), f(cy); s = .22
    boxm(X - s, Y - s, X + s, Y + s, L + .44, L + .48, M['oak'], 'seat', bevel=.01)
    boxm(X - s + .03, Y - s + .03, X + s - .03, Y + s - .03, L + .48, L + .52, M['fabric2'], 'pad', bevel=.015, subd=1)
    by = Y + s - .03 if face == '-y' else Y - s
    boxm(X - s, by, X + s, by + .03, L + .48, L + .9, M['oak'], 'back', bevel=.008)
    for dx in (-s + .03, s - .03):
        for dy in (-s + .03, s - .03):
            boxm(X + dx - .015, Y + dy - .015, X + dx + .015, Y + dy + .015, L, L + .44, M['black'], 'leg')

def bed(x1, y1, x2, y2, head='+x', double=True):
    L = CURL[0]; X1, Y1, X2, Y2 = f(x1), f(y1), f(x2), f(y2)
    boxm(X1, Y1, X2, Y2, L + .08, L + .32, M['walnut'], 'bedframe', bevel=.02)
    if head == '+x':
        boxm(X2 - .08, Y1 - .05, X2, Y2 + .05, L, L + 1.15, M['fabric'], 'headboard', bevel=.04, seg=4)
        boxm(X1 + .03, Y1 + .03, X2 - .1, Y2 - .03, L + .32, L + .55, M['linen'], 'mattress', bevel=.06, seg=4, subd=1)
        boxm(X1 + .02, Y1 + .01, X1 + (X2 - X1) * .55, Y2 - .01, L + .5, L + .6, M['throw'], 'duvet', bevel=.05, seg=4, subd=1)
        n = 2 if double else 1
        for k in range(n):
            ya = Y1 + .1 + k * (Y2 - Y1 - .2) / n; yb = ya + (Y2 - Y1 - .2) / n - .06
            boxm(X2 - .5, ya, X2 - .14, yb, L + .55, L + .7, M['linen'], 'pillow', bevel=.05, seg=4, subd=1)
    for (lx, ly) in [(X1 + .05, Y1 + .05), (X1 + .05, Y2 - .05)]:
        boxm(lx - .03, ly - .03, lx + .03, ly + .03, L, L + .08, M['black'], 'leg')

def cabinet(x1, y1, x2, y2, h, m, face=None, z=0.0, doors=0):
    L = CURL[0]; box(x1, y1, x2, y2, L + z, L + z + h, m, 'cab', bevel=.004)
    if doors and face:
        X1, Y1, X2, Y2 = f(x1), f(y1), f(x2), f(y2)
        for k in range(1, doors):
            if face in ('+x', '-x'):
                xx = X2 + .002 if face == '+x' else X1 - .006; yy = Y1 + (Y2 - Y1) * k / doors
                boxm(xx, yy - .002, xx + .004, yy + .002, L + z + .02, L + z + h - .02, M['black'], 'gap')
            else:
                yy = Y1 - .006 if face == '-y' else Y2 + .002; xx = X1 + (X2 - X1) * k / doors
                boxm(xx - .002, yy, xx + .002, yy + .004, L + z + .02, L + z + h - .02, M['black'], 'gap')

def kitchen():
    L = CURL[0]
    cabinet(4.33, 22, 14.25, 24, .86, M['cab'], '-y', .1, 8); box(4.33, 21.9, 14.25, 24, L + .96, L + 1.0, M['quartz'], 'counter', bevel=.004)
    cabinet(12.25, 17.6, 14.25, 22, .86, M['cab'], '-x', .1, 3); box(12.15, 17.6, 14.25, 22, L + .96, L + 1.0, M['quartz'], 'counter', bevel=.004)
    box(4.33, 22, 14.25, 24, L, L + .1, M['black'], 'plinth'); box(12.25, 17.6, 14.25, 22, L, L + .1, M['black'], 'plinth')
    box(4.33, 23.85, 14.25, 24, L + 1.0, L + 1.6, M['vit'], 'backsplash'); box(14.1, 17.6, 14.25, 22, L + 1.0, L + 1.6, M['vit'], 'backsplash')
    cabinet(6.5, 23.0, 12.25, 24, .75, M['cab2'], '-y', 1.6, 4)
    box(8.2, 22.4, 10.4, 23.6, L + 1.0, L + 1.015, M['tv'], 'hob')
    for (cx, cy) in [(8.7, 22.8), (9.9, 22.8), (8.7, 23.3), (9.9, 23.3)]: cylm(f(cx), f(cy), L + 1.015, L + 1.02, .07, M['steel'], 'burner', 20)
    box(8.0, 22.9, 10.6, 24, L + 1.75, L + 1.95, M['steel'], 'hood', bevel=.01); box(8.9, 23.5, 9.7, 24, L + 1.95, L + H - SLAB, M['steel'], 'flue')
    box(12.6, 18.6, 13.9, 20.4, L + .82, L + 1.0, M['steel'], 'sink'); cylm(f(14.0), f(19.5), L + 1.0, L + 1.35, .015, M['chrome'], 'tap', 12)
    box(5.9, 18.4, 10.4, 19.8, L + .1, L + .96, M['cab'], 'island', bevel=.004); box(5.8, 18.3, 10.5, 19.9, L + .96, L + 1.0, M['quartz'], 'islandtop', bevel=.004)
    box(4.33, 20.25, 6.2, 22, L, L + 1.85, M['steel'], 'fridge', bevel=.01); box(5.2, 20.2, 5.25, 21.9, L + .2, L + 1.8, M['black'], 'fridgegap')

def wc(cx, cy, face):
    L = CURL[0]; X, Y = f(cx), f(cy); sgn = -1 if face == '-y' else 1
    boxm(X - .19, Y, X + .19, Y + sgn * .18, L + .35, L + .75, M['ceramic'], 'cistern', bevel=.03, seg=4)
    b = cylm(X, Y + sgn * .42, L, L + .4, .2, M['ceramic'], 'bowl', 32, .17); b.scale = (1, 1.35, 1)
    s = cylm(X, Y + sgn * .42, L + .4, L + .43, .21, M['ceramic'], 'seat', 32); s.scale = (1, 1.35, 1)

def basin(x1, y1, x2, y2, face):
    L = CURL[0]; box(x1, y1, x2, y2, L + .55, L + .82, M['oak'], 'vanity', bevel=.006); box(x1, y1, x2, y2, L + .82, L + .85, M['quartz'], 'vtop')
    b = cylm(f((x1 + x2) / 2), f((y1 + y2) / 2), L + .85, L + .97, .2, M['ceramic'], 'basin', 32, .22); b.scale = (1, .8, 1)

def shower(x1, y1, x2, y2, glass_side='x1'):
    L = CURL[0]; box(x1, y1, x2, y2, L, L + .02, M['granite'], 'tray')
    gx = x2 if glass_side == 'x2' else x1
    box(gx - .03, y1, gx + .03, y2, L, L + 2.0, M['glass'], 'showerglass')
    cylm(f((x1 + x2) / 2), f(y2) - .1 if y2 < 15 else f(y1) + .1, L + 2.05, L + 2.07, .12, M['chrome'], 'rain', 24)

def plant(x, y, h=1.0, r=.25):
    L = CURL[0]; X, Y = f(x), f(y); cylm(X, Y, L, L + .4, r * .8, M['pot'], 'pot', 24, r)
    for k in range(18):
        bl = boxm(-.03, -.006, .03, .006, 0, random.uniform(.45, h), M['leaf'], 'blade', bevel=.004, seg=2)
        a = random.uniform(0, math.pi * 2); tilt = random.uniform(.05, .32)
        bl.rotation_euler = (math.sin(a) * tilt, math.cos(a) * tilt, random.uniform(0, math.pi))
        bl.location = (X + math.cos(a) * r * .35, Y + math.sin(a) * r * .35, L + .38)

def planter(x1, y1, x2, y2, h=.45):
    L = CURL[0]; box(x1, y1, x2, y2, L, L + h, M['grey'], 'planterbox', bevel=.01); box(x1 + .1, y1 + .1, x2 - .1, y2 - .1, L + h, L + h + .01, M['soil'], 'soil')
    vert = (y2 - y1) > (x2 - x1); span = (y2 - y1) if vert else (x2 - x1)
    n = max(1, int(span / 1.6))
    for k in range(n):
        t = (k + .5) / n
        x = (x1 + x2) / 2 if vert else x1 + t * (x2 - x1)
        y = y1 + t * (y2 - y1) if vert else (y1 + y2) / 2
        r = asset('potted_plant_02', x, y, L + h - .12, random.uniform(0, 360), h=random.uniform(.75, 1.0), keep=['leaves'])
        if r is None: ico(f(x), f(y), L + h + .18, .22, M['leaf'], 'shrub', 3, 1.2, .9, 1.1, .05)

def real_plant(x, y, kind='potted_plant_01', h=1.2, rz=None):
    L = CURL[0]
    if asset(kind, x, y, L, random.uniform(0, 360) if rz is None else rz, h=h) is None: plant(x, y, h, .22)

def fan(x, y):
    L = CURL[0]; asset('ceiling_fan', x, y, L + H - SLAB - .5, 20, h=.5)

def ceiling_lights(i, rects):
    L = CURL[0]
    for (x1, y1, x2, y2) in rects:
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        lt = bpy.data.lights.new('room', 'AREA'); lt.shape = 'RECTANGLE'; lt.size = f(x2 - x1) * .5; lt.size_y = f(y2 - y1) * .5
        lt.energy = 35 * f(x2 - x1) * f(y2 - y1); lt.color = (1, .86, .7)
        ob = bpy.data.objects.new('roomlight', lt); link(ob); ob.location = (f(cx), f(cy), L + H - SLAB - .02)
        for (dx, dy) in [(-.25, -.25), (.25, -.25), (-.25, .25), (.25, .25)]:
            ddx, ddy = (x2 - x1) * dx, (y2 - y1) * dy
            cylm(f(cx + ddx), f(cy + ddy), L + H - SLAB - .01, L + H - SLAB, .045, M['lamp'], 'downlight', 16)

def car(X1, Y1, X2, Y2, L):
    import mathutils
    ln = Y2 - Y1; wd = X2 - X1; k = ln / 4.3
    prof = [(0.0, .32), (0.0, .62), (.1, .78), (.95, .88), (1.35, .95), (2.05, 1.5), (3.55, 1.48), (4.05, 1.08), (4.3, 1.0), (4.3, .32)]
    prof = [(u * k, v) for u, v in prof]
    bm = bmesh.new()
    left = [bm.verts.new((X1 + .05, Y1 + u, L + v)) for u, v in prof]
    right = [bm.verts.new((X2 - .05, Y1 + u, L + v)) for u, v in prof]
    bm.faces.new(left[::-1]); bm.faces.new(right)
    n = len(prof)
    for i in range(n):
        j = (i + 1) % n; bm.faces.new((left[i], left[j], right[j], right[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new('carbody'); bm.to_mesh(me); bm.free(); me.materials.append(M['paint'])
    body = bpy.data.objects.new('carbody', me); link(body)
    b = body.modifiers.new('bev', 'BEVEL'); b.width = .09; b.segments = 6; b.limit_method = 'ANGLE'
    s = body.modifiers.new('sub', 'SUBSURF'); s.levels = 2; s.render_levels = 2
    for pl in me.polygons: pl.use_smooth = True
    # greenhouse glass
    win = [(1.42, .99), (2.1, 1.44), (3.5, 1.42), (3.95, 1.07)]
    win = [(u * k, v) for u, v in win]
    bm = bmesh.new()
    l2 = [bm.verts.new((X1 + .02, Y1 + u, L + v)) for u, v in win]; r2 = [bm.verts.new((X2 - .02, Y1 + u, L + v)) for u, v in win]
    bm.faces.new(l2[::-1]); bm.faces.new(r2)
    for i in range(4):
        j = (i + 1) % 4; bm.faces.new((l2[i], l2[j], r2[j], r2[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new('carglass'); bm.to_mesh(me); bm.free(); me.materials.append(M['carglass'])
    g = bpy.data.objects.new('carglass', me); link(g)
    gb = g.modifiers.new('bev', 'BEVEL'); gb.width = .05; gb.segments = 4
    # wheels
    for wy in (Y1 + .85 * k, Y2 - .9 * k):
        for wx, sgn in ((X1 + .1, -1), (X2 - .1, 1)):
            t = cylm(wx, wy, 0, .24, .34, M['rubber'], 'tyre', 40, axis='X', bevel=.04); t.location = (wx - .12, wy, L + .34)
            r = cylm(wx, wy, 0, .02, .22, M['chrome'], 'rim', 32, axis='X'); r.location = (wx + sgn * .115 - .01, wy, L + .34)
            for a in range(5):
                sp = boxm(-.012, -.025, .012, .025, -.2, .2, M['chrome'], 'spoke'); sp.rotation_euler = (a * math.pi / 5, 0, 0); sp.location = (wx + sgn * .12, wy, L + .34)
    # lights, mirrors, grille
    boxm(X1 + .12, Y1 - .01, X1 + .5, Y1 + .06, L + .66, L + .74, M['headl'], 'headlight', bevel=.01)
    boxm(X2 - .5, Y1 - .01, X2 - .12, Y1 + .06, L + .66, L + .74, M['headl'], 'headlight', bevel=.01)
    boxm(X1 + .55, Y1 - .015, X2 - .55, Y1 + .04, L + .45, L + .62, M['plastic'], 'grille', bevel=.01)
    boxm(X1 + .1, Y2 - .05, X2 - .1, Y2 + .01, L + .85, L + .93, M['taill'], 'taillight', bevel=.01)
    for mx in (X1 - .08, X2 - .04):
        boxm(mx, Y1 + 1.45 * k, mx + .12, Y1 + 1.6 * k, L + .95, L + 1.05, M['paint'], 'mirror', bevel=.02)

def bike(x, y1, y2):
    L = CURL[0]; X = f(x)
    for yy in (f(y1) + .32, f(y2) - .32):
        t = bpy.data.objects.new('wheel', bpy.data.meshes.new('w')); link(t)
        bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=32, radius1=.3, radius2=.3, depth=.1); bm.to_mesh(t.data); bm.free()
        t.data.materials.append(M['rubber']); t.rotation_euler = (0, math.pi / 2, 0); t.location = (X, yy, L + .3)
    boxm(X - .08, f(y1) + .35, X + .08, f(y2) - .35, L + .38, L + .62, M['paint'], 'bikebody', bevel=.06, subd=1)
    boxm(X - .1, f(y1) + .6, X + .1, f(y1) + 1.0, L + .62, L + .72, M['plastic'], 'seat', bevel=.03)
    boxm(X - .35, f(y2) - .4, X + .35, f(y2) - .35, L + .95, L + .98, M['chrome'], 'handle')

CURL = [0.0]
def furnish(i, cut):
    L = LV[i]; CURL[0] = L
    if i == 0:
        if CARF and os.path.exists(CARF):
            asset('car', 9.4, 8.25, L, 0, w=None, h=None, path=CARF)  # user model, assumed real-world scale, nose to the road
        else:
            car(f(6.4), f(.9), f(12.4), f(15.6), L)
        real_plant(1.5, 15.2, 'potted_plant_01', 1.3)
        if cut is None: ceiling_lights(0, [(.75, .25, 14.25, 16.25), (.75, 16.25, 14.25, 19.5), (.75, 24.25, 5.25, 30.25), (5.25, 24.25, 14.25, 30.25)])
        bike(6.9, 20.3, 23.6); bike(8.9, 20.3, 23.6)
        wc(12.8, 24, '-y'); basin(10.25, 20, 11.6, 21.2, '+x')
        cabinet(.75, 21, 1.9, 23.8, 1.0, M['oak'], '+x', 0, 2)
    if i == 1:
        box(3.4, 4.0, 9.8, 9.9, L + .001, L + .012, M['rug'], 'rug')
        sofa(.75, 3.4, 3.1, 10.4, '+x', (True, False)); sofa(3.1, 8.3, 6.6, 10.4, '-y', (False, True))
        if asset('coffee_table_round_01', 5.8, 6.1, L, 0, w=.85) is None: table(4.3, 4.6, 7.1, 7.4, M['marble'], .38, .03)
        asset('throw_pillows_01', 1.55, 5.2, L + .5, 90, w=.75); asset('throw_pillows_01', 4.4, 9.65, L + .5, 180, w=.7)
        asset('mid_century_lounge_chair', 11.2, 9.7, L, -56, w=.82)
        for k in range(16): box(14.1, 3 + k * .45, 14.22, 3 + k * .45 + .3, L, L + 2.6, M['walnut'], 'slat')
        if asset('modern_wooden_cabinet', 13.45, 6.6, L, -90, w=1.8) is None: cabinet(13.25, 3.6, 14.25, 9.6, .45, M['walnut'], '-x', .25, 3)
        asset('ceramic_vase_02', 13.4, 4.2, L + .5, 0, h=.32); asset('standing_picture_frame_01', 13.5, 9.0, L + .5, -90, h=.26)
        asset('potted_plant_04', 13.4, 8.4, L + .5, 0, h=.22)
        box(14.0, 4.4, 14.08, 8.8, L + 1.0, L + 1.72, M['tv'], 'tv', bevel=.005)
        planter(.9, .35, 14.1, 1.0, .5)
        asset('pachira_aquatica_01', 13.3, 1.7, L, 0, h=1.7, keep=['_c'])
        table(6.3, 12.4, 11.5, 15.2, M['oak'], .75, .045)
        for cx in (7.6, 10.2):
            if asset('dining_chair_02', cx, 11.85, L, 180, h=.95) is None: chair(cx, 11.75, '+y')
            if asset('dining_chair_02', cx, 15.75, L, 0, h=.95) is None: chair(cx, 15.85, '-y')
        if asset('modern_ceiling_lamp_01', 8.9, 13.8, L + H - SLAB - .95, 0, h=.95) is None:
            cylm(f(8.9), f(13.8), L + H - SLAB - 1.1, L + H - SLAB - .9, .22, M['black'], 'pendant', 32, .06)
        pl = bpy.data.lights.new('pendant', 'POINT'); pl.energy = 30; pl.color = (1, .82, .6); pl.shadow_soft_size = .08
        ob = bpy.data.objects.new('roomlight_pendant', pl); link(ob); ob.location = (f(8.9), f(13.8), L + H - SLAB - .78)
        cabinet(13.4, 14.9, 14.25, 17.2, 1.9, M['walnut'], '-x', .1, 2)
        kitchen()
        wc(1.85, 15.25, '-y'); basin(2.7, 11.5, 4.08, 12.6, '-x')
        real_plant(1.5, 16.6, 'potted_plant_01', 1.3); real_plant(13.4, 10.5, 'potted_plant_02', .85)
        fan(7.5, 7.0)
        if cut is None: ceiling_lights(i, [(.75, 2.75, 14.25, 11.25), (4.33, 11.25, 14.25, 17.4), (4.33, 17.6, 14.25, 24), (.75, 24.25, 5.25, 30.25)])
    if i == 2:
        bed(7.75, 2, 14.25, 7, '+x')
        for yy in (1.3, 7.7):
            if asset('side_table_01', 13.45, yy, L, -90, h=.55) is None: cabinet(13.1, yy - .45, 14.2, yy + .45, .5, M['walnut'])
        asset('ceramic_vase_02', 13.5, 7.7, L + .55, 0, h=.25)
        asset('modern_arm_chair_01', 4.3, 3.7, L, 75, w=.72)
        asset('ceramic_vase_02', 4.3, 1.5, L + .75, 0, h=.3); asset('standing_picture_frame_01', 5.6, 1.4, L + .75, 0, h=.24)
        fan(7.5, 5.75); fan(9.1, 19.5)
        for (ya, yb) in ((1.0, 8.0), (15.25, 22.25)):   # walnut slatted wall behind each bed
            n = int((yb - ya) / .45)
            for k in range(n): box(14.08, ya + k * .45, 14.22, ya + k * .45 + .32, L, L + 2.75, M['walnut'], 'slat')
            for yy in ((ya + .6, yb - .6) if cut is None else ()):
                pl = bpy.data.lights.new('bedside', 'POINT'); pl.energy = 12; pl.color = (1, .78, .55); pl.shadow_soft_size = .05
                ob = bpy.data.objects.new('roomlight_bedside', pl); link(ob); ob.location = (f(13.6), f(yy), L + 1.1)
                cylm(f(13.6), f(yy), L + 1.05, L + 1.25, .07, M['lamp'], 'bedsidelamp', 24)
                cylm(f(13.6), f(yy), L + 1.25, L + H - SLAB, .003, M['black'], 'cord', 6)
        cabinet(.75, 1, 2.75, 7.75, 2.3, M['ward'], '+x', 0, 4); cabinet(3.4, .8, 6.4, 2.2, .75, M['walnut'], '+y', 0, 2)
        box(3.6, 3.0, 9.6, 8.6, L + .001, L + .012, M['rug'], 'rug')
        wc(10.05, 14.75, '-y'); basin(11.1, 13.45, 12.5, 14.75, '-y'); shower(12.5, 11, 14.25, 13.6)
        shower(4, 11, 6.35, 13.6, 'x2'); wc(8.2, 11, '+y'); basin(6.55, 13.45, 7.95, 14.75, '-y')
        bed(7.75, 16.25, 14.25, 21.25, '+x')
        for yy in (15.6, 21.85):
            if asset('side_table_01', 13.45, yy, L, -90, h=.55) is None: cabinet(13.1, yy - .45, 14.2, yy + .45, .5, M['walnut'])
        cabinet(4, 21, 6, 24, 2.3, M['ward'], '+x', 0, 3); table(7.8, 22.4, 11.4, 24, M['walnut'], .75, .04)
        if asset('dining_chair_02', 9.6, 21.7, L, 180, h=.95) is None: chair(9.6, 21.6, '-y')
        real_plant(1.5, 22.6, 'potted_plant_02', .8)
        if cut is None: ceiling_lights(i, [(.75, .75, 14.25, 10.75), (4, 15, 14.25, 24), (.75, 24.25, 5.25, 30.25), (.75, 11, 3.75, 24)])
    if i == 3:
        planter(.9, .4, 14.1, 1.3, .5); planter(.9, 1.4, 1.9, 14.5, .5); planter(13.1, 1.4, 14.1, 9.5, .5)
        for (x1, y1, x2, y2) in [(4.5, 11.25, 8.5, 14.5), (9.75, 11.25, 13.75, 14.5)]:
            box(x1, y1, x2, y2, L, L + .25, M['ext'], 'skycurb'); box(x1 + .1, y1 + .1, x2 - .1, y2 - .1, L + .25, L + .45, M['glass'], 'skylight')
        cylm(f(11.5), f(27.5), LV[3] + H - SLAB + .02, LV[3] + H - SLAB + 1.25, .55, M['tank'], 'tank', 40)

# ---------------------------------------------------------------- facade
def facade():
    L1, L2, L3 = LV[1], LV[2], LV[3]
    FR = M.get('frame', M['grey']); Y0 = -1.5            # the frame stands 1'6" proud of the house
    zb, zt = L1 - SLAB - .62, L3 + 1.35                  # frame bottom (under the first floor) and top (above the roof parapet)
    # stacked stone pier, full height and a little taller than the frame
    box(0, -.2, .75, .25, 0, zt + .55, M['stone'], 'stonepier')
    # the charcoal frame around the two upper floors
    box(.75, Y0, 1.4, .25, zb, zt, FR, 'frame_l')
    box(14.25, Y0, 15, .25, zb, zt, FR, 'frame_r')
    box(.75, Y0, 15, .25, L3 + .38, zt, FR, 'frame_top')
    box(.75, Y0, 15, .25, zb, L1 - SLAB, FR, 'frame_bot')
    box(1.4, Y0, 14.25, 0, L1 - SLAB, L1, FR, 'frame_bot')
    # warm teak lining inside the frame
    box(1.4, Y0 + .02, 1.47, .25, L1, L3 + .38, M['wood'], 'liner'); box(14.18, Y0 + .02, 14.25, .25, L1, L3 + .38, M['wood'], 'liner')
    box(1.4, Y0 + .02, 14.25, .25, L3 + .34, L3 + .38, M['wood'], 'liner')
    # LED lines along the inside of the frame (lit at night)
    box(1.47, Y0 + .1, 1.52, Y0 + .3, L1 + .05, L3 + .33, M['cove'], 'cove'); box(14.13, Y0 + .1, 14.18, Y0 + .3, L1 + .05, L3 + .33, M['cove'], 'cove')
    box(1.47, Y0 + .1, 14.18, Y0 + .3, L3 + .31, L3 + .34, M['cove'], 'cove')
    box(.75, Y0 + .05, 15, Y0 + .25, zb - .03, zb, M['cove'], 'stiltcove')
    # slab edge between the floors: a crisp white ledge that casts a shadow line
    box(1.47, -.9, 14.18, .25, L2 - SLAB - .25, L2 - .02, M['ext'], 'ffslab')
    box(.75, -.06, 14.25, .25, L1 - SLAB - .1, L1, M['ext'], 'stiltfascia')
    box(.75, .25, 14.25, 2.5, L2 - SLAB - .02, L2 - SLAB, M['wood'], 'soffit')
    box(.9, .3, 14.1, .4, L2 - SLAB - .05, L2 - SLAB - .02, M['cove'], 'cove')
    # bedroom floor: a full-width screen of vertical teak battens; the middle ones are turned open
    n = 0; x = 1.62
    while x < 14.0:
        open_ = 5.6 < x < 9.4
        cx, cy = f(x + .065), f(-.45)
        ob = boxm(-f(.065), -f(.17), f(.065), f(.17), L2 - .02, L3 + .31, M['wood'], 'batten')
        ob.location = (cx, cy, 0)
        if open_: ob.rotation_euler = (0, 0, math.radians(38))
        x += .36; n += 1
    box(1.47, -.7, 14.18, -.2, L2 - .06, L2 - .02, M['black'], 'battenrail'); box(1.47, -.7, 14.18, -.2, L3 + .27, L3 + .31, M['black'], 'battenrail')
    # roof pergola: black steel frame with teak slats over the front terrace
    for x in (.9, 13.85):
        for y in (.5, 7.5):
            box(x, y, x + .25, y + .25, L3, L3 + 2.5, M['black'], 'pergolapost')
    box(.9, .5, 14.1, .75, L3 + 2.35, L3 + 2.5, M['black'], 'pergolabeam'); box(.9, 7.5, 14.1, 7.75, L3 + 2.35, L3 + 2.5, M['black'], 'pergolabeam')
    for k in range(22):
        x = 1.0 + k * .6
        box(x, .3, x + .22, 8.0, L3 + 2.5, L3 + 2.62, M['wood'], 'pergolaslat')
    # gate: black frame, horizontal slats, wicket on the left
    for (a, b) in [(.75, 4.0), (4.25, 14.25)]:
        for k in range(14):
            z = .12 + k * .125
            box(a + .1, .02, b - .1, .1, z, z + .085, M['black'], 'slat')
        box(a, 0, a + .12, .12, .02, 1.95, M['black'], 'gatepost'); box(b - .12, 0, b, .12, .02, 1.95, M['black'], 'gatepost')
        box(a, 0, b, .12, 1.88, 1.95, M['black'], 'gatetop')
    box(4.0, 0, 4.25, .45, 0, 2.1, M['black'], 'centralpost')
    # name in brass letters on the stilt fascia
    try:
        bpy.ops.object.text_add(location=(f(8.1), f(Y0) - .004, L1 - SLAB - .48))
        t = bpy.context.object; t.data.body = 'ANSARI HOUSE'; t.data.size = .3; t.data.extrude = .01; t.data.align_x = 'CENTER'
        t.rotation_euler = (math.pi / 2, 0, 0); t.data.materials.append(M['brass'])
        for c in t.users_collection: c.objects.unlink(t)
        CUR[0].objects.link(t)
    except Exception as e:
        print('text skipped', e)
    # wall washers on the stone pier
    for z in (2.4, L1 + 2.2, L2 + 2.2):
        boxm(f(.15), -.25 - .06, f(.6), -.12 - .06, z, z + .12, M['black'], 'washer')
        sp = bpy.data.lights.new('washer', 'SPOT'); sp.energy = 0; sp.spot_size = 1.0; sp.color = (1, .78, .5)
        ob = bpy.data.objects.new('washer', sp); link(ob); ob.location = (f(.37), -.3, z - .05); ob.rotation_euler = (0, 0, 0)
    # water tank already on cabin roof; cabin roof slab and parapet
    box(0, 24, 15, 31, L3 + H - SLAB, L3 + H, M['ext'], 'cabinroof')

# ---------------------------------------------------------------- context
def context():
    c = coll('Context'); CUR.insert(0, c)
    boxm(-40, -14, 45, f(-4.3), -.05, 0, M['asphalt'], 'road')
    for xx in range(-38, 44, 6): boxm(xx, -8.1, xx + 3, -7.98, 0, .002, M['kerb'], 'lane')
    boxm(-40, f(-4.3), 45, 0, 0, .14, M['paver'], 'footpath'); boxm(-40, f(-4.3) - .12, 45, f(-4.3), 0, .16, M['kerb'], 'kerb')
    boxm(-40, 0, 45, 30, -.02, 0, M['kerb'], 'ground')
    def nb(X1, X2, h, m, floors):
        # an ordinary Pune row house: framed windows with sunshades, a balcony rail, a shutter at street level
        boxm(X1, 0, X2, 12, 0, h, m, 'neighbour')
        wdt = X2 - X1
        boxm(X1 + .3, -.05, X2 - .3, 0, .05, 2.6, M['shutter'], 'nbshutter')
        boxm(X1 + .2, -.25, X2 - .2, 0, 2.75, 2.9, M['ext'], 'nbslab')
        for k in range(1, floors):
            z = k * 3.0
            n = max(1, int((wdt - .8) / 2.3))
            for j in range(n):
                cx = X1 + wdt * (j + .5) / n; ww = 1.25
                lit = random.random() < .55
                boxm(cx - ww / 2, -.08, cx + ww / 2, 0, z + .8, z + 2.2, M['nbframe'], 'nbwin')
                boxm(cx - ww / 2 + .06, -.09, cx + ww / 2 - .06, -.02, z + .86, z + 2.14, M['winlit'] if lit else M['nbwin'], 'nbwin')
                boxm(cx - .02, -.1, cx + .02, -.08, z + .86, z + 2.14, M['nbframe'], 'nbwin')
                boxm(cx - ww / 2 - .15, -.45, cx + ww / 2 + .15, 0, z + 2.3, z + 2.38, M['ext'], 'nbslab')
            if k == 1:
                boxm(X1 + .3, -.9, X2 - .3, 0, z - .12, z, M['ext'], 'nbslab')
                boxm(X1 + .3, -.92, X2 - .3, -.88, z + .95, z + 1.0, M['nbframe'], 'nbwin')
                for q in range(int((wdt - .6) / .12)):
                    xq = X1 + .35 + q * .12
                    boxm(xq, -.915, xq + .02, -.895, z, z + .95, M['nbframe'], 'nbwin')
        boxm(X1, 0, X2, 12, h, h + .9, m, 'nbparapet')
        boxm(X1 - .05, -.06, X2 + .05, 0, h + .9, h + .96, M['ext'], 'nbparapet')
    nb(-7.5, -.02, 9.2, M['nb1'], 3); nb(f(15) + .02, f(15) + 7, 7.4, M['nb2'], 2)
    nb(-15, -7.6, 6.2, M['nb2'], 2); nb(f(15) + 7.1, f(15) + 14, 9.3, M['nb1'], 3)
    boxm(0, f(31), f(15), f(31) + 9, 0, 9.0, M['nb1'], 'existinghouse')
    for tx in ():
        cylm(tx, -1.0, 0, 3.2, .14, M['walnut'], 'trunk', 12, .1)
        for k in range(9):
            ico(tx + random.uniform(-1.2, 1.2), -1.0 + random.uniform(-1, 1), random.uniform(3.4, 5.2), random.uniform(.8, 1.3), M['leaf'], 'canopy', 3, 1, 1, .85, .25)
    CUR.pop(0)

# ---------------------------------------------------------------- build
def group(name, before):
    e = bpy.data.objects.new(name, None); CUR[0].objects.link(e)
    for o in bpy.data.objects:
        if o.name not in before and o.parent is None and o is not e: o.parent = e

def build(upto=3, cut_floor=None, cut_h=1.3, with_context=True, with_facade=True):
    b0 = set(bpy.data.objects.keys())
    if with_context: context()
    group('context', b0)
    for i in range(upto + 1):
        bf = set(bpy.data.objects.keys())
        if i == 0: boxm(0, 0, f(15), f(31), 0, G0, M['kota'], 'plinth')
        L = LV[i]; top = L + H - SLAB
        cut = (L + cut_h) if i == cut_floor else None
        if i > 0:
            for pc in slab_pieces(i): box(*pc, L - SLAB, L, M['wall'], 'slab')
        for kind, r in FLOORS[i]['rooms']:
            box(*r, L, L + .01, M[FIN[kind]] if not (i == 0 and kind == 'serv') else M['kota'], 'floor')
        for w in FLOORS[i]['walls']: wall(w, FLOORS[i]['ops'], L, top, cut)
        special_walls(i, L, top, cut)
        if i < 3: stair(L, cut)
        before = set(bpy.data.objects.keys())
        furnish(i, cut)
        if cut is not None:
            bpy.context.view_layer.update()
            for name in sorted(set(bpy.data.objects.keys()) - before):
                if name not in bpy.data.objects: continue
                ob = bpy.data.objects[name]
                if ob.type == 'LIGHT': bpy.data.objects.remove(ob); continue
                if ob.type != 'MESH': continue
                mw = ob.matrix_world; zs = [(mw @ v.co).z for v in ob.data.vertices]
                if not zs: continue
                if min(zs) > cut: bpy.data.objects.remove(ob); continue
                if max(zs) > cut and ob.parent is None and ob.rotation_euler.x == 0 and ob.rotation_euler.y == 0 and tuple(ob.scale) == (1, 1, 1) and tuple(ob.location) == (0, 0, 0):
                    for v in ob.data.vertices:
                        if v.co.z > cut: v.co.z = cut
        group('floor_%d' % i, bf)
    bf = set(bpy.data.objects.keys())
    if with_facade and upto == 3: facade()
    group('facade', bf)

# ---------------------------------------------------------------- views
def world(evening=False):
    w = bpy.data.worlds.new('World'); SC.world = w; w.use_nodes = True; nt = w.node_tree
    bg = nt.nodes['Background']; sky = nt.nodes.new('ShaderNodeTexSky')
    try:
        sky.sky_type = 'MULTIPLE_SCATTERING'
    except Exception:
        pass
    for k, v in (('sun_elevation', math.radians(6 if evening else 32)), ('sun_rotation', math.radians(125)), ('altitude', 100.0)):
        try: setattr(sky, k, v)
        except Exception: pass
    nt.links.new(sky.outputs['Color'], bg.inputs['Color']); bg.inputs['Strength'].default_value = 0.06 if evening else 0.16
    # real photographed sky (HDRI) for what the camera sees; the physical sky model still does the lighting
    hdr = os.path.join(ASSETS, 'hdri', ('qwantani_dusk_2_puresky' if evening else 'kloofendal_48d_partly_cloudy_puresky') + '.hdr')
    if os.path.exists(hdr):
        env = nt.nodes.new('ShaderNodeTexEnvironment'); env.image = bpy.data.images.load(hdr, check_existing=True)
        tc = nt.nodes.new('ShaderNodeTexCoord'); mp = nt.nodes.new('ShaderNodeMapping'); mp.inputs['Rotation'].default_value = (0, 0, math.radians(HDRI_ROT))
        nt.links.new(tc.outputs['Generated'], mp.inputs['Vector']); nt.links.new(mp.outputs['Vector'], env.inputs['Vector'])
        bg2 = nt.nodes.new('ShaderNodeBackground'); bg2.inputs['Strength'].default_value = HDRI_STR * (0.6 if evening else 1.0)
        nt.links.new(env.outputs['Color'], bg2.inputs['Color'])
        lp = nt.nodes.new('ShaderNodeLightPath'); mx = nt.nodes.new('ShaderNodeMixShader')
        nt.links.new(lp.outputs['Is Camera Ray'], mx.inputs['Fac']); nt.links.new(bg.outputs['Background'], mx.inputs[1]); nt.links.new(bg2.outputs['Background'], mx.inputs[2])
        nt.links.new(mx.outputs['Shader'], nt.nodes['World Output'].inputs['Surface'])
        if evening:  # light the dusk with the real dusk sky; the sky model goes orange at low sun
            bg2.inputs['Strength'].default_value = 1.0 * HDRI_STR
            nt.links.new(bg2.outputs['Background'], nt.nodes['World Output'].inputs['Surface'])
    sun = bpy.data.lights.new('Sun', 'SUN'); sun.energy = 0.12 if evening else 4.5; sun.angle = math.radians(1.5)
    sun.color = (1, .72, .55) if evening else (1, .96, .9)
    ob = bpy.data.objects.new('Sun', sun); SC.collection.objects.link(ob)
    ob.rotation_euler = (math.radians(90 - (6 if evening else 32)), 0, math.radians(-55))

def camera(loc, target, lens=24, shift_x=0.0, shift_y=0.0, level=True):
    cam = bpy.data.cameras.new('Cam'); cam.lens = lens; cam.shift_x = shift_x; cam.shift_y = shift_y; cam.clip_end = 300
    ob = bpy.data.objects.new('Cam', cam); SC.collection.objects.link(ob); SC.camera = ob
    ob.location = loc
    d = Vector(target) - Vector(loc)
    if level: d.z = 0
    ob.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    return ob

def evening_mode():
    M['cove'].node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = 8
    M['brass'].node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = 2
    M['winlit'].node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = 0.9
    for ob in SC.objects:
        if ob.type == 'LIGHT' and ob.name.startswith('washer'): ob.data.energy = 260
        if ob.type == 'LIGHT' and ob.name.startswith('roomlight'): ob.data.energy *= 1.6

# ---------------------------------------------------------------- web export (GLB for the 3D viewer)
def export_web(out):
    import numpy as np
    tmp = os.path.join(os.path.dirname(os.path.abspath(out)), '_tex')
    os.makedirs(tmp, exist_ok=True)
    # drop what the viewer does not need: neighbours, the existing house, lights
    for o in list(bpy.data.objects):
        if o.type == 'LIGHT' or o.name.startswith(('neighbour', 'nbslab', 'nbwin', 'nbparapet', 'existinghouse', 'lane', 'washer')):
            bpy.data.objects.remove(o)
    # text -> mesh
    dg = bpy.context.evaluated_depsgraph_get()
    for o in [o for o in bpy.data.objects if o.type == 'FONT']:
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dg)); n = bpy.data.objects.new(o.name + '_mesh', me)
        n.matrix_world = o.matrix_world.copy(); n.parent = o.parent
        if n.parent: n.matrix_parent_inverse = o.parent.matrix_world.inverted()
        for c in o.users_collection: c.objects.link(n)
        bpy.data.objects.remove(o)
    # bake each photo texture (tint included) into a 1k image and rebuild the material for glTF
    size_of = {}
    def load_small(fp, px, data=False):
        im = bpy.data.images.load(fp)
        if data: im.colorspace_settings.name = 'Non-Color'
        im.pixels[0]; im.scale(px, px); return im
    for mname, (tex, size, tint, gray) in PBR_INFO.items():
        m = bpy.data.materials.get(mname)
        if not m: continue
        d = os.path.join(ASSETS, 'textures', tex); size_of[mname] = size
        im = load_small(os.path.join(d, 'diff.jpg'), 1024)
        a = np.array(im.pixels[:], dtype=np.float32).reshape(-1, 4)
        if gray: a[:, :3] = (a[:, :3] @ np.array([.299, .587, .114], dtype=np.float32))[:, None]
        if tint: a[:, :3] *= np.array(tint, dtype=np.float32) ** (1 / 2.2)
        a = np.clip(a, 0, 1); im.pixels[:] = a.ravel()
        im.name = 'bake_' + mname.replace(' ', '_'); im.filepath_raw = os.path.join(tmp, im.name + '.jpg'); im.file_format = 'JPEG'; im.save()
        rough = 0.6
        if os.path.exists(os.path.join(d, 'rough.jpg')):
            r_ = load_small(os.path.join(d, 'rough.jpg'), 16); rough = float(np.array(r_.pixels[:]).reshape(-1, 4)[:, 0].mean()); bpy.data.images.remove(r_)
        nt = m.node_tree; nt.nodes.clear()
        out_ = nt.nodes.new('ShaderNodeOutputMaterial'); p = nt.nodes.new('ShaderNodeBsdfPrincipled')
        nt.links.new(p.outputs['BSDF'], out_.inputs['Surface'])
        t = nt.nodes.new('ShaderNodeTexImage'); t.image = im; nt.links.new(t.outputs['Color'], p.inputs['Base Color'])
        p.inputs['Roughness'].default_value = rough
        if os.path.exists(os.path.join(d, 'nor.jpg')):
            nimg = load_small(os.path.join(d, 'nor.jpg'), 512, True)
            nimg.name = 'nor_' + mname.replace(' ', '_'); nimg.filepath_raw = os.path.join(tmp, nimg.name + '.jpg'); nimg.file_format = 'JPEG'; nimg.save()
            tn = nt.nodes.new('ShaderNodeTexImage'); tn.image = nimg
            nm = nt.nodes.new('ShaderNodeNormalMap'); nm.inputs['Strength'].default_value = 0.6
            nt.links.new(tn.outputs['Color'], nm.inputs['Color']); nt.links.new(nm.outputs['Normal'], p.inputs['Normal'])
    # procedural materials: keep their base colour, drop node effects glTF cannot carry
    for m in bpy.data.materials:
        if m.name in PBR_INFO or not m.use_nodes: continue
        p = m.node_tree.nodes.get('Principled BSDF')
        if not p: continue
        for k in ('Base Color', 'Normal', 'Roughness'):
            for l in list(p.inputs[k].links):
                if l.from_node.type != 'TEX_IMAGE' and l.from_node.type != 'NORMAL_MAP': m.node_tree.links.remove(l)
    # world-space box UVs for our own meshes (models keep their own UVs)
    for o in bpy.data.objects:
        if o.type != 'MESH' or o.data.uv_layers: continue
        me = o.data
        if me.users > 1: o.data = me = me.copy()
        mw = o.matrix_world; rot = mw.to_3x3()
        sz = size_of.get(me.materials[0].name, 1.0) if me.materials and me.materials[0] else 1.0
        uv = me.uv_layers.new(name='UVMap')
        for poly in me.polygons:
            n = (rot @ poly.normal); ax = max(range(3), key=lambda i: abs(n[i]))
            for li in poly.loop_indices:
                c = mw @ me.vertices[me.loops[li].vertex_index].co
                u, v = ((c.y, c.z) if ax == 0 else (c.x, c.z) if ax == 1 else (c.x, c.y))
                uv.data[li].uv = (u / sz, v / sz)
    # shrink model textures for phones
    for im in list(bpy.data.images):
        if im.name.startswith(('bake_', 'nor_')) or im.type != 'IMAGE' or not im.has_data and not im.filepath: continue
        try:
            w_, h_ = im.size
            if max(w_, h_) > 512: im.scale(max(1, w_ * 512 // max(w_, h_)), max(1, h_ * 512 // max(w_, h_)))
        except Exception as e: print('scale skipped', im.name, e)
    kw = dict(filepath=os.path.abspath(out), export_format='GLB', export_apply=True, export_lights=False, export_cameras=False,
              export_image_format='JPEG', export_image_quality=80, export_draco_mesh_compression_enable=True,
              export_draco_mesh_compression_level=6, export_yup=True)
    for _ in range(4):
        try:
            bpy.ops.export_scene.gltf(**kw); break
        except TypeError as e:
            bad = [k for k in list(kw) if k in str(e)]
            print('export arg dropped', bad, e)
            if not bad: raise
            for k in bad: kw.pop(k)
    print('EXPORTED', out, os.path.getsize(out) // 1024, 'KB')

CX = f(7.5)
if VIEW in ('front', 'front_evening'):
    build(); world(VIEW == 'front_evening')
    if VIEW == 'front_evening': evening_mode()
    camera((CX, -13.5, 1.65), (CX, 5, 1.65), 26, 0, 0.23)
elif VIEW == 'street':
    build(); world(False); camera((-4.0, -12.0, 1.65), (CX + .3, 2, 1.65), 28, 0.0, 0.24, True)
elif VIEW in ('hero_dusk', 'hero_day'):
    build(); world(VIEW == 'hero_dusk')
    if VIEW == 'hero_dusk': evening_mode()
    camera((-6.0, -15.5, 1.6), (-3.6, 4, 1.6), 20, 0, 0.12, True)
elif VIEW == 'aerial':
    build(); world(False); camera((14, -16, 20), (CX, f(14), 4), 30, 0, 0, False)
elif VIEW in ('cut_stilt', 'cut_first', 'cut_second'):
    k = {'cut_stilt': 0, 'cut_first': 1}.get(VIEW, 2)
    build(upto=k, cut_floor=k, cut_h=1.35, with_context=False, with_facade=False); world(False)
    gnd = boxm(-30, -30, 40, 60, -.06, -.02, M['kerb'], 'ground')
    camera((CX + 2.6, -3.6, LV[k] + 9.0), (CX, f(14.5), LV[k]), 30, 0, 0, False)
elif VIEW == 'living':
    build(); world(False)
    camera((f(12.2), f(3.4), LV[1] + 1.4), (f(4.5), f(21), LV[1] + 1.25), 18, 0, 0, True)
elif VIEW == 'bedroom':
    build(); world(False)
    camera((f(2.6), f(9.6), LV[2] + 1.5), (f(12), f(2.5), LV[2] + 1.0), 16, 0, 0, True)
elif VIEW == 'living_wide':
    build(); world(False)
    camera((f(11.6), f(3.0), LV[1] + 1.35), (f(4.6), f(20.5), LV[1] + 1.15), 17, 0, 0, True)
elif VIEW == 'kitchen_wide':
    build(); world(False)
    camera((f(5.2), f(11.6), LV[1] + 1.5), (f(10.5), f(23.5), LV[1] + 1.05), 17, 0, 0, True)
elif VIEW == 'bedroom_wide':
    build(); world(False)
    camera((f(4.2), f(10.2), LV[2] + 1.45), (f(12.8), f(3.4), LV[2] + 1.0), 16, 0, 0, True)
elif VIEW == 'pano':
    # 360-degree photo for the walkthrough; image centre faces +y (towards the back of the plot)
    PANOS = {'street': (7.5, -13.0, 0, 1.6), 'stilt': (2.4, 11.0, 0, 1.6), 'lobby': (3.0, 26.0, 0, 1.6),
             'living': (8.6, 5.6, 1, 1.5), 'dining': (5.6, 14.6, 1, 1.5), 'kitchen': (8.0, 21.0, 1, 1.5),
             'bedroom1': (5.6, 6.0, 2, 1.5), 'bedroom2': (6.4, 18.8, 2, 1.5), 'roof': (7.5, 8.5, 3, 1.6)}
    px, py, pf, ph = PANOS[arg('--at', 'living')]
    build(); world(False)
    z = (LV[pf] if pf else 0.14) + ph
    cam = bpy.data.cameras.new('Pano'); cam.type = 'PANO'
    for tgt in (cam, getattr(cam, 'cycles', None)):
        try: tgt.panorama_type = 'EQUIRECTANGULAR'
        except Exception: pass
    ob = bpy.data.objects.new('Pano', cam); SC.collection.objects.link(ob); SC.camera = ob
    ob.location = (f(px), f(py), z); ob.rotation_euler = (math.pi / 2, 0, 0)
elif VIEW == 'export':
    build(); export_web(OUT); sys.exit(0)

# ---------------------------------------------------------------- render settings
r = SC.render; r.resolution_x, r.resolution_y = RES; r.resolution_percentage = 100
r.engine = 'BLENDER_EEVEE'
ee = SC.eevee
for k, v in (('taa_render_samples', SAMPLES), ('use_raytracing', True), ('use_shadows', True), ('shadow_resolution_scale', 1.0), ('use_fast_gi', True), ('fast_gi_method', 'GLOBAL_ILLUMINATION')):
    try: setattr(ee, k, v)
    except Exception as e: print('eevee setting skipped', k, e)
try:
    ee.ray_tracing_options.resolution_scale = '1'
except Exception: pass
try:
    SC.view_settings.view_transform = 'AgX'; SC.view_settings.look = 'AgX - Medium High Contrast'
except Exception:
    try: SC.view_settings.look = 'None'
    except Exception: pass
SC.view_settings.exposure = float(EXPO) if EXPO else {'living': 0.25, 'bedroom': -0.2, 'living_wide': 0.25, 'kitchen_wide': 0.25, 'bedroom_wide': -0.1}.get(VIEW, -0.35)
if ENGINE == 'cycles':
    r.engine = 'CYCLES'; cy = SC.cycles
    for k, v in (('device', 'CPU'), ('samples', SAMPLES), ('use_adaptive_sampling', True), ('adaptive_threshold', 0.02),
                 ('use_denoising', True), ('denoiser', 'OPENIMAGEDENOISE'), ('max_bounces', 8), ('diffuse_bounces', 4),
                 ('glossy_bounces', 4), ('transmission_bounces', 8), ('transparent_max_bounces', 16),
                 ('caustics_reflective', False), ('caustics_refractive', False), ('sample_clamp_indirect', 8.0),
                 ('use_light_tree', True)):
        try: setattr(cy, k, v)
        except Exception as e: print('cycles setting skipped', k, e)
    r.use_persistent_data = False
    try: SC.view_layers[0].cycles.denoising_store_passes = False
    except Exception: pass
r.image_settings.file_format = 'PNG'
os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
r.filepath = os.path.abspath(OUT)
if SAVE: bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(SAVE))
bpy.ops.render.render(write_still=True)
print('RENDERED', r.filepath)
