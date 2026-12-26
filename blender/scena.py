# Construiește scena și randează toate imaginile jocului.
# Rulare:  pip install bpy numpy pillow ; python blender/scena.py <folder_iesire> [test] [baza adancime beteala fire lumini sprite]
import bpy, math, random, sys, os, json
import numpy as np
from mathutils import Vector, Matrix, noise
from bpy_extras.object_utils import world_to_camera_view

args = sys.argv[1:]
OUT = os.path.abspath(args[0]); os.makedirs(OUT, exist_ok=True)
TEST = "test" in args
JOBS = [a for a in args[1:] if a != "test"] or ["baza", "adancime", "beteala", "fire", "lumini", "sprite"]
W, H = 2560, 1440
R = random.Random(7)
TAU = math.tau

bpy.ops.wm.read_factory_settings(use_empty=True)
S = bpy.context.scene
S.render.engine = "CYCLES"
S.cycles.device = "CPU"
S.cycles.use_denoising = True
S.cycles.max_bounces = 6
S.cycles.transparent_max_bounces = 6
S.cycles.sample_clamp_indirect = 4
S.render.use_persistent_data = True
S.view_settings.view_transform = "AgX"
try: S.view_settings.look = "AgX - Medium High Contrast"
except Exception as e: print("look:", e)

COLS = {}
def coll(n):
    c = bpy.data.collections.new(n); S.collection.children.link(c); COLS[n] = c; return c
for n in ("camera_", "brad", "cadouri", "beteala", "fire", "becuri", "sprite", "lumini"): coll(n)
def LC(n): return bpy.context.view_layer.layer_collection.children[n]

# ---------- ajutoare ----------
def mat(name, color, rough=.5, metal=0, coat=0, sheen=0, emit=None, es=0, spec=None):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Coat Roughness"].default_value = .05
    b.inputs["Sheen Weight"].default_value = sheen
    if emit: b.inputs["Emission Color"].default_value = (*emit, 1); b.inputs["Emission Strength"].default_value = es
    return m
def nodes(m): t = m.node_tree; return t.nodes, t.links, t.nodes["Principled BSDF"]
def add_bump(m, kind="noise", scale=80, strength=.3, dist=.002, color2=None, stretch=(1, 1, 1), thr=None):
    n, l, b = nodes(m)
    tc = n.new("ShaderNodeTexCoord"); mp = n.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = stretch
    l.new(tc.outputs["Object"], mp.inputs[0])
    if kind == "noise": t = n.new("ShaderNodeTexNoise"); t.inputs["Detail"].default_value = 6; out = t.outputs[0]
    elif kind == "vor": t = n.new("ShaderNodeTexVoronoi"); out = t.outputs["Distance"]
    else: t = n.new("ShaderNodeTexWave"); out = t.outputs["Fac"]; t.inputs["Distortion"].default_value = 1.5
    t.inputs["Scale"].default_value = scale; l.new(mp.outputs[0], t.inputs["Vector"])
    if strength:
        bu = n.new("ShaderNodeBump"); bu.inputs["Strength"].default_value = strength; bu.inputs["Distance"].default_value = dist
        l.new(out, bu.inputs["Height"]); l.new(bu.outputs[0], b.inputs["Normal"])
    if color2:
        r = n.new("ShaderNodeValToRGB"); a, c = thr or (.35, .7)
        r.color_ramp.elements[0].position = a; r.color_ramp.elements[1].position = c
        r.color_ramp.elements[0].color = b.inputs["Base Color"].default_value; r.color_ramp.elements[1].color = (*color2, 1)
        l.new(out, r.inputs[0]); l.new(r.outputs[0], b.inputs["Base Color"])
    return m
def mesh(name, v, f, m, c, smooth=False, loc=(0, 0, 0)):
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(x) for x in v], [], f); me.update()
    if m: me.materials.append(m)
    if smooth: me.shade_smooth()
    o = bpy.data.objects.new(name, me); o.location = loc; COLS[c].objects.link(o); return o
def box(name, size, loc, m, c, bevel=.006, rot=(0, 0, 0)):
    x, y, z = (s / 2 for s in size)
    v = [(a * x, b * y, d * z) for a in (-1, 1) for b in (-1, 1) for d in (-1, 1)]
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    o = mesh(name, v, f, m, c, loc=loc); o.rotation_euler = rot
    if bevel: b = o.modifiers.new("b", "BEVEL"); b.width = bevel; b.segments = 3
    return o
def lathe(name, prof, m, c, seg=64, flute=0, nfl=12, twist=0):
    v, f = [], []
    for i, (r, z) in enumerate(prof):
        for k in range(seg):
            a = TAU * k / seg; rr = r * (1 + flute * math.cos(nfl * a + twist * z)) if r > 1e-5 else r
            v.append((rr * math.cos(a), rr * math.sin(a), z))
    for i in range(len(prof) - 1):
        for k in range(seg):
            a, b = i * seg + k, i * seg + (k + 1) % seg; f.append((a, b, b + seg, a + seg))
    return mesh(name, v, f, m, c, True)
def tube(name, pts, r, m, c, cyclic=False):
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = r; cu.bevel_resolution = 2
    s = cu.splines.new("POLY"); s.points.add(len(pts) - 1); s.use_cyclic_u = cyclic
    for p, q in zip(s.points, pts): p.co = (*q, 1)
    cu.materials.append(m); o = bpy.data.objects.new(name, cu); COLS[c].objects.link(o); return o
def inst(o, c, M):
    n = bpy.data.objects.new(o.name + "_i", o.data); n.matrix_world = M
    for md in o.modifiers:
        if md.type == "BEVEL": b = n.modifiers.new("b", "BEVEL"); b.width = md.width; b.segments = md.segments
    COLS[c].objects.link(n); return n

# ---------- cadrul ----------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); COLS["camera_"].objects.link(cam)
cam.location = (0, -5.5, 1.2); cam.rotation_euler = (math.pi / 2, 0, 0); cam.data.lens = 36 * 5.5 / 4.6
S.camera = cam
S.render.resolution_x, S.render.resolution_y = W, H
def px(p):
    q = world_to_camera_view(S, cam, Vector(p)); return [round(q.x * W, 1), round((1 - q.y) * H, 1)]

# ---------- camera (încăperea) ----------
wall = add_bump(mat("perete", (.12, .20, .18), .75), scale=60, strength=.08)
white = mat("alb", (.72, .68, .60), .45)
lemn = add_bump(mat("lemn", (.30, .14, .055), .38, coat=.25), "noise", 5, .12, .002, (.13, .052, .02), (1, 1, 14), (.3, .72))
lemnO = add_bump(mat("lemnO", (.42, .22, .09), .5, coat=.1), "noise", 5, .15, .002, (.22, .10, .035), (1.2, 14, 14), (.3, .72))
WY = .85
box("perete", (9, .1, 4), (0, WY + .05, 1.7), wall, "camera_", 0)
box("lambriu", (9, .03, .9), (0, WY - .01, .45), white, "camera_", .004)
box("briu", (9, .07, .05), (0, WY - .03, .92), white, "camera_", .012)
box("plinta", (9, .05, .14), (0, WY - .03, .07), white, "camera_", .012)
for i in range(-9, 10): box("panou", (.36, .02, .62), (i * .46, WY - .03, .50), white, "camera_", .012)
# parchet
for i in range(-14, 15):
    y = -6.0
    while y < WY:
        L = R.uniform(.8, 1.5); o = box("scandura", (.178, L - .004, .03), (i * .18, y + L / 2, -.015), None, "camera_", .003)
        k = R.uniform(.7, 1.15); o.data.materials.append(PM[R.randrange(5)] if "PM" in globals() else None)
        y += L
    if "PM" not in globals():
        PM = [add_bump(mat("parchet%d" % q, (.25 * s, .125 * s, .055 * s), .32, coat=.2), "noise", 4, .1, .001, (.14 * s, .06 * s, .025 * s), (14, 1.2, 1), (.3, .72)) for q, s in enumerate((.7, .85, 1, 1.12, .95))]
for o in [o for o in COLS["camera_"].objects if o.name.startswith("scandura")]:
    if not o.data.materials or not o.data.materials[0]: o.data.materials.clear(); o.data.materials.append(PM[R.randrange(5)])
# covor
rug = add_bump(mat("covor", (.20, .012, .012), .95, sheen=.12), "noise", 260, .8, .006)
v = [(1.05 * math.cos(TAU * i / 96), .62 * math.sin(TAU * i / 96), z) for z in (0, .018) for i in range(96)]
mesh("covor", v, [tuple(range(96, 192))] + [(i, (i + 1) % 96, 96 + (i + 1) % 96, 96 + i) for i in range(96)], rug, "camera_", loc=(-1.15, -.25, .002))
rug2 = add_bump(mat("covor2", (.75, .68, .55), .95, sheen=.5), "noise", 260, .8, .006)
tube("franj", [(-1.15 + .97 * math.cos(TAU * i / 96), -.25 + .55 * math.sin(TAU * i / 96), .018) for i in range(96)], .012, rug2, "camera_", True)
# fereastra cu amurg si ninsoare
WX, WZ, WW, WH = -.43, 1.72, .76, 1.25
sky = mat("cer", (0, 0, 0), 1); n, l, b = nodes(sky)
tc = n.new("ShaderNodeTexCoord"); sp = n.new("ShaderNodeSeparateXYZ"); rp = n.new("ShaderNodeValToRGB"); l.new(tc.outputs["Generated"], sp.inputs[0]); l.new(sp.outputs["Z"], rp.inputs[0])
rp.color_ramp.elements[0].color = (.25, .30, .48, 1); rp.color_ramp.elements[1].color = (.018, .04, .13, 1)
l.new(rp.outputs[0], b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value = 1.1
box("cer", (WW, .01, WH), (WX, WY - .012, WZ), sky, "camera_", 0)
hill = mat("deal", (.1, .1, .1), 1, emit=(.32, .40, .62), es=.75); hill2 = mat("deal2", (.1, .1, .1), 1, emit=(.05, .085, .16), es=.7)
def poly(name, pts, y, m): return mesh(name, [(x, y, z) for x, z in pts], [tuple(range(len(pts)))], m, "camera_")
x0, x1, z0 = WX - WW / 2, WX + WW / 2, WZ - WH / 2
poly("d2", [(x0, z0)] + [(x0 + WW * i / 60, z0 + .30 + .05 * math.sin(i * .16) + .05 * abs(math.sin(i * 1.9)) + R.random() * .03) for i in range(61)] + [(x1, z0)], WY - .019, hill2)
poly("d1", [(x0, z0)] + [(x0 + WW * i / 60, z0 + .20 + .06 * math.sin(1 + i * .09)) for i in range(61)] + [(x1, z0)], WY - .021, hill)
flake = mat("fulg", (1, 1, 1), 1, emit=(.8, .88, 1), es=1.6)
for i in range(110):
    r = R.uniform(.002, .0055); poly("fulg", [(R0[0] + r * math.cos(a * TAU / 8), R0[1] + r * math.sin(a * TAU / 8)) for R0 in [(R.uniform(x0, x1), R.uniform(z0, z0 + WH))] for a in range(8)], WY - .024, flake)
for dx in (-WW / 2 - .035, 0, WW / 2 + .035): box("rama", (.07 if dx else .045, .07, WH + .14), (WX + dx, WY - .04, WZ), white, "camera_", .01)
for dz in (-WH / 2 - .035, .12, WH / 2 + .035): box("rama", (WW + .14, .068, .07 if abs(dz) > .2 else .04), (WX, WY - .04, WZ + dz), white, "camera_", .01)
box("pervaz", (WW + .26, .17, .04), (WX, WY - .08, WZ - WH / 2 - .08), white, "camera_", .012)
snow = add_bump(mat("zapada", (.85, .9, 1), .8, emit=(.5, .6, .9), es=.25), scale=40, strength=.4)

# ---------- raftul cu cutii ----------
COLX, ROWZ = (.44, 1.12, 1.80), (1.90, 1.19, .48)
SX0, SX1 = .10, 2.14
back = add_bump(mat("spate", (.20, .095, .04), .6), "noise", 5, .1, .002, (.10, .042, .016), (1, 1, 12), (.3, .72))
box("spate", (SX1 - SX0, .02, 2.32), ((SX0 + SX1) / 2, WY - .05, 1.18), back, "camera_", .002)
for x in (SX0, SX1): box("lat", (.04, .46, 2.36), (x, WY - .26, 1.18), lemn, "camera_", .005)
for z in (.10, .81, 1.52, 2.34): box("polita", (SX1 - SX0 + (.06 if z > 2 else 0), .47, .035), ((SX0 + SX1) / 2, WY - .26, z), lemnO, "camera_", .006)

TILT = math.radians(48)
BW, BD, BH = .60, .47, .15
boxcols = [(.33, .025, .02), (.62, .36, .07), (.03, .10, .27), (.16, .05, .24), (.42, .45, .48), (.03, .17, .08), (.50, .28, .05), (.05, .16, .17), (.30, .03, .05)]
BOX = []
hart = (.55, .42, .27)
def boxmat(i, col):
    m = add_bump(mat("cutie%d" % i, col, .6, sheen=.1), "noise", 200, .1, .001); return m
kraft = add_bump(mat("fundcutie", (.80, .72, .58), .9), "noise", 30, .3, .003)
for i in range(9):
    x, z = COLX[i % 3], ROWZ[i // 3]
    M = Matrix.Translation((x, WY - .33, z - .02)) @ Matrix.Rotation(TILT, 4, "X")
    BOX.append(M); m = boxmat(i, boxcols[i]); t = .014
    for size, loc, mm in (((BW, BD, t), (0, 0, -BH / 2), kraft), ((BW, t, BH), (0, -BD / 2, 0), m), ((BW, t, BH), (0, BD / 2, 0), m),
                          ((t, BD, BH), (-BW / 2, 0, 0), m), ((t, BD, BH), (BW / 2, 0, 0), m)):
        o = box("cutie", size, (0, 0, 0), mm, "camera_", .004); o.matrix_world = M @ Matrix.Translation(loc)
    # bordură albă pe buza cutiei
    for size, loc in (((BW + .02, .024, .014), (0, -BD / 2, BH / 2)), ((BW + .02, .024, .014), (0, BD / 2, BH / 2)), ((.024, BD, .014), (-BW / 2, 0, BH / 2)), ((.024, BD, .014), (BW / 2, 0, BH / 2))):
        o = box("buza", size, (0, 0, 0), white, "camera_", .005); o.matrix_world = M @ Matrix.Translation(loc)

# ---------- bradul ----------
TX, TY, Z0, Z1 = -1.15, 0.0, .30, 2.02
def rad(z): return .75 * max(0, (Z1 - z) / (Z1 - Z0)) ** .97 + .012
ace = []
for q, c in enumerate(((.028, .115, .040), (.042, .150, .048), (.066, .195, .062))):
    ace.append(mat("ace%d" % q, c, .42, sheen=.05))
bark = add_bump(mat("scoarta", (.11, .06, .032), .9), "noise", 60, .8, .005)
def needle(v, f, p, d, L, w):
    a = d.orthogonal().normalized(); b = d.cross(a); i = len(v)
    v += [p + a * w, p + (-.5 * a + .87 * b) * w, p + (-.5 * a - .87 * b) * w, p + d * L]
    f += [(i, i + 1, i + 3), (i + 1, i + 2, i + 3), (i + 2, i, i + 3)]
def spray(seed):
    r = random.Random(seed); v, f, sv, sf = [], [], [], []
    def stem(p, d, L):
        n = int(L * 1750); side = d.cross(Vector((0, 0, 1))).normalized(); up = side.cross(d)
        i = len(sv); sv.extend([p + side * .003, p - side * .003, p + up * .003, p + d * L]); sf.extend([(i, i + 1, i + 3), (i + 1, i + 2, i + 3), (i + 2, i, i + 3)])
        for k in range(n):
            t = k / n; a = r.uniform(0, TAU); q = p + d * L * t
            o = side * math.cos(a) * 1.25 + up * math.sin(a) * .8
            nd = (o + d * r.uniform(.55, 1.0)).normalized(); needle(v, f, q, nd, r.uniform(.019, .029) * (1 - .35 * t), .00105)
        for k in range(8): needle(v, f, p + d * L * .97, (d + Vector((r.gauss(0, .3), r.gauss(0, .3), r.gauss(0, .3)))).normalized(), .02, .00105)
    X = Vector((1, 0, 0)); stem(Vector((0, 0, 0)), X, .24)
    for k in range(7):
        t = .03 + k * .028; s = 1 if k % 2 else -1; L = .115 * (1 - k * .09)
        stem(X * t, Vector((.72, s * .70, r.uniform(-.12, .12))).normalized(), L)
    me = bpy.data.meshes.new("spray"); n0 = len(v); me.from_pydata([tuple(p) for p in v + sv], [], f + [tuple(a + n0 for a in q) for q in sf]); me.update()
    me.materials.append(ace[seed % 3]); me.materials.append(bark)
    me.polygons.foreach_set("material_index", [0] * len(f) + [1] * len(sf)); return me
SPR = [spray(i) for i in range(6)]
def put(me, p, d, roll, s):
    d = d.normalized(); y = Vector((0, 0, 1)).cross(d).normalized(); z = d.cross(y)
    M = Matrix((d, y, z)).transposed().to_4x4()
    o = bpy.data.objects.new("s", me); o.matrix_world = Matrix.Translation(p) @ M @ Matrix.Rotation(roll, 4, "X") @ Matrix.Scale(s, 4); COLS["brad"].objects.link(o)
bv, bf = [], []
def limb(p, q, r):
    d = (q - p).normalized(); a = d.orthogonal().normalized(); b = d.cross(a); i = len(bv)
    for e, rr in ((p, r), (q, r * .55)):
        for k in range(5): bv.append(e + (a * math.cos(TAU * k / 5) + b * math.sin(TAU * k / 5)) * rr)
    for k in range(5): bf.append((i + k, i + (k + 1) % 5, i + 5 + (k + 1) % 5, i + 5 + k))
limb(Vector((TX, TY, .1)), Vector((TX, TY, Z1)), .035)
z = Z0; ph = 0; NT = 0
while z < Z1 - .02:
    t = (z - Z0) / (Z1 - Z0); L = rad(z); n = max(4, int(round(15 * (1 - t) ** .75 + 3))); ph += 2.4
    for k in range(n):
        a = ph + TAU * (k + R.uniform(-.25, .25)) / n; l_ = L * R.uniform(.86, 1.07)
        el = -.20 + .75 * t + R.uniform(-.08, .08); h = Vector((math.cos(a), math.sin(a), 0)); p0 = Vector((TX, TY, z + R.uniform(-.015, .015)))
        def P(s): return p0 + h * (l_ * s) + Vector((0, 0, l_ * (el * s + .16 * s * s)))
        limb(p0, P(.5), .009); limb(P(.5), P(.97), .006)
        m = max(2, int(l_ / .075)); sc = .30 + .74 * min(1, l_ / .42)
        for j in range(m):
            s = 1 - (j / m) * .80; tip = min(.75, .20 * sc / l_)
            q = P(max(0, s - tip)); d = P(s) - P(max(0, s - .1))
            if j: d = d.normalized() + Vector((-h.y, h.x, 0)) * (.62 if j % 2 else -.62) + Vector((0, 0, R.uniform(-.1, .22)))
            put(SPR[R.randrange(6)], q, d, R.uniform(-.35, .35), sc * R.uniform(.9, 1.12)); NT += 1
    z += .062 - .022 * t
for k in range(7): put(SPR[k % 6], Vector((TX, TY, Z1 - .14 + k * .015)), Vector((.5 * math.cos(k * 2.4), .5 * math.sin(k * 2.4), 1)), 0, .34)
put(SPR[0], Vector((TX, TY, Z1 - .09)), Vector((.02, 0, 1)), 0, .5)
mesh("lemnbrad", bv, bf, bark, "brad", True)
print("ramurele", NT)
# coș împletit
cos = add_bump(mat("cos", (.40, .24, .11), .7), "noise", 30, .3, .002)
for j in range(11):
    zz = .03 + j * .022; r0 = .17 + .0045 * j
    tube("cos", [(TX + (r0 + .007 * math.sin(20 * TAU * i / 160 + j * math.pi)) * math.cos(TAU * i / 160), TY + (r0 + .007 * math.sin(20 * TAU * i / 160 + j * math.pi)) * math.sin(TAU * i / 160), zz) for i in range(160)], .013, cos, "camera_", True)
box("pamant", (.26, .26, .02), (TX, TY, .22), bark, "camera_", .01)

# ---------- ornamente ----------
def metal(n, c, r=.1, **k): return mat(n, c, r, 1, coat=.6, **k)
gold = metal("aur", (.95, .56, .14), .16); silver = metal("argint", (.85, .86, .9), .14)
rosu, auriu, albastru = metal("rosu", (.62, .012, .015), .09), metal("auriu", (.95, .52, .10), .10), metal("albastru", (.02, .11, .55), .09)
rosu2 = add_bump(metal("rosu2", (.60, .012, .02), .38), "vor", 24, .25, .003)
violet, smarald = metal("violet", (.30, .03, .50), .10), metal("smarald", (.01, .34, .13), .10)
roz = metal("roz", (.85, .14, .32), .14)
glit = add_bump(mat("sclipici", (.95, .93, .88), .35, .6), "noise", 900, 1, .004)
glitg = add_bump(mat("sclipiciaur", (.98, .60, .16), .3, 1), "vor", 420, 1, .006)
albastru2 = metal("albastru2", (.03, .20, .62), .35)
def sph(r, n=40): return [(r * math.sin(math.pi * i / n), r * math.cos(math.pi * i / n)) for i in range(n + 1)]
def cap(top):
    a = lathe("cap", [(0, top + .016), (.011, top + .016), (.013, top + .013), (.0135, top - .006)], gold, "sprite", 24, .06, 12)
    b = tube("inel", [(.009 * math.cos(TAU * i / 24), 0, top + .024 + .009 * math.sin(TAU * i / 24)) for i in range(24)], .0014, gold, "sprite", True); return [a, b]
def ball(m, r=.075, flute=0, nfl=12): return [lathe("glob", sph(r), m, "sprite", 128, flute, nfl)] + cap(r)
def dots(r, m, rows=((0, 12), (.42, 10), (-.42, 10), (.8, 6), (-.8, 6)), s=.007):
    o = []
    for e, n in rows:
        for k in range(n):
            a = TAU * (k + (.5 if abs(e) in (.42,) else 0)) / n; p = Vector((math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)))
            b = lathe("pct", sph(s, 8), m, "sprite", 12); b.location = p * r * .99; o.append(b)
    return o
def bands(r, m, es=(.30, -.30)): return [tube("banda", [(r * 1.003 * math.cos(e + .10 * math.sin(8 * TAU * i / 128)) * math.cos(TAU * i / 128), r * 1.003 * math.cos(e + .10 * math.sin(8 * TAU * i / 128)) * math.sin(TAU * i / 128), r * math.sin(e + .10 * math.sin(8 * TAU * i / 128))) for i in range(128)], .0035, m, "sprite", True) for e in es]
def spline(pts, n=12):
    o = []
    for i in range(len(pts) - 1):
        a, b, c, d = pts[max(0, i - 1)], pts[i], pts[i + 1], pts[min(len(pts) - 1, i + 2)]
        for k in range(n):
            t = k / n; o.append(tuple(max(0, .5 * (2 * b[j] + (c[j] - a[j]) * t + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * t * t + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * t ** 3)) if j == 0 else .5 * (2 * b[j] + (c[j] - a[j]) * t + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * t * t + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * t ** 3) for j in (0, 1)))
    return o + [pts[-1]]
def picatura(): return [lathe("pic", spline([(.012, .105), (.022, .075), (.050, .03), (.066, -.02), (.052, -.068), (0, -.092)]), violet, "sprite", 96, .02, 8, 25)] + cap(.105) + bands(.066, glitg, ())
def ceapa(): return [lathe("ceapa", spline([(.012, .095), (.030, .078), (.072, .03), (.074, -.01), (.040, -.055), (.014, -.085), (0, -.125)]), smarald, "sprite", 128, .035, 10)] + cap(.095) + [tube("b", [(.077 * math.cos(TAU * i / 96), .077 * math.sin(TAU * i / 96), .012) for i in range(96)], .004, glitg, "sprite", True)]
def turture(m, tw): return [lathe("turt", [(.004 + .029 * math.sin(math.pi * min(1, (i / 90) * 1.0 + .13)) ** .8 * (1 - (i / 90) * .75), .115 - i / 90 * .25) for i in range(90)] + [(0, -.137)], m, "sprite", 96, .16, 5, tw)] + cap(.115)
def grid(fn, nu, nv, m, name="g", thick=.0022):
    v = [fn(i / nu, j / nv) for i in range(nu + 1) for j in range(nv + 1)]; f = [(i * (nv + 1) + j, i * (nv + 1) + j + 1, (i + 1) * (nv + 1) + j + 1, (i + 1) * (nv + 1) + j) for i in range(nu) for j in range(nv)]
    o = mesh(name, v, f, m, "sprite", True); s = o.modifiers.new("s", "SOLIDIFY"); s.thickness = thick; s.offset = 0; return o
def funda(m, edge):
    o = []
    for s in (-1, 1):
        def loop(u, w, s=s):
            a = TAU * u; x = .093 * (1 - math.cos(a)) / 2 ; k = min(1, x / .06) ** .7
            wd = .014 + .042 * k; q = (w - .5) * 2
            y = -.030 * math.sin(a) * (.35 + .65 * k); pl = .0045 * math.cos(q * 7) * (1 - k * .75)
            return (s * (x + .004 - .010 * q * q * k), y + pl - .012 * k, q * wd + .016 * k + .004 * s)
        o.append(grid(loop, 48, 22, m, "bucla"))
        for q in (0, 1): o.append(tube("tiv", [Vector(loop(i / 60, q)) for i in range(61)], .0018, edge, "sprite"))
        def tail(u, w, s=s):
            q = (w - .5) * 2; L = .125 * u - (.020 * (1 - abs(q)) if u > .999 else 0) * 1.0
            L = .125 * u - .022 * (1 - abs(q)) * u ** 6
            return (s * (.006 + .060 * u ** .9) + q * (.010 + .017 * min(1, u * 2)), .004 + .010 * math.sin(u * 5 + s) + .004 * math.cos(q * 5) * (1 - u), -.006 - L + q * s * .012)
        o.append(grid(tail, 30, 14, m, "coada"))
        for q in (0, 1): o.append(tube("tiv", [Vector(tail(i / 40, q)) for i in range(41)], .0016, edge, "sprite"))
    k = lathe("nod", [(.019 * abs(math.sin(math.pi * i / 20)) ** .55, .021 * math.cos(math.pi * i / 20)) for i in range(21)], m, "sprite", 32, .04, 9); k.location.y = -.022; k.scale.y = .75
    return o + [k]
catifea = mat("catifea", (.40, .003, .008), .5, sheen=.12); satin = add_bump(mat("satin", (.80, .48, .13), .30, .35), "noise", 300, .08, .001)
def stea(r=.15):
    v = [(0, -.045, 0), (0, .045, 0)]
    for i in range(10): a = math.pi / 2 + TAU * i / 10; q = r if i % 2 == 0 else r * .43; v.append((q * math.cos(a), 0, q * math.sin(a)))
    f = []
    for i in range(10): j = (i + 1) % 10; f += [(0, 2 + j, 2 + i), (1, 2 + i, 2 + j)]
    m = add_bump(mat("steaua", (1, .62, .16), .22, .9, coat=.5, emit=(1, .55, .15), es=.35), "vor", 260, .35, .003)
    o = mesh("stea", v, f, m, "sprite"); b = o.modifiers.new("b", "BEVEL"); b.width = .004; b.segments = 2
    return [o] + [tube("raza", [Vector(v[2 + i]) * .97 + Vector((0, -.003, 0)), Vector((0, -.046, 0))], .0022, glitg, "sprite") for i in range(0, 10, 2)] + [lathe("soclu", [(.030, -.17), (.020, -.10), (.012, -.05)], gold, "sprite", 32)]
TM = {"auriu": metal("bet_aur", (.98, .56, .12), .22), "argintiu": metal("bet_arg", (.85, .87, .92), .20), "rosu": metal("bet_ros", (.75, .02, .03), .22)}
def tinsel(path, m, c, r=.030, dens=2600, seed=1, name="beteala"):
    rr = random.Random(seed); v, f = [], []; P = [Vector(p) for p in path]; Ls = [(P[i + 1] - P[i]).length for i in range(len(P) - 1)]
    for i, L in enumerate(Ls):
        d = (P[i + 1] - P[i]).normalized(); a = d.orthogonal().normalized(); b = d.cross(a)
        for _ in range(max(1, int(L * dens))):
            p = P[i].lerp(P[i + 1], rr.random()); g = rr.uniform(0, TAU); o = (a * math.cos(g) + b * math.sin(g) + d * rr.uniform(-.5, .5)).normalized()
            s = o.cross(Vector((rr.gauss(0, 1), rr.gauss(0, 1), rr.gauss(0, 1)))).normalized() * .0016; k = r * rr.uniform(.6, 1.1); e = o * k; bend = d * rr.uniform(-.3, .3) * k; n = len(v)
            v += [p - s, p + s, p + e * .55 + s, p + e * .55 - s, p + e + bend]; f += [(n, n + 1, n + 2, n + 3), (n + 3, n + 2, n + 4)]
    return mesh(name, v, f, m, c)
def coil(m, seed=3): return [tinsel([((.062 + .012 * math.sin(i * .9)) * math.cos(i * .22), -.01 + .022 * math.sin(i * .37), .052 * math.sin(i * .22) + .010 * math.cos(i * .61)) for i in range(90)], m, "sprite", .024, 2400, seed)]
BULB = [(1, .10, .05), (1, .62, .12), (.10, .85, .20), (.10, .35, 1), (1, .15, .55)]
wire = mat("cablu", (.012, .045, .018), .45)
bulbmat = [mat("bec%d" % i, tuple(.03 + .85 * a for a in c), .10, coat=.8, emit=c, es=.22) for i, c in enumerate(BULB)]
def bulb(p, d, i, c, s=1.0):
    o = lathe("bec", [(0, .034 * s), (.004 * s, .031 * s), (.0095 * s, .018 * s), (.010 * s, .010 * s), (.006 * s, 0)], bulbmat[i], c, 16)
    b = lathe("soc", [(.0068 * s, .002 * s), (.0068 * s, -.014 * s), (0, -.014 * s)], wire, c, 12)
    M = Matrix.Translation(p) @ Vector(d).to_track_quat("Z", "Y").to_matrix().to_4x4(); o.matrix_world = M; b.matrix_world = M; return [o, b]
def ghem():
    pts = [(.070 * math.cos(i * .31) * (1 + .16 * math.sin(i * .77)), .022 * math.sin(i * .53) - .005, .056 * math.sin(i * .31) * (1 + .2 * math.cos(i * .57))) for i in range(150)]
    o = [tube("cablu", pts, .0026, wire, "sprite")]
    for k in range(16): p = Vector(pts[4 + k * 9]); o += bulb(p + Vector((0, -.012, 0)), Vector((p.x * 6, -1, p.z * 6)), k % 5, "sprite", 1.05)
    return o
lana = add_bump(mat("lana", (.36, .005, .010), .92, sheen=.15), "wave", 34, .9, .006, (.50, .012, .016), (1, 1, 1)); lanaA = add_bump(mat("lanaA", (.82, .78, .70), .95, sheen=.7), "noise", 130, 1, .008)
def manusa(inchisa):
    v, f = [], []
    def ell(c, s, rot=0):
        n0 = len(v); n, k = 24, 12; ca, sa = math.cos(rot), math.sin(rot)
        for i in range(k + 1):
            for j in range(n):
                a, b = math.pi * i / k, TAU * j / n; x, y, zz = s[0] * math.sin(a) * math.cos(b), s[1] * math.sin(a) * math.sin(b), s[2] * math.cos(a)
                v.append((c[0] + x * ca - zz * sa, c[1] + y, c[2] + x * sa + zz * ca))
        for i in range(k):
            for j in range(n): f.append((n0 + i * n + j, n0 + i * n + (j + 1) % n, n0 + (i + 1) * n + (j + 1) % n, n0 + (i + 1) * n + j))
    ell((0, 0, 0), (.058, .034, .062)); ell((0, 0, -.045), (.043, .032, .045))
    if inchisa:
        for k in range(4): ell((-.036 + k * .024, -.022, .034), (.0165, .028, .030))
        ell((.040, -.026, .004), (.018, .020, .040), .75)
    else:
        ell((-.004, 0, .062), (.052, .029, .062)); ell((.066, -.004, .012), (.021, .021, .050), -.62)
    o = mesh("manusa", v, f, lana, "sprite"); m = o.modifiers.new("r", "REMESH"); m.mode = "VOXEL"; m.voxel_size = .0032; m.use_smooth_shade = True
    s = o.modifiers.new("s", "SMOOTH"); s.iterations = 14; s.factor = .6
    c = lathe("manseta", [(.040, -.075), (.050, -.080), (.055, -.095), (.054, -.112), (.047, -.124), (.036, -.124)], lanaA, "sprite", 64); c.scale.y = .78
    fulg = []
    if not inchisa:
        for a in range(3):
            q = a * math.pi / 3; fulg.append(tube("fulg", [(.028 * math.cos(q) * t, -.0345 + .004 * abs(t), .008 + .028 * math.sin(q) * t) for t in (-1, -.5, 0, .5, 1)], .0034, lanaA, "sprite"))
    return [o, c] + fulg

SPRITE = {  # nume: (constructor, latura cadrului în metri, rezoluție)
    "rosu1": (lambda: ball(rosu), .24, 288), "rosu2": (lambda: ball(rosu2) + bands(.075, glit), .24, 288),
    "auriu1": (lambda: ball(auriu), .24, 288), "auriu2": (lambda: ball(auriu, .076, .045, 16) , .24, 288),
    "albastru1": (lambda: ball(albastru), .24, 288), "albastru2": (lambda: ball(albastru2) + dots(.075, glit), .24, 288),
    "forma1": (picatura, .30, 320), "forma2": (ceapa, .30, 320),
    "turture1": (lambda: turture(silver, 60), .32, 320), "turture2": (lambda: turture(roz, -60), .32, 320),
    "funda1": (lambda: funda(catifea, gold), .30, 352), "funda2": (lambda: funda(satin, mat("tivr", (.45, .01, .015), .5)), .30, 352),
    "beteala_auriu": (lambda: coil(TM["auriu"]), .26, 320), "beteala_argintiu": (lambda: coil(TM["argintiu"]), .26, 320), "beteala_rosu": (lambda: coil(TM["rosu"]), .26, 320),
    "luminite": (ghem, .26, 320), "stea": (stea, .40, 512),
    "manusa": (lambda: manusa(False), .32, 384), "manusa_inchisa": (lambda: manusa(True), .32, 384),
}
PROTO = {k: f[0]() for k, f in SPRITE.items()}
bpy.context.view_layer.update()
PM_ = {k: [o.matrix_world.copy() for o in v] for k, v in PROTO.items()}
def place(kind, M, c="camera_"):
    for o, m in zip(PROTO[kind], PM_[kind]):
        n = bpy.data.objects.new(o.name + "_c", o.data); n.matrix_world = M @ m; COLS[c].objects.link(n)
        for md in o.modifiers:
            k = n.modifiers.new(md.name, md.type)
            for a in ("width", "segments", "thickness", "offset"):
                if hasattr(md, a) and md.type in ("BEVEL", "SOLIDIFY"):
                    try: setattr(k, a, getattr(md, a))
                    except Exception: pass
UP = Matrix.Rotation(-math.pi / 2, 4, "X")  # ornamentele stau cu fața spre deschiderea cutiei
CONT = [("rosu1", "rosu2"), ("auriu1", "auriu2"), ("albastru1", "albastru2"), ("forma1", "forma2"), ("turture1", "turture2"), ("funda1", "funda2"), ("beteala_auriu", "beteala_argintiu", "beteala_rosu"), ("luminite",), ()]
for i, kinds in enumerate(CONT):
    if not kinds: continue
    lay = [(-.19, -.13), (0, -.14), (.19, -.13), (-.20, .03), (0, .02), (.20, .03), (-.19, .16), (0, .16), (.19, .16)]; sc = 1.2
    if i == 3: lay = [(-.20, -.10), (-.065, -.11), (.07, -.10), (.205, -.10), (-.20, .10), (-.065, .10), (.07, .10), (.205, .10)]
    if i == 4: lay = [(-.23 + k * .092, (-.05 if k % 2 else .06)) for k in range(6)]; sc = 1.35
    if i == 5: lay = [(-.15, -.02), (.15, -.03), (0, .12), (-.19, .16), (.20, .16)]; sc = 1.2
    if i in (6, 7): lay = [(-.15, -.09), (.15, -.09), (0, .02), (-.16, .13), (.16, .13)]; sc = 1.65
    for k, (x, y) in enumerate(lay):
        big = kinds[(k + k // 3) % len(kinds)] if len(kinds) == 2 else kinds[k % len(kinds)]
        rot = Matrix.Rotation(R.uniform(-.5, .5) if i != 4 else R.uniform(-.12, .12), 4, "Z") @ Matrix.Rotation(R.uniform(.0, .35), 4, "X")
        place(big, BOX[i] @ Matrix.Translation((x, y, R.uniform(.0, .03) + (.02 if i in (6, 7) else .08 if i == 5 else .012))) @ rot @ UP @ Matrix.Rotation(R.uniform(0, 6) if i < 3 else 0, 4, "Z") @ Matrix.Scale(sc, 4))
# hârtie creponată în cutia stelei
tissue = mat("hartie", (.80, .72, .58), .8, sheen=.3)
def hf(u, w): x, y = (u - .5) * .57, (w - .5) * .44; q = noise.fractal(Vector((x * 9, y * 9, 1)), .8, 2, 5); return BOX[8] @ Vector((x, y, -.03 + .055 * q))
grid(hf, 90, 70, tissue, "hartie"); o = COLS["sprite"].objects["hartie"]; COLS["sprite"].objects.unlink(o); COLS["camera_"].objects.link(o)

# cadouri sub brad
gm = [(.42, .02, .025), (.02, .13, .06), (.70, .60, .42), (.03, .09, .24)]
for (x, y, s, h, a, q) in ((-1.62, -.36, .27, .20, .3, 0), (-.74, -.36, .25, .24, -.25, 3), (-1.36, -.55, .20, .13, -.15, 2), (-.93, -.58, .19, .11, .22, 1)):
    M = Matrix.Translation((x, y, .02 + h / 2)) @ Matrix.Rotation(a, 4, "Z"); o = box("cadou", (s, s * .8, h), (0, 0, 0), add_bump(mat("cad%d" % q, gm[q], .35, coat=.2), "noise", 9, .1, .003), "camera_", .006); o.matrix_world = M
    rib = satin if q != 2 else catifea
    for sz in ((.03, s * .8 + .004, h + .004), (s + .004, .03, h + .004)): o = box("panglica", sz, (0, 0, 0), rib, "camera_", .002); o.matrix_world = M
    place("funda2" if q != 2 else "funda1", M @ Matrix.Translation((0, -.02, h / 2 + .045)) @ Matrix.Rotation(-.7, 4, "X") @ Matrix.Scale(.85, 4))

# ---------- beteală și luminițe pe niveluri ----------
def ringpath(z0, off, sag, a0=-1.75, a1=1.75, waves=5, slope=0, n=130, seed=0):
    p = []
    for i in range(n + 1):
        u = i / n; a = a0 + (a1 - a0) * u; zz = z0 + slope * (u - .5) - sag * abs(math.sin(math.pi * waves * u)) + .012 * math.sin(i * .4 + seed)
        r = rad(zz) * 1.0 + off; p.append(Vector((TX + r * math.sin(a), TY - r * math.cos(a), zz + rad(zz) * -.02)))
    return p
TZ = [.62, .93, 1.22, 1.49, 1.73]; LZ = [.47, .78, 1.08, 1.36, 1.62]
waves = [5, 4, 4, 3, 2]
TIN = [tinsel(ringpath(z, .035, .055 - .006 * i, waves=waves[i], slope=.05 * (-1) ** i, seed=i), TM["auriu"], "beteala", .043 - .002 * i, 4300, 50 + i, "bet%d" % i) for i, z in enumerate(TZ)]
LIT, META_B = [], []
for i, z in enumerate(LZ):
    path = ringpath(z, .045, .05, waves=waves[i], slope=.05 * (-1) ** (i + 1), seed=9 + i)
    ob = [tube("cablu%d" % i, path, .0028, wire, "fire")]; L = 0; nxt = .04; k = 0; bl = []
    for a, b in zip(path, path[1:]):
        L += (b - a).length
        if L > nxt:
            nxt += .085; out = Vector((b.x - TX, b.y - TY, 0)).normalized(); d = out + Vector((0, 0, R.uniform(-.5, .5))) ; c = (k * 2 + i) % 5; k += 1
            ob += bulb(b + out * .012, d, c, "fire", 1.1); bl.append((b + out * .035, c))
    LIT.append(ob); META_B.append(bl)
plights = []
for bl in META_B:
    g = []
    for p, c in bl:
        d = bpy.data.lights.new("b", "POINT"); d.energy = .85; d.color = BULB[c]; d.shadow_soft_size = .012; o = bpy.data.objects.new("b", d); o.location = p; COLS["becuri"].objects.link(o); g.append(o)
    plights.append(g)
STAR = Vector((TX, -.02, Z1 + .155))
sl = bpy.data.lights.new("ls", "POINT"); sl.energy = 17; sl.color = (1, .68, .28); sl.shadow_soft_size = .08; so = bpy.data.objects.new("ls", sl); so.location = STAR + Vector((0, -.22, -.03)); COLS["becuri"].objects.link(so)

# ---------- lumina ----------
def area(loc, tgt, size, e, col):
    d = bpy.data.lights.new("a", "AREA"); d.size = size; d.energy = e; d.color = col; o = bpy.data.objects.new("a", d); o.location = loc; o.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler(); COLS["lumini"].objects.link(o); return o
area((-2.6, -3.6, 3.2), (-.9, 0, 1.0), 1.3, 150, (1, .82, .62))
area((2.7, -3.4, 2.7), (1.1, .4, 1.1), 1.6, 92, (1, .84, .66))
area((.1, -4.8, 1.0), (0, 0, 1.0), 2.2, 26, (1, .88, .74))
area((-.32, .55, 1.9), (-1.0, -.6, .8), .8, 9, (.45, .62, 1))
Wd = bpy.data.worlds.new("w"); S.world = Wd; Wd.use_nodes = True; BG = Wd.node_tree.nodes["Background"]; BG.inputs[0].default_value = (.50, .40, .32, 1); BG.inputs[1].default_value = .30

# ---------- randare ----------
def show(vis=(), hold=(), indirect=(), off=()):
    for n in COLS:
        lc = LC(n); lc.exclude = n in off; lc.holdout = n in hold; lc.indirect_only = n in indirect
def render(name, spp, pct=100, transparent=False, fmt="PNG", mode="RGBA"):
    S.render.film_transparent = transparent; S.cycles.samples = max(8, spp // 8) if TEST else spp
    S.render.resolution_percentage = pct // 2 if TEST else pct
    S.render.image_settings.file_format = fmt; S.render.image_settings.color_mode = mode; S.render.filepath = os.path.join(OUT, name)
    bpy.ops.render.render(write_still=True); print("GATA", name, flush=True)
json.dump({"w": W, "h": H, "ppm": W / 4.6, "boxes": [px(M @ Vector((0, 0, .05))) for M in BOX],
           "tree": {"x": px((TX, TY, 1))[0], "top": px((TX, TY, Z1))[1], "bottom": px((TX, TY, Z0))[1], "base": px((TX - .74, TY, Z0))[0]},
           "tinselY": [px((TX, -rad(z), z - .03))[1] for z in TZ], "lightY": [px((TX, -rad(z), z - .03))[1] for z in LZ],
           "star": px(STAR), "bulbs": [[px(p) + [c, round((p.y - TY), 3)] for p, c in bl] for bl in META_B],
           "sprites": {k: v[1] for k, v in SPRITE.items()}}, open(os.path.join(OUT, "meta.json"), "w"))
ALW = ("sprite", "becuri", "beteala", "fire")
if "baza" in JOBS: show(off=ALW); render("baza", 110)
if "adancime" in JOBS:
    show(off=ALW + ("camera_", "cadouri"))
    vl = bpy.context.view_layer; vl.use_pass_z = True; m = mat("z", (0, 0, 0), 1); n, l, b = nodes(m)
    # materialul scrie distanța direct ca emisie: 0 = în spatele trunchiului, 1 = cel mai aproape
    g = n.new("ShaderNodeNewGeometry"); s = n.new("ShaderNodeSeparateXYZ"); q = n.new("ShaderNodeMapRange"); e = n.new("ShaderNodeEmission")
    q.inputs[1].default_value = .2; q.inputs[2].default_value = -.9; l.new(g.outputs["Position"], s.inputs[0]); l.new(s.outputs["Y"], q.inputs[0]); l.new(q.outputs[0], e.inputs[0]); l.new(e.outputs[0], n["Material Output"].inputs[0])
    vl.material_override = m; S.view_settings.view_transform = "Raw"; S.view_settings.look = "None"; S.cycles.use_denoising = False
    render("adancime", 48, 100, True); vl.material_override = None; S.view_settings.view_transform = "AgX"
    try: S.view_settings.look = "AgX - Medium High Contrast"
    except Exception: pass
    S.cycles.use_denoising = True
if "beteala" in JOBS:
    show(hold=("brad",), indirect=("camera_",), off=("sprite", "becuri", "fire"))
    for col in (["auriu"] if TEST else TM):
        for i, o in enumerate(TIN):
            for q in TIN: q.hide_render = q is not o
            o.data.materials[0] = TM[col]; render(f"beteala_{col}_{i}", 64, 100, True)
if "fire" in JOBS:
    show(hold=("brad",), indirect=("camera_",), off=("sprite", "becuri", "beteala"))
    for i, ob in enumerate(LIT):
        for j, g in enumerate(LIT):
            for o in g: o.hide_render = j != i
        render(f"fire_{i}", 64, 100, True)
if "lumini" in JOBS:
    show(off=("sprite", "beteala", "fire", "lumini")); BG.inputs[1].default_value = 0
    em = []
    for m in bpy.data.materials:
        if m.use_nodes and "Principled BSDF" in m.node_tree.nodes: q = m.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]; em.append((q, q.default_value)); q.default_value = 0
    groups = plights + [[so]]
    for i, g in enumerate(groups):
        for h in groups:
            for o in h: o.hide_render = h is not g
        render(f"lumina_{i}", 96, 50, False, mode="RGB")
    for q, a in em: q.default_value = a
    BG.inputs[1].default_value = .30
if "sprite" in JOBS:
    show(indirect=("camera_",), off=("brad", "beteala", "fire", "becuri"))
    c2 = bpy.data.objects.new("c2", bpy.data.cameras.new("c2")); COLS["lumini"].objects.link(c2); c2.data.type = "ORTHO"; c2.rotation_euler = (math.pi / 2, 0, 0)
    BG.inputs[1].default_value = .8
    for m in bulbmat: m.node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = .1
    P0 = Vector((-.95, -.75, 1.25)); S.camera = c2; c2.location = P0 + Vector((0, -1.2, 0))
    for k, (_, sz, res) in SPRITE.items():
        for kk, obs in PROTO.items():
            for o, m in zip(obs, PM_[kk]): o.hide_render = kk != k; o.matrix_world = Matrix.Translation(P0) @ m
        c2.data.ortho_scale = sz; S.render.resolution_x = S.render.resolution_y = res; render(f"s_{k}", 160, 100, True)
print("TOTUL GATA")
