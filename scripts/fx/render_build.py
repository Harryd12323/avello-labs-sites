# render_build.py -- procedural "house going up" renders for the styles showcase.
#
# Everything (house, lot, trees, sky, lights, cameras) is modelled by this
# script. No downloaded assets or HDRIs. Blender 5.x, Cycles on the Metal GPU,
# OpenImageDenoise, AgX.
#
# How to re-run (PNG masters land in $BUILD_OUT, default is the scratch folder
# used when these were first made; set BUILD_OUT=/some/dir to change it):
#
#   B=/opt/homebrew/bin/blender ; S=scripts/fx/render_build.py
#   $B -b -P $S -- seq d            # 60 desktop frames  -> $BUILD_OUT/seq/d_001.png ... (1280x720)
#   $B -b -P $S -- seq m            # 60 phone frames    -> $BUILD_OUT/seq/m_001.png ... (720x1280, tall camera)
#   $B -b -P $S -- seq d 10-20      # only some frames (also "7" or "1,30,60")
#   $B -b -P $S -- reveal           # reveal/framed.png + reveal/finished.png (1600x1200)
#   $B -b -P $S -- projects         # projects/p_01.png ... p_08.png (640x800)
#   $B -b -P $S -- services         # services/s_01.png ... s_06.png (800x600)
#   $B -b -P $S -- stills          # reveal + projects + services in one go
#   $B -b -P $S -- shot p_03        # one named still (any reveal/projects/services name)
#   $B -b -P $S -- all              # everything above
#   $B -b -P $S -- test T=30 cam=d res=480 spp=32 out=/tmp/x.png   # quick look at one sequence frame
#
# Options for any command: scale=0.5 (smaller test size), spp=N (samples), skip=1 (keep files that
# already exist, to pick up after a GPU hiccup).
# REAL_TEX=1 in the environment is how the site's pictures are made: real Poly Haven textures, photographed
# skies and scanned trees and grass (see ASSETS.md, fetch_assets.py) in place of the code-built ones.
# Known glitch (Dec 7): after about six renders in one Blender run the ground can come out black. Check the
# frames, then redo the bad ones three at a time (seq d 19-21) or singly (shot p_06). To stay clear of it, run
# few renders per Blender run: one shot at a time, `meter d 1,8,16` (three readings a run, all 15 of
# 1,8,16,24,32,38,42,45,48,50,52,54,56,58,60 before any seq), then seq four frames a run.
# Then make the WebP files:   scripts/fx/build_webp.sh
#
# Time line of the sequence (T = frame number, 1..60):
#   1-6 slab, 7-22 wall framing, 23-32 roof framing, 33-42 sheathing,
#   43-52 roofing/windows/door/trim/siding, 53-60 finished at blue hour.

import bpy, bmesh, math, os, sys, time, random
import numpy as np
from mathutils import Vector, Matrix, Euler

OUT = os.environ.get(
    "BUILD_OUT",
    "/private/tmp/claude-501/-Users-harrisravelli-projects-avello-labs-sites/"
    "1a9c4752-9312-417a-a7d2-237c667a2b0d/scratchpad/renders/build")

# ----------------------------------------------------------------------------
# Dimensions (metres). Real framing sizes.
# ----------------------------------------------------------------------------
IN = 0.0254
L = 24 * 12 * IN            # 24 ft long (x)
D = 16 * 12 * IN            # 16 ft deep (y)
PL = 1.5 * IN               # lumber thickness (2x)
SW = 3.5 * IN               # 2x4 width
STUD = 92.625 * IN          # precut stud
WH = PL + STUD + 2 * PL     # top of double top plate above slab
OC16 = 16 * IN
OC24 = 24 * IN
SLAB_TOP = 0.18             # slab top above grade (4 in slab on a thickened edge)
PITCH = math.atan(7 / 12)
TP, CP, SP = math.tan(PITCH), math.cos(PITCH), math.sin(PITCH)
RAF_D = 5.5 * IN            # 2x6 rafters
OVH = 0.40                  # eave overhang
RAKE = 0.30                 # gable overhang
OSB_T = 0.011
HEAD_Z = 2.10
SILL_Z = 0.85
EXPO = 0.15                 # siding exposure
YB = -D / 2 + 0.045         # where the rafter underside meets plate height


DRIVE_DIR = (-0.5595, -0.8288)     # the dirt access drive runs from the lot towards the sequence camera


def zb(y):                  # rafter underside height at y (root coords), both slopes
    return WH + (-abs(y) - YB) * TP


def zt(y):                  # rafter top
    return zb(y) + RAF_D / CP


RIDGE_Z = zt(0.0)
SL = (D / 2 + OVH) / CP     # slope length tail -> ridge centre
WR = L + 2 * RAKE           # roof width along the ridge

OPENINGS = {                # rough openings per wall: (u0, u1, z0, z1, kind)
    0: [(0.97, 2.07, SILL_Z, HEAD_Z, "win"), (3.66 - 0.49, 3.66 + 0.49, 0.0, HEAD_Z, "door"),
        (5.25, 6.35, SILL_Z, HEAD_Z, "win")],
    1: [(1.99, 2.89, SILL_Z, HEAD_Z, "win")],
    2: [(0.97, 2.07, SILL_Z, HEAD_Z, "win"), (5.25, 6.35, SILL_Z, HEAD_Z, "win")],
    3: [(1.99, 2.89, SILL_Z, HEAD_Z, "win")],
}
WALL_LEN = {0: L, 1: D, 2: L, 3: D}

# ----------------------------------------------------------------------------
# Scene bookkeeping
# ----------------------------------------------------------------------------
PARTS = []      # dict(ob, base, t0, dur, off)
WALLS = []      # dict(ob, base, appear, t0, dur)
STATE = {}
MATS = {}
rng = random.Random(7)


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "METAL"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = (d.type == "METAL")
    c = sc.cycles
    c.device = "GPU"
    c.samples = 64
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.02
    c.use_denoising = True
    c.denoiser = "OPENIMAGEDENOISE"
    c.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    try:
        c.denoising_prefilter = "ACCURATE"
    except Exception:
        pass
    c.max_bounces = 6
    c.diffuse_bounces = 3
    c.glossy_bounces = 3
    c.transmission_bounces = 6
    c.transparent_max_bounces = 8
    c.caustics_reflective = False
    c.caustics_refractive = False
    c.sample_clamp_indirect = 6.0
    c.sample_clamp_direct = 0.0
    c.filter_width = 1.5
    sc.render.use_persistent_data = True
    sc.view_settings.view_transform = "AgX"
    try:
        sc.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.render.image_settings.color_depth = "8"
    sc.render.dither_intensity = 1.0
    sc.render.film_transparent = False
    return sc


def link(ob):
    bpy.context.scene.collection.objects.link(ob)
    return ob


def empty(name, parent=None, matrix=None):
    ob = bpy.data.objects.new(name, None)
    link(ob)
    ob.parent = parent
    if matrix is not None:
        ob.matrix_basis = matrix
    return ob


# ----------------------------------------------------------------------------
# Mesh helpers
# ----------------------------------------------------------------------------
def bm_box(bm, lo, hi):
    lo, hi = Vector(lo), Vector(hi)
    r = bmesh.ops.create_cube(bm, size=1.0)
    size = hi - lo
    c = (hi + lo) / 2
    for v in r["verts"]:
        v.co = Vector((v.co.x * size.x, v.co.y * size.y, v.co.z * size.z)) + c
    return r["verts"]


def bm_prism(bm, poly, axis, a0, a1):
    """Extrude a 2D polygon along `axis` (0,1,2). Plane axes are the other two, in x,y,z order."""
    pa = [i for i in range(3) if i != axis]

    def mk(p, a):
        co = [0.0, 0.0, 0.0]
        co[pa[0]], co[pa[1]], co[axis] = p[0], p[1], a
        return bm.verts.new(co)
    v0 = [mk(p, a0) for p in poly]
    v1 = [mk(p, a1) for p in poly]
    n = len(poly)
    faces = [bm.faces.new(v0), bm.faces.new(v1)]
    for i in range(n):
        j = (i + 1) % n
        faces.append(bm.faces.new((v0[i], v0[j], v1[j], v1[i])))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    return v0 + v1


def bm_cyl(bm, center, radius, depth, axis=1, seg=20):
    r = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=radius, radius2=radius, depth=depth)
    for v in r["verts"]:
        x, y, z = v.co
        if axis == 1:
            v.co = Vector((x, z, y))
        elif axis == 0:
            v.co = Vector((z, y, x))
        v.co += Vector(center)
    return r["verts"]


def finish(name, bm, mat, parent, bevel=0.0, smooth=False, center=True):
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bevel, segments=1, profile=0.5, affect="EDGES")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    n = len(me.vertices)
    co = np.zeros(n * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(n, 3)
    c = (co.max(axis=0) + co.min(axis=0)) / 2 if center else np.zeros(3)
    co -= c
    me.vertices.foreach_set("co", co.ravel())
    ext = co.max(axis=0) - co.min(axis=0)
    order = np.argsort(-ext, kind="stable")
    at = me.attributes.new("gco", "FLOAT_VECTOR", "POINT")
    at.data.foreach_set("vector", co[:, order].ravel())
    if smooth:
        me.shade_smooth()
    me.materials.append(mat)
    me.update()
    ob = bpy.data.objects.new(name, me)
    link(ob)
    ob.parent = parent
    ob.location = Vector(c)
    return ob


def box(name, lo, hi, mat, parent, bevel=0.003):
    lo = [min(a, b) for a, b in zip(lo, hi)]
    hi = [max(a, b) for a, b in zip(lo, hi)] if False else hi
    lo2 = [min(a, b) for a, b in zip(lo, hi)]
    hi2 = [max(a, b) for a, b in zip(lo, hi)]
    m = min(h - l for l, h in zip(lo2, hi2))
    bm = bmesh.new()
    bm_box(bm, lo2, hi2)
    return finish(name, bm, mat, parent, bevel=min(bevel, 0.3 * m))


def prism(name, poly, axis, a0, a1, mat, parent, bevel=0.003):
    bm = bmesh.new()
    bm_prism(bm, poly, axis, a0, a1)
    return finish(name, bm, mat, parent, bevel=min(bevel, 0.3 * abs(a1 - a0)))


def rect_minus(rect, holes):
    """rect=(u0,u1,z0,z1); returns sub-rects of rect not covered by holes."""
    u0, u1, z0, z1 = rect
    us, zs = {u0, u1}, {z0, z1}
    for h in holes:
        for u in h[:2]:
            if u0 < u < u1:
                us.add(u)
        for z in h[2:4]:
            if z0 < z < z1:
                zs.add(z)
    us, zs = sorted(us), sorted(zs)
    out = []
    for i in range(len(us) - 1):
        col = []
        for j in range(len(zs) - 1):
            cu, cz = (us[i] + us[i + 1]) / 2, (zs[j] + zs[j + 1]) / 2
            if any(h[0] < cu < h[1] and h[2] < cz < h[3] for h in holes):
                continue
            if col and abs(col[-1][3] - zs[j]) < 1e-9:
                col[-1][3] = zs[j + 1]
            else:
                col.append([us[i], us[i + 1], zs[j], zs[j + 1]])
        out += [tuple(c) for c in col]
    return out


def panel(name, rect, holes, y0, y1, mat, parent):
    """Sheet in a wall's (u, z) plane with openings cut out."""
    rs = rect_minus(rect, holes)
    if not rs:
        return None
    bm = bmesh.new()
    for r in rs:
        bm_box(bm, (r[0], y0, r[2]), (r[1], y1, r[3]))
    return finish(name, bm, mat, parent)


def part(ob, t0, dur=2.0, off=(0, 0, 0.8)):
    if ob is None:
        return None
    PARTS.append(dict(ob=ob, base=ob.matrix_basis.copy(), t0=t0, dur=dur, off=Vector(off)))
    return ob


# ----------------------------------------------------------------------------
# Materials
# ----------------------------------------------------------------------------
class NT:
    def __init__(self, tree):
        self.t = tree
        tree.nodes.clear()

    def n(self, kind, ins=None, **attrs):
        nd = self.t.nodes.new(kind)
        for k, v in attrs.items():
            setattr(nd, k, v)
        for k, v in (ins or {}).items():
            sock = nd.inputs[k]
            if hasattr(v, "is_linked") or isinstance(v, bpy.types.NodeSocket):
                self.t.links.new(v, sock)
            else:
                sock.default_value = v
        return nd

    def link(self, a, b):
        self.t.links.new(a, b)

    def mix(self, fac, a, b, blend="MIX"):
        nd = self.t.nodes.new("ShaderNodeMix")
        nd.data_type = "RGBA"
        nd.blend_type = blend
        for idx, v in ((0, fac), (6, a), (7, b)):
            if isinstance(v, bpy.types.NodeSocket):
                self.t.links.new(v, nd.inputs[idx])
            elif idx == 0:
                nd.inputs[idx].default_value = v
            else:
                nd.inputs[idx].default_value = (*v[:3], 1.0)
        return nd.outputs[2]

    def math(self, op, a, b=None, c=None, clamp=False):
        nd = self.t.nodes.new("ShaderNodeMath")
        nd.operation = op
        nd.use_clamp = clamp
        for idx, v in ((0, a), (1, b), (2, c)):
            if v is None:
                continue
            if isinstance(v, bpy.types.NodeSocket):
                self.t.links.new(v, nd.inputs[idx])
            else:
                nd.inputs[idx].default_value = v
        return nd.outputs[0]

    def ramp(self, fac, stops, interp="LINEAR"):
        nd = self.t.nodes.new("ShaderNodeValToRGB")
        cr = nd.color_ramp
        cr.interpolation = interp
        while len(cr.elements) < len(stops):
            cr.elements.new(0.5)
        for e, (p, col) in zip(cr.elements, stops):
            e.position = p
            e.color = (*col[:3], 1.0) if len(col) >= 3 else (col[0],) * 3 + (1.0,)
        self.t.links.new(fac, nd.inputs[0])
        return nd.outputs[0]

    def gco(self, spread=50.0):
        """Per-part coordinates (longest axis = X) with a random per-object offset."""
        a = self.n("ShaderNodeAttribute", attribute_name="gco")
        oi = self.n("ShaderNodeObjectInfo")
        off = self.n("ShaderNodeVectorMath", {0: oi.outputs["Random"], 3: spread}, operation="SCALE")
        add = self.n("ShaderNodeVectorMath", {0: a.outputs["Vector"], 1: off.outputs[0]}, operation="ADD")
        return add.outputs[0], oi.outputs["Random"]

    def mapping(self, vec, scale=(1, 1, 1), rot=(0, 0, 0), loc=(0, 0, 0)):
        return self.n("ShaderNodeMapping", {"Vector": vec, "Scale": scale, "Rotation": rot, "Location": loc}).outputs[0]

    def noise(self, vec, scale, detail=2.0, rough=0.5, dist=0.0):
        return self.n("ShaderNodeTexNoise", {"Vector": vec, "Scale": scale, "Detail": detail,
                                              "Roughness": rough, "Distortion": dist}).outputs["Factor"]

    def bump(self, height, strength, distance=0.002, normal=None):
        ins = {"Height": height, "Strength": strength, "Distance": distance}
        if normal is not None:
            ins["Normal"] = normal
        return self.n("ShaderNodeBump", ins).outputs[0]

    def out(self, bsdf_or_shader):
        o = self.n("ShaderNodeOutputMaterial")
        self.t.links.new(bsdf_or_shader, o.inputs["Surface"])
        return o


def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    MATS[name] = m
    return m, NT(m.node_tree)


def principled(nt, base, rough, normal=None, metallic=0.0, **extra):
    ins = {"Base Color": base, "Roughness": rough, "Metallic": metallic}
    if normal is not None:
        ins["Normal"] = normal
    ins.update(extra)
    for k in ("Base Color",):
        if not isinstance(ins[k], bpy.types.NodeSocket):
            ins[k] = (*ins[k][:3], 1.0)
    return nt.n("ShaderNodeBsdfPrincipled", ins).outputs[0]


def mat_wood(name, light, dark, knot, rough=0.68, var=0.16, grain=95.0, knots=True):
    m, nt = new_mat(name)
    v, rnd = nt.gco()
    # long streaky grain
    g1 = nt.noise(nt.mapping(v, (1.2, grain, grain * 0.45)), 1.0, 4.0, 0.62, 0.8)
    g2 = nt.noise(nt.mapping(v, (4.0, grain * 3.2, grain * 1.6)), 1.0, 2.0, 0.5, 0.2)
    blot = nt.noise(nt.mapping(v, (0.9, 6.0, 6.0)), 1.0, 2.0, 0.5)
    g = nt.math("ADD", nt.math("MULTIPLY", g1, 0.75), nt.math("MULTIPLY", g2, 0.25))
    col = nt.ramp(g, [(0.30, dark), (0.52, [(a + b) / 2 for a, b in zip(light, dark)]), (0.72, light)])
    # board to board tone shift, plus blotches (sapwood / weathering)
    tone = nt.math("ADD", nt.math("MULTIPLY", rnd, var), 1.0 - var * 0.62)
    tone = nt.math("MULTIPLY", tone, nt.math("ADD", nt.math("MULTIPLY", blot, 0.22), 0.89))
    col = nt.mix(1.0, col, nt.n("ShaderNodeCombineColor", {0: tone, 1: tone, 2: tone}).outputs[0], "MULTIPLY")
    hs = nt.n("ShaderNodeHueSaturation", {"Hue": nt.math("ADD", nt.math("MULTIPLY", rnd, 0.03), 0.485),
                                           "Saturation": nt.math("ADD", nt.math("MULTIPLY", rnd, -0.25), 1.0),
                                           "Value": 1.0, "Color": col}).outputs[0]
    col = hs
    h = g
    if knots:
        vor = nt.n("ShaderNodeTexVoronoi", {"Vector": nt.mapping(v, (0.9, 11.0, 5.0)), "Scale": 1.0,
                                             "Randomness": 1.0}, feature="F1")
        k = nt.n("ShaderNodeMapRange", {"Value": vor.outputs["Distance"], "From Min": 0.035, "From Max": 0.11,
                                         "To Min": 1.0, "To Max": 0.0}).outputs[0]
        col = nt.mix(nt.math("MULTIPLY", k, 0.85), col, knot)
        h = nt.math("SUBTRACT", g, nt.math("MULTIPLY", k, 0.5))
    rg = nt.math("ADD", nt.math("MULTIPLY", g1, 0.2), rough - 0.1)
    b = nt.bump(h, 0.35, 0.0012)
    nt.out(principled(nt, col, rg, b))
    return m


def mat_osb():
    m, nt = new_mat("osb")
    v, rnd = nt.gco()
    cells = []
    for i, ang in enumerate((0.3, 1.35, 2.3)):
        mp = nt.mapping(v, (16.0, 70.0, 150.0), (0, 0, ang), (i * 3.1, i * 1.7, 0))
        vor = nt.n("ShaderNodeTexVoronoi", {"Vector": mp, "Scale": 1.0, "Randomness": 1.0}, feature="F1")
        cells.append(vor)
    sel = nt.noise(nt.mapping(v, (55, 55, 55)), 1.0, 1.0, 0.5)
    a = nt.n("ShaderNodeSeparateColor", {0: cells[0].outputs["Color"]}).outputs[0]
    b = nt.n("ShaderNodeSeparateColor", {0: cells[1].outputs["Color"]}).outputs[1]
    c = nt.n("ShaderNodeSeparateColor", {0: cells[2].outputs["Color"]}).outputs[2]
    s1 = nt.math("GREATER_THAN", sel, 0.42)
    s2 = nt.math("GREATER_THAN", sel, 0.58)
    val = nt.mix(s2, nt.mix(s1, a, b), c)
    val = nt.n("ShaderNodeSeparateColor", {0: val}).outputs[0]
    fine = nt.noise(nt.mapping(v, (40, 400, 400)), 1.0, 2.0, 0.6)
    val2 = nt.math("ADD", nt.math("MULTIPLY", val, 0.8), nt.math("MULTIPLY", fine, 0.2))
    col = nt.ramp(val2, [(0.08, (0.30, 0.185, 0.085)), (0.38, (0.50, 0.335, 0.165)),
                         (0.66, (0.66, 0.49, 0.27)), (0.92, (0.76, 0.615, 0.38))])
    tone = nt.math("ADD", nt.math("MULTIPLY", rnd, 0.14), 0.90)
    col = nt.mix(1.0, col, nt.n("ShaderNodeCombineColor", {0: tone, 1: tone, 2: tone}).outputs[0], "MULTIPLY")
    edge = nt.math("MINIMUM", cells[0].outputs["Distance"], cells[1].outputs["Distance"])
    nrm = nt.bump(nt.math("ADD", val2, nt.math("MULTIPLY", edge, 0.6)), 0.25, 0.0008)
    nt.out(principled(nt, col, nt.math("ADD", nt.math("MULTIPLY", val, 0.22), 0.42), nrm))
    return m


def mat_concrete():
    m, nt = new_mat("concrete")
    geo = nt.n("ShaderNodeNewGeometry")
    p = geo.outputs["Position"]
    big = nt.noise(p, 0.7, 4.0, 0.6, 0.3)
    mid = nt.noise(p, 5.0, 4.0, 0.65)
    fine = nt.noise(p, 90.0, 3.0, 0.7)
    trowel = nt.noise(nt.mapping(p, (1.0, 14.0, 1.0)), 2.0, 2.0, 0.5, 1.5)
    v = nt.math("ADD", nt.math("ADD", nt.math("MULTIPLY", big, 0.5), nt.math("MULTIPLY", mid, 0.3)),
                nt.math("ADD", nt.math("MULTIPLY", fine, 0.08), nt.math("MULTIPLY", trowel, 0.12)))
    col = nt.ramp(v, [(0.28, (0.27, 0.265, 0.25)), (0.5, (0.40, 0.395, 0.375)), (0.72, (0.52, 0.51, 0.485))])
    pores = nt.n("ShaderNodeTexVoronoi", {"Vector": p, "Scale": 220.0}, feature="F1").outputs["Distance"]
    pore = nt.n("ShaderNodeMapRange", {"Value": pores, "From Min": 0.0, "From Max": 0.25, "To Min": 0.0,
                                        "To Max": 1.0}).outputs[0]
    h = nt.math("ADD", nt.math("MULTIPLY", fine, 0.5), nt.math("ADD", nt.math("MULTIPLY", mid, 0.6),
                                                               nt.math("MULTIPLY", pore, 0.25)))
    nt.out(principled(nt, col, nt.math("ADD", nt.math("MULTIPLY", mid, 0.2), 0.72), nt.bump(h, 0.3, 0.0015)))
    return m


def mat_paint(name, color, rough=0.5, var=0.05, grain_bump=0.06):
    m, nt = new_mat(name)
    v, rnd = nt.gco()
    g = nt.noise(nt.mapping(v, (2.5, 160.0, 60.0)), 1.0, 3.0, 0.6, 0.5)
    soft = nt.noise(nt.mapping(v, (1.5, 5.0, 5.0)), 1.0, 2.0, 0.5)
    tone = nt.math("ADD", nt.math("ADD", nt.math("MULTIPLY", rnd, var), 1.0 - var * 0.5),
                   nt.math("MULTIPLY", nt.math("SUBTRACT", soft, 0.5), 0.06))
    base = nt.mix(1.0, color, nt.n("ShaderNodeCombineColor", {0: tone, 1: tone, 2: tone}).outputs[0], "MULTIPLY")
    rg = nt.math("ADD", nt.math("MULTIPLY", soft, 0.12), rough - 0.06)
    nt.out(principled(nt, base, rg, nt.bump(g, grain_bump, 0.0008)))
    return m


def mat_roof_metal():
    m, nt = new_mat("roof_metal")
    v, rnd = nt.gco()
    wav = nt.noise(nt.mapping(v, (0.9, 4.0, 1.0)), 1.0, 1.0, 0.4)
    dust = nt.noise(nt.mapping(v, (2.0, 9.0, 9.0)), 1.0, 3.0, 0.6)
    col = nt.mix(nt.math("MULTIPLY", dust, 0.35), (0.040, 0.044, 0.050), (0.085, 0.088, 0.092))
    rg = nt.math("ADD", nt.math("MULTIPLY", dust, 0.16), 0.30)
    nt.out(principled(nt, col, rg, nt.bump(wav, 0.045, 0.02)))
    return m


def mat_underlay():
    m, nt = new_mat("underlay")
    v, rnd = nt.gco()
    wr = nt.noise(nt.mapping(v, (0.6, 7.0, 7.0)), 1.0, 3.0, 0.55, 1.0)
    col = nt.mix(wr, (0.028, 0.030, 0.034), (0.060, 0.062, 0.068))
    nt.out(principled(nt, col, 0.55, nt.bump(wr, 0.5, 0.01)))
    return m


def mat_glass():
    m, nt = new_mat("glass")
    fr = nt.n("ShaderNodeFresnel", {"IOR": 1.52}).outputs[0]
    fr = nt.math("ADD", nt.math("MULTIPLY", fr, 1.6), 0.03, clamp=True)
    tr = nt.n("ShaderNodeBsdfTransparent", {"Color": (0.86, 0.90, 0.88, 1)}).outputs[0]
    gl = nt.n("ShaderNodeBsdfGlossy", {"Color": (1, 1, 1, 1), "Roughness": 0.0}).outputs[0]
    mx = nt.n("ShaderNodeMixShader", {0: fr}).outputs[0]
    nt.link(tr, mx.node.inputs[1])
    nt.link(gl, mx.node.inputs[2])
    nt.out(mx)
    return m


def mat_plain(name, color, rough, metallic=0.0):
    m, nt = new_mat(name)
    nt.out(principled(nt, color, rough, metallic=metallic))
    return m


def mat_emit(name, color, strength=0.0):
    m, nt = new_mat(name)
    em = nt.n("ShaderNodeEmission", {"Color": (*color, 1), "Strength": strength})
    nt.out(em.outputs[0])
    STATE[name] = em
    return m


def mat_ground():
    m, nt = new_mat("ground")
    geo = nt.n("ShaderNodeNewGeometry")
    p = geo.outputs["Position"]
    xy = nt.mapping(p, (1, 1, 0))
    r = nt.n("ShaderNodeVectorMath", {0: xy}, operation="LENGTH").outputs["Value"]
    edge_n = nt.noise(xy, 0.16, 5.0, 0.62, 0.6)
    edge_f = nt.noise(xy, 2.6, 4.0, 0.7)
    rr = nt.math("ADD", r, nt.math("ADD", nt.math("MULTIPLY", nt.math("SUBTRACT", edge_n, 0.5), 9.0),
                                    nt.math("MULTIPLY", nt.math("SUBTRACT", edge_f, 0.5), 2.2)))
    grass = nt.n("ShaderNodeMapRange", {"Value": rr, "From Min": 19.0, "From Max": 21.0, "To Min": 0.0,
                                         "To Max": 1.0}, interpolation_type="SMOOTHSTEP").outputs[0]
    # the access drive: a dirt track from the lot towards the sequence camera
    sx = nt.n("ShaderNodeSeparateXYZ", {0: p})
    lat = nt.math("ABSOLUTE", nt.math("SUBTRACT", nt.math("MULTIPLY", sx.outputs[0], DRIVE_DIR[1]),
                                      nt.math("MULTIPLY", sx.outputs[1], DRIVE_DIR[0])))
    along = nt.math("ADD", nt.math("MULTIPLY", sx.outputs[0], DRIVE_DIR[0]), nt.math("MULTIPLY", sx.outputs[1], DRIVE_DIR[1]))
    lat = nt.math("ADD", lat, nt.math("MULTIPLY", nt.math("SUBTRACT", edge_f, 0.5), 2.4))
    lat = nt.math("ADD", lat, nt.math("MULTIPLY", nt.math("SUBTRACT", edge_n, 0.5), 3.0))
    drive = nt.n("ShaderNodeMapRange", {"Value": lat, "From Min": 2.6, "From Max": 3.6, "To Min": 1.0,
                                         "To Max": 0.0}, interpolation_type="SMOOTHSTEP").outputs[0]
    drive = nt.math("MULTIPLY", drive, nt.math("GREATER_THAN", along, 0.0))
    grass = nt.math("MULTIPLY", grass, nt.math("SUBTRACT", 1.0, drive))
    # dirt
    d1 = nt.noise(xy, 0.35, 5.0, 0.6, 0.4)
    d2 = nt.noise(xy, 3.5, 5.0, 0.7)
    d3 = nt.noise(xy, 45.0, 3.0, 0.7)
    dv = nt.math("ADD", nt.math("ADD", nt.math("MULTIPLY", d1, 0.5), nt.math("MULTIPLY", d2, 0.35)),
                 nt.math("MULTIPLY", d3, 0.15))
    dirt = nt.ramp(dv, [(0.25, (0.085, 0.068, 0.052)), (0.48, (0.145, 0.118, 0.090)),
                        (0.70, (0.215, 0.180, 0.140)), (0.9, (0.29, 0.255, 0.21))])
    st = nt.n("ShaderNodeTexVoronoi", {"Vector": xy, "Scale": 55.0, "Randomness": 1.0}, feature="F1")
    stone = nt.n("ShaderNodeMapRange", {"Value": st.outputs["Distance"], "From Min": 0.10, "From Max": 0.22,
                                         "To Min": 1.0, "To Max": 0.0}).outputs[0]
    stone_sel = nt.math("GREATER_THAN", nt.n("ShaderNodeSeparateColor", {0: st.outputs["Color"]}).outputs[0], 0.62)
    stone = nt.math("MULTIPLY", stone, stone_sel)
    stone_col = nt.mix(nt.n("ShaderNodeSeparateColor", {0: st.outputs["Color"]}).outputs[1],
                       (0.16, 0.15, 0.135), (0.36, 0.345, 0.32))
    dirt = nt.mix(nt.math("MULTIPLY", stone, 0.9), dirt, stone_col)
    dh = nt.math("ADD", nt.math("ADD", nt.math("MULTIPLY", d2, 0.6), nt.math("MULTIPLY", d3, 0.25)),
                 nt.math("MULTIPLY", stone, 0.35))
    # grass
    g1 = nt.noise(xy, 0.12, 4.0, 0.6, 0.3)
    g2 = nt.noise(xy, 1.4, 4.0, 0.7)
    g3 = nt.noise(nt.mapping(xy, (1.0, 1.0, 1.0)), 60.0, 3.0, 0.8)
    gv = nt.math("ADD", nt.math("ADD", nt.math("MULTIPLY", g1, 0.45), nt.math("MULTIPLY", g2, 0.35)),
                 nt.math("MULTIPLY", g3, 0.20))
    gcol = nt.ramp(gv, [(0.22, (0.022, 0.036, 0.012)), (0.42, (0.048, 0.066, 0.020)),
                        (0.58, (0.092, 0.100, 0.034)), (0.74, (0.17, 0.150, 0.062)), (0.9, (0.24, 0.205, 0.10))])
    gh = nt.math("ADD", nt.math("MULTIPLY", g3, 0.7), nt.math("MULTIPLY", g2, 0.5))
    col = nt.mix(grass, dirt, gcol)
    h = nt.mix(grass, nt.n("ShaderNodeCombineColor", {0: dh, 1: dh, 2: dh}).outputs[0],
               nt.n("ShaderNodeCombineColor", {0: gh, 1: gh, 2: gh}).outputs[0])
    rough = nt.math("ADD", nt.math("MULTIPLY", grass, -0.25), 0.92)
    nrm = nt.bump(h, 0.55, 0.03)
    nt.out(principled(nt, col, rough, nrm))
    return m


def mat_leaf(name, c0, c1):
    m, nt = new_mat(name)
    geo = nt.n("ShaderNodeNewGeometry")
    oi = nt.n("ShaderNodeObjectInfo")
    p = geo.outputs["Position"]
    n1 = nt.noise(p, 0.5, 4.0, 0.75)
    n2 = nt.noise(p, 3.0, 3.0, 0.8)
    v = nt.math("ADD", nt.math("MULTIPLY", n1, 0.6), nt.math("MULTIPLY", n2, 0.4))
    col = nt.ramp(v, [(0.25, c0), (0.75, c1)])
    tone = nt.math("ADD", nt.math("MULTIPLY", oi.outputs["Random"], 0.5), 0.72)
    col = nt.mix(1.0, col, nt.n("ShaderNodeCombineColor", {0: tone, 1: tone, 2: tone}).outputs[0], "MULTIPLY")
    nt.out(principled(nt, col, 0.75, nt.bump(v, 1.0, 0.4)))
    return m


def make_materials():
    M = {}
    M["lumber"] = mat_wood("lumber", (0.69, 0.535, 0.345), (0.47, 0.33, 0.185), (0.16, 0.085, 0.04))
    M["osb"] = mat_osb()
    M["concrete"] = mat_concrete()
    M["siding"] = mat_paint("siding", (0.300, 0.375, 0.405), 0.52, 0.05, 0.10)
    M["trim"] = mat_paint("trim", (0.74, 0.735, 0.71), 0.42, 0.02, 0.03)
    M["roof"] = mat_roof_metal()
    M["underlay"] = mat_underlay()
    M["glass"] = mat_glass()
    M["door"] = mat_wood("door", (0.36, 0.165, 0.060), (0.15, 0.058, 0.022), (0.05, 0.02, 0.01), rough=0.38,
                         var=0.05, grain=60.0, knots=False)
    M["drywall"] = mat_plain("drywall", (0.74, 0.70, 0.63), 0.9)
    M["floor"] = mat_wood("floor", (0.34, 0.21, 0.11), (0.20, 0.11, 0.05), (0.05, 0.02, 0.01), rough=0.4,
                          var=0.05, grain=40.0, knots=False)
    M["dark_metal"] = mat_plain("dark_metal", (0.025, 0.024, 0.022), 0.42, 1.0)
    M["alu"] = mat_plain("alu", (0.62, 0.62, 0.60), 0.35, 1.0)
    M["lamp_glass"] = mat_emit("lamp_glass", (1.0, 0.70, 0.38))
    M["ground"] = mat_ground()
    M["leaf_a"] = mat_leaf("leaf_a", (0.010, 0.019, 0.006), (0.040, 0.058, 0.017))
    M["leaf_b"] = mat_leaf("leaf_b", (0.006, 0.014, 0.008), (0.020, 0.036, 0.016))
    M["bark"] = mat_plain("bark", (0.06, 0.045, 0.032), 0.9)
    M["stone"] = mat_plain("stone", (0.13, 0.115, 0.098), 0.9)
    M["weed"] = mat_leaf("weed", (0.030, 0.044, 0.014), (0.120, 0.115, 0.045))
    if os.environ.get("REAL_TEX"):      # option A of the realism round: real Poly Haven textures (see ASSETS.md)
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import real_common as R
        M["lumber"] = R.pbr("plywood", scale=0.9, box=True, tint=(1.22, 1.16, 1.02))   # paler, like fresh studs
        M["osb"] = R.pbr("oriented_strand_board", scale=0.7, box=True)
        M["concrete"] = R.pbr("concrete_floor", scale=0.35, box=True)
        M["ground"] = R.pbr("brown_mud_dry", scale=0.22, box=True)
    return M


# ----------------------------------------------------------------------------
# Terrain
# ----------------------------------------------------------------------------
def _hash(i, j, seed):
    n = (i * 374761393 + j * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF) / 65535.0


def vnoise(x, y, seed=0):
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    xi = np.floor(x).astype(np.int64)
    yi = np.floor(y).astype(np.int64)
    fx, fy = x - xi, y - yi
    ux, uy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a, b = _hash(xi, yi, seed), _hash(xi + 1, yi, seed)
    c, d = _hash(xi, yi + 1, seed), _hash(xi + 1, yi + 1, seed)
    return (a * (1 - ux) + b * ux) * (1 - uy) + (c * (1 - ux) + d * ux) * uy


def fbm(x, y, seed=0, octaves=4, gain=0.5):
    t, amp, f = 0.0, 1.0, 1.0
    norm = 0.0
    for o in range(octaves):
        t = t + amp * (vnoise(np.asarray(x) * f, np.asarray(y) * f, seed + o * 17) - 0.5)
        norm += amp
        amp *= gain
        f *= 2.0
    return t / norm


def sstep(a, b, x):
    t = np.clip((np.asarray(x, dtype=np.float64) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def ground_h(x, y, detail=True):
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    r = np.sqrt(x * x + y * y)
    # distance outside the slab footprint
    dx = np.maximum(np.abs(x) - L / 2, 0)
    dy = np.maximum(np.abs(y) - D / 2, 0)
    ds = np.sqrt(dx * dx + dy * dy)
    lot = sstep(0.0, 6.0, ds)
    h = 0.55 * fbm(x / 34.0, y / 34.0, 3, 3) * sstep(8.0, 40.0, r)            # lot scale roll
    h = h + sstep(70.0, 600.0, r) * (9.0 + 26.0 * (fbm(x / 420.0, y / 420.0, 11, 4) + 0.5))   # far hills
    h = h + sstep(25, 120, r) * 2.4 * fbm(x / 95.0, y / 95.0, 5, 3)
    if detail:
        fade = 1.0 - sstep(36.0, 44.0, np.maximum(np.abs(x), np.abs(y)))
        clod = 0.085 * fbm(x / 1.7, y / 1.7, 21, 4, 0.55) + 0.03 * fbm(x / 0.45, y / 0.45, 31, 2)
        h = h + clod * (0.22 + 0.78 * lot) * fade
        h = h - 0.02 * (1 - sstep(0.0, 1.0, ds))            # settles a touch against the slab
        lat = x * DRIVE_DIR[1] - y * DRIVE_DIR[0] + 1.1 * fbm(x / 9.0, y / 9.0, 51, 2)
        along = x * DRIVE_DIR[0] + y * DRIVE_DIR[1]
        on = sstep(7.0, 12.0, along) * fade
        for c in (-0.85, 0.85):
            h = h - 0.05 * np.exp(-((lat - c) / 0.17) ** 2) * on * (0.6 + 0.8 * vnoise(along / 2.3, c, 5))
            h = h + 0.018 * np.exp(-((lat - c * 1.5) / 0.14) ** 2) * on
    return h


def build_ground(M):
    # detailed inner patch with real relief
    n, half = 800, 44.0
    xs = np.linspace(-half, half, n)
    X, Y = np.meshgrid(xs, xs, indexing="xy")
    Z = ground_h(X, Y)
    co = np.stack([X, Y, Z], axis=-1).reshape(-1, 3)
    i = np.arange(n * n).reshape(n, n)
    quads = np.stack([i[:-1, :-1], i[:-1, 1:], i[1:, 1:], i[1:, :-1]], axis=-1).reshape(-1, 4)
    _mesh_from_quads("ground_near", co, quads, M["ground"])
    # far ground, polar rings out to the horizon
    radii = [40.0]
    while radii[-1] < 9000:
        radii.append(radii[-1] * 1.07)
    radii = np.array(radii)
    seg = 256
    th = np.linspace(0, 2 * math.pi, seg, endpoint=False)
    R, T = np.meshgrid(radii, th, indexing="ij")
    X, Y = R * np.cos(T), R * np.sin(T)
    # square off the inner ring so it tucks under the patch edge
    k = np.maximum(np.abs(np.cos(T)), np.abs(np.sin(T)))
    inner = (R / k) * (1 - sstep(40, 90, R)) + R * sstep(40, 90, R)
    X, Y = inner * np.cos(T), inner * np.sin(T)
    Z = ground_h(X, Y, detail=False) - 0.06 * (1 - sstep(40, 60, R))
    co = np.stack([X, Y, Z], axis=-1).reshape(-1, 3)
    nr = len(radii)
    i = np.arange(nr * seg).reshape(nr, seg)
    i2 = np.roll(i, -1, axis=1)
    quads = np.stack([i[:-1], i2[:-1], i2[1:], i[1:]], axis=-1).reshape(-1, 4)
    _mesh_from_quads("ground_far", co, quads, M["ground"])


def _mesh_from_quads(name, co, quads, mat):
    me = bpy.data.meshes.new(name)
    nf = len(quads)
    me.vertices.add(len(co))
    me.vertices.foreach_set("co", co.ravel())
    me.loops.add(nf * 4)
    me.loops.foreach_set("vertex_index", quads.ravel().astype(np.int32))
    me.polygons.add(nf)
    me.polygons.foreach_set("loop_start", np.arange(0, nf * 4, 4, dtype=np.int32))
    me.polygons.foreach_set("loop_total", np.full(nf, 4, dtype=np.int32))
    me.update(calc_edges=True)
    me.validate()
    me.shade_smooth()
    me.materials.append(mat)
    return link(bpy.data.objects.new(name, me))


def build_rocks(M):
    meshes = []
    r = random.Random(3)
    for k in range(6):
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
        s = (r.uniform(0.7, 1.3), r.uniform(0.7, 1.3), r.uniform(0.35, 0.7))
        for v in bm.verts:
            d = 1.0 + 0.45 * float(fbm(v.co.x * 1.3 + k * 7, v.co.y * 1.3 + v.co.z * 2.1, 40 + k, 2))
            v.co = Vector((v.co.x * s[0] * d, v.co.y * s[1] * d, v.co.z * s[2] * d))
        me = bpy.data.meshes.new("rock%d" % k)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(M["stone"])
        meshes.append(me)
    for k in range(4200):
        a = r.uniform(0, 2 * math.pi)
        rad = 3.0 + 38.0 * r.random() ** 1.3
        x, y = rad * math.cos(a), rad * math.sin(a)
        if abs(x) < L / 2 + 0.3 and abs(y) < D / 2 + 0.3:
            continue
        if abs(x) < 1.2 and -D / 2 - 1.5 < y < 0:
            continue
        s = 0.010 + 0.045 * r.random() ** 3
        ob = bpy.data.objects.new("rock", meshes[k % 6])
        link(ob)
        ob.location = (x, y, float(ground_h(x, y)) + s * 0.15)
        ob.scale = (s, s, s)
        ob.rotation_euler = (r.uniform(-0.3, 0.3), r.uniform(-0.3, 0.3), r.uniform(0, 6.28))


def build_trees(M):
    r = random.Random(11)

    def displaced(bm, amp, freq, seed):
        for v in bm.verts:
            n = v.normal.copy() if v.normal.length > 0 else v.co.normalized()
            d = float(fbm(v.co.x * freq + v.co.z * freq * 0.7, v.co.y * freq - v.co.z * freq * 0.4, seed, 3))
            v.co += n * d * amp

    def crown(bm, hgt, wid, n, z0):
        # many small leaf masses on an egg-shaped envelope: a lumpy, broken outline
        for b in range(n):
            f = r.random()
            zc = z0 + (hgt - z0) * (0.08 + 0.9 * f)
            env = wid * math.sin(math.pi * min(0.97, 0.12 + 0.86 * f)) ** 0.7
            a = r.uniform(0, 6.28)
            rr = env * r.uniform(0.35, 1.0)
            rad = r.uniform(0.75, 1.5) * (0.7 + 0.5 * (1 - f))
            res = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=rad)
            sq = r.uniform(0.6, 0.85)
            for v in res["verts"]:
                v.co = Vector((v.co.x, v.co.y, v.co.z * sq)) + Vector((rr * math.cos(a), rr * math.sin(a), zc))

    decid, conif, bush = [], [], []
    for k in range(6):
        bm = bmesh.new()
        hgt = r.uniform(9.0, 14.0)
        crown(bm, hgt, r.uniform(2.6, 4.2), r.randint(26, 40), hgt * r.uniform(0.22, 0.34))
        bm.normal_update()
        displaced(bm, 1.1, 1.3, 60 + k)
        tr = bmesh.ops.create_cone(bm, cap_ends=False, segments=8, radius1=0.28, radius2=0.16, depth=hgt * 0.6)
        for v in tr["verts"]:
            v.co.z += hgt * 0.3
        me = bpy.data.meshes.new("decid%d" % k)
        bm.to_mesh(me)
        bm.free()
        me.shade_smooth()
        me.materials.append(M["leaf_a"])
        decid.append(me)
    for k in range(4):
        bm = bmesh.new()
        hgt = r.uniform(13.0, 19.0)
        tiers = 16
        for t in range(tiers):
            f = t / (tiers - 1)
            z0 = hgt * (0.10 + 0.84 * f)
            rad = (hgt * 0.15) * (1.0 - f) ** 0.8 * r.uniform(0.8, 1.15) + 0.12
            res = bmesh.ops.create_cone(bm, cap_ends=False, segments=14, radius1=rad, radius2=rad * 0.2,
                                        depth=hgt * 0.13)
            ox, oy = r.uniform(-0.2, 0.2), r.uniform(-0.2, 0.2)
            for v in res["verts"]:
                v.co += Vector((ox, oy, z0 + hgt * 0.04))
        bm.normal_update()
        displaced(bm, 1.3, 2.9, 90 + k)
        tr = bmesh.ops.create_cone(bm, cap_ends=False, segments=8, radius1=0.2, radius2=0.1, depth=hgt * 0.3)
        for v in tr["verts"]:
            v.co.z += hgt * 0.15
        me = bpy.data.meshes.new("conif%d" % k)
        bm.to_mesh(me)
        bm.free()
        me.shade_smooth()
        me.materials.append(M["leaf_b"])
        conif.append(me)
    for k in range(4):
        bm = bmesh.new()
        crown(bm, 1.0, 1.0, 9, 0.0)
        for v in bm.verts:
            v.co *= 0.55
        bm.normal_update()
        displaced(bm, 0.5, 2.5, 120 + k)
        me = bpy.data.meshes.new("bush%d" % k)
        bm.to_mesh(me)
        bm.free()
        me.shade_smooth()
        me.materials.append(M["leaf_a"])
        bush.append(me)

    def place(me, x, y, s, sink=0.3):
        ob = bpy.data.objects.new("tree", me)
        link(ob)
        ob.location = (x, y, float(ground_h(x, y, False)) - sink)
        ob.scale = (s * r.uniform(0.9, 1.15), s * r.uniform(0.9, 1.15), s * r.uniform(0.9, 1.2))
        ob.rotation_euler = (0, 0, r.uniform(0, 6.28))

    # the wood edge: a deep irregular band a long way off, all the way round
    for k in range(2600):
        a = r.uniform(0, 2 * math.pi)
        dens = float(vnoise(math.cos(a) * 2.3 + 5, math.sin(a) * 2.3 + 5, 77))
        rad = 250.0 + 70.0 * dens + 420.0 * r.random() ** 1.5
        x, y = rad * math.cos(a), rad * math.sin(a)
        if r.random() < 0.3:
            place(conif[k % 4], x, y, r.uniform(0.8, 1.2))
        else:
            place(decid[k % 6], x, y, r.uniform(0.8, 1.35))
    # scrub in the field
    for k in range(420):
        a = r.uniform(0, 2 * math.pi)
        rad = 60.0 + 200.0 * r.random()
        x, y = rad * math.cos(a), rad * math.sin(a)
        if float(vnoise(x / 40.0, y / 40.0, 9)) < 0.5:
            continue
        place(bush[k % 4], x, y, r.uniform(0.6, 1.6), 0.15)


def build_weeds(M):
    """Clumps of rough grass and weeds where the graded dirt meets the field."""
    r = np.random.default_rng(5)
    n = 60000
    a = r.uniform(0, 2 * math.pi, n)
    rad = 17.0 + 44.0 * r.random(n) ** 0.8
    x, y = rad * np.cos(a), rad * np.sin(a)
    lat = np.abs(x * DRIVE_DIR[1] - y * DRIVE_DIR[0])
    along = x * DRIVE_DIR[0] + y * DRIVE_DIR[1]
    edge = fbm(x * 0.16, y * 0.16, 2, 3) * 9.0
    keep = (rad + edge > 20.5) & ~((along > 0) & (lat < 9.0))
    keep &= (vnoise(x / 2.2, y / 2.2, 8) * vnoise(x / 9.0, y / 9.0, 18)) > 0.30
    keep &= (np.maximum(np.abs(x), np.abs(y)) < 43.0)
    x, y = x[keep], y[keep]
    n = len(x)
    z = ground_h(x, y)
    nb = 9
    co = np.zeros((n, nb, 3, 3))
    hgt = (0.10 + 0.26 * r.random((n, 1)) ** 2) * (0.6 + 0.8 * r.random((n, nb)))
    ang = r.uniform(0, 2 * math.pi, (n, nb))
    lean = r.uniform(0.05, 0.5, (n, nb)) * hgt
    wid = 0.018 + 0.03 * r.random((n, nb))
    off = r.uniform(-0.09, 0.09, (n, nb, 2))
    bx = x[:, None] + off[..., 0]
    by = y[:, None] + off[..., 1]
    px, py = -np.sin(ang), np.cos(ang)
    for i, sgn in enumerate((-1, 1)):
        co[:, :, i, 0] = bx + sgn * px * wid
        co[:, :, i, 1] = by + sgn * py * wid
        co[:, :, i, 2] = z[:, None] - 0.02
    co[:, :, 2, 0] = bx + np.cos(ang) * lean
    co[:, :, 2, 1] = by + np.sin(ang) * lean
    co[:, :, 2, 2] = z[:, None] + hgt
    co = co.reshape(-1, 3)
    nt_ = len(co) // 3
    me = bpy.data.meshes.new("weeds")
    me.vertices.add(len(co))
    me.vertices.foreach_set("co", co.ravel())
    me.loops.add(nt_ * 3)
    me.loops.foreach_set("vertex_index", np.arange(nt_ * 3, dtype=np.int32))
    me.polygons.add(nt_)
    me.polygons.foreach_set("loop_start", np.arange(0, nt_ * 3, 3, dtype=np.int32))
    me.polygons.foreach_set("loop_total", np.full(nt_, 3, dtype=np.int32))
    me.update(calc_edges=True)
    me.materials.append(M["weed"])
    link(bpy.data.objects.new("weeds", me))


# ----------------------------------------------------------------------------
# House
# ----------------------------------------------------------------------------
def wall_matrix(i):
    o = [(-L / 2, -D / 2), (L / 2, -D / 2), (L / 2, D / 2), (-L / 2, D / 2)][i]
    return Matrix.Translation((o[0], o[1], 0)) @ Matrix.Rotation(math.radians(90 * i), 4, "Z")


def build_house(M):
    root = empty("house", None, Matrix.Translation((0, 0, SLAB_TOP)))
    lum, osb = M["lumber"], M["osb"]

    # --- slab and stoop (always there) ---
    box("slab", (-L / 2, -D / 2, -0.5), (L / 2, D / 2, 0.0), M["concrete"], root, 0.012)
    box("stoop", (-0.95, -D / 2 - 1.15, -0.5), (0.95, -D / 2 - 0.004, -0.025), M["concrete"], root, 0.012)

    skins = []
    # --- wall framing: built flat, tilted up, one wall at a time ---
    order = {2: 0, 0: 1, 3: 2, 1: 3}       # back, front, left, right
    for wi in range(4):
        wm = wall_matrix(wi)
        fr = empty("wallframe%d" % wi, root, wm)
        skins.append(empty("wallskin%d" % wi, root, wm))
        k = order[wi]
        WALLS.append(dict(ob=fr, base=wm.copy(), appear=6.6 + 3 * k, t0=7.0 + 3 * k, dur=3.0))
        full = wi in (0, 2)
        ua = 0.0 if full else SW
        ub = WALL_LEN[wi] - (0.0 if full else SW)
        ops = OPENINGS[wi]
        # bottom plate (cut at the door), first top plate
        for seg in rect_minus((ua, ub, 0, PL), [(o[0], o[1], -1, 1) for o in ops if o[4] == "door"]):
            box("plate", (seg[0], 0, 0), (seg[1], SW, PL), lum, fr)
        box("top1", (ua, 0, WH - 2 * PL), (ub, SW, WH - PL), lum, fr)
        zs0, zs1 = PL, WH - 2 * PL
        lay = [ua + j * OC16 for j in range(int((ub - ua - PL) / OC16) + 1)]
        if lay[-1] < ub - PL - 0.01:
            lay.append(ub - PL)
        else:
            lay[-1] = ub - PL
        if not full:        # extra stud for the corner
            lay.append(ua + PL)
        for u in lay:
            hit = [o for o in ops if u + PL > o[0] - 2 * PL - 1e-6 and u < o[1] + 2 * PL + 1e-6]
            if not hit:
                box("stud", (u, 0, zs0), (u + PL, SW, zs1), lum, fr)
                continue
            o = hit[0]
            if o[0] <= u and u + PL <= o[1]:
                box("cripple", (u, 0, o[3] + 0.184), (u + PL, SW, zs1), lum, fr)
                if o[2] > 0:
                    box("cripple", (u, 0, zs0), (u + PL, SW, o[2] - PL), lum, fr)
        for o in ops:
            u0, u1, z0, z1, kind = o
            for a in (u0 - 2 * PL, u1 + PL):
                box("king", (a, 0, zs0), (a + PL, SW, zs1), lum, fr)
            for a in (u0 - PL, u1):
                box("jack", (a, 0, zs0), (a + PL, SW, z1), lum, fr)
            box("header", (u0 - PL, 0, z1), (u1 + PL, PL, z1 + 0.184), lum, fr)
            box("header", (u0 - PL, SW - PL, z1), (u1 + PL, SW, z1 + 0.184), lum, fr)
            if z0 > 0:
                box("sill", (u0, 0, z0 - PL), (u1, SW, z0), lum, fr)
                for a in (u0, u1 - PL):
                    box("cripple", (a, 0, zs0), (a + PL, SW, z0 - PL), lum, fr)

    # --- second top plates, lapped over the corners ---
    for j, wi in enumerate((2, 0, 3, 1)):
        full = wi in (0, 2)
        ua = SW if full else 0.0
        ub = WALL_LEN[wi] - (SW if full else 0.0)
        part(box("top2", (ua, 0, WH - PL), (ub, SW, WH), lum, skins[wi]), 18.8 + 0.4 * j, 2.0, (0, 0, 0.7))

    # --- ceiling joists ---
    nraf = int(round(L / OC24)) + 1
    xr = [-L / 2 + j * OC24 for j in range(nraf)]
    xr[-1] = L / 2 - PL
    for j, x in enumerate(xr):
        xj = x + PL if j < nraf - 1 else x - PL
        if j == 0 or j == nraf - 1:
            continue                    # gable ends are framed with studs instead
        poly = [(-D / 2 + 0.01, WH), (D / 2 - 0.01, WH), (D / 2 - 0.01, WH + 0.055), (D / 2 - 0.16, WH + RAF_D),
                (-D / 2 + 0.16, WH + RAF_D), (-D / 2 + 0.01, WH + 0.055)]
        part(prism("joist", poly, 0, xj, xj + PL, lum, root), 22.2 + 0.16 * j, 2.0, (0, 0, 0.9))

    # --- ridge board, rafters, fly rafters, lookouts, gable studs ---
    part(box("ridge", (-L / 2 - RAKE, -PL / 2, RIDGE_Z - 0.19), (L / 2 + RAKE, PL / 2, RIDGE_Z - 0.006), lum, root),
         24.4, 2.2, (0, 0, 1.0))
    yt = -(D / 2 + OVH)

    def raf_poly(sign, y_tail=yt, y_ridge=-PL / 2):
        pts = [(y_tail, zb(y_tail)), (y_ridge, zb(y_ridge)), (y_ridge, zt(y_ridge)), (y_tail, zt(y_tail))]
        return [(sign * p[0], p[1]) for p in pts]

    for j, x in enumerate(xr):
        for sgn in (1, -1):
            part(prism("rafter", raf_poly(sgn), 0, x, x + PL, lum, root), 25.0 + 0.42 * j + (0.2 if sgn < 0 else 0),
                 2.0, (0, 0.25 * sgn, 1.1))
    for e, xs in enumerate((-L / 2 - RAKE, L / 2 + RAKE - PL)):
        t_fly = 29.6 + 0.4 * e
        for sgn in (1, -1):
            part(prism("fly", raf_poly(sgn), 0, xs, xs + PL, lum, root), t_fly, 2.0, (0, 0, 0.9))
            for q in range(4):
                yl = -(0.35 + q * 0.72)
                xa, xb2 = (xs + PL, -L / 2) if e == 0 else (L / 2, xs)
                poly = [(sgn * yl, zt(yl) - 0.089), (sgn * (yl - 0.038), zt(yl - 0.038) - 0.089),
                        (sgn * (yl - 0.038), zt(yl - 0.038)), (sgn * yl, zt(yl))]
                part(prism("lookout", poly, 0, xa, xb2, lum, root), t_fly + 0.2, 1.8, (0, 0, 0.9))
        xg = -L / 2 if e == 0 else L / 2 - SW
        ys = [(-D / 2 + SW + PL) + q * OC16 for q in range(int((D - 2 * SW - 2 * PL) / OC16) + 1)]
        for q, y in enumerate(ys):
            if abs(y + PL / 2) < 0.06:
                continue
            ztop = min(zb(y), zb(y + PL)) - 0.002
            if ztop - WH < 0.12:
                continue
            poly = [(y, WH), (y + PL, WH), (y + PL, zb(y + PL) - 0.002), (y, zb(y) - 0.002)]
            part(prism("gablestud", poly, 0, xg, xg + SW, lum, root), 28.8 + 0.5 * e + 0.08 * q, 1.8, (0, 0, 0.8))

    # --- wall sheathing (OSB), panel by panel ---
    k = 0
    for wi in (0, 3, 1, 2):
        sk = skins[wi]
        holes = [o[:4] for o in OPENINGS[wi]]
        n = int(round(WALL_LEN[wi] / 1.2192))
        for j in range(n):
            u0, u1 = j * 1.2192, (j + 1) * 1.2192
            if wi in (0, 2):
                if j == 0:
                    u0 -= OSB_T
                if j == n - 1:
                    u1 += OSB_T
            p = panel("osb_wall", (u0 + 0.0015, u1 - 0.0015, -0.03, WH), holes, -OSB_T, 0.0, osb, sk)
            part(p, 32.8 + 0.12 * k, 1.8, (0, -0.55, 0.0))
            k += 1
            if wi in (1, 3):            # gable piece above the plate line
                def top(u):
                    return zb(u - D / 2) + 0.07
                pts = [(u0 + 0.0015, WH + 0.002), (u1 - 0.0015, WH + 0.002), (u1 - 0.0015, top(u1))]
                if u0 < D / 2 < u1:
                    pts.append((D / 2, top(D / 2)))
                pts.append((u0 + 0.0015, top(u0)))
                bm = bmesh.new()
                bm_prism(bm, pts, 1, -OSB_T, 0.0)
                part(finish("osb_gable", bm, osb, sk), 35.4 + 0.12 * k, 1.8, (0, -0.55, 0.0))

    # --- roof planes ---
    eave_z = zt(yt)
    rf = []
    mf = Matrix.Translation((-L / 2 - RAKE, yt, eave_z)) @ Matrix.Rotation(PITCH, 4, "X")
    mb = Matrix.Translation((L / 2 + RAKE, -yt, eave_z)) @ Matrix.Rotation(math.pi, 4, "Z") @ Matrix.Rotation(PITCH, 4, "X")
    rf.append(empty("roof_front", root, mf))
    rf.append(empty("roof_back", root, mb))
    rows = [(0.0, 1.2192), (1.2192, 2.4384), (2.4384, SL)]
    k = 0
    for ri, (v0, v1) in enumerate(rows):
        cuts = [0.0]
        u = 1.2192 if ri % 2 else 2.4384
        while u < WR - 0.05:
            cuts.append(u)
            u += 2.4384
        cuts.append(WR)
        for a, b2 in zip(cuts[:-1], cuts[1:]):
            for s in range(2):
                p = box("osb_roof", (a + 0.0015, v0 + 0.0015, 0.0), (b2 - 0.0015, v1 - 0.0015, 0.012), osb, rf[s], 0.001)
                part(p, 36.4 + 0.15 * k + 0.07 * s, 1.7, (0, 0, 0.75))
            k += 1
    # underlayment
    for ri, (v0, v1) in enumerate(rows):
        for s in range(2):
            p = box("underlay", (0.0, v0 - 0.01, 0.012), (WR, min(v1 + 0.08, SL), 0.0138), M["underlay"], rf[s], 0.0)
            part(p, 42.1 + 0.35 * ri + 0.15 * s, 1.6, (0, 0, 0.45))
    # standing seam panels
    npan = int(round(WR / 0.4064))
    pw = WR / npan
    for i in range(npan):
        for s in range(2):
            bm = bmesh.new()
            bm_box(bm, (i * pw + 0.001, -0.025, 0.0138), ((i + 1) * pw - 0.001, SL - 0.02, 0.0162))
            bm_box(bm, ((i + 1) * pw - 0.016, -0.025, 0.0162), ((i + 1) * pw - 0.003, SL - 0.02, 0.046))
            if i == 0:
                bm_box(bm, (0.003, -0.025, 0.0162), (0.016, SL - 0.02, 0.046))
            p = finish("roofpanel", bm, M["roof"], rf[s])
            part(p, 44.4 + 0.115 * i + 0.06 * s, 1.9, (0, -1.3, 0.22))
    for s in range(2):
        bm = bmesh.new()
        bm_box(bm, (-0.03, SL - 0.17, 0.047), (WR + 0.03, SL + 0.004, 0.050))
        bm_box(bm, (-0.03, SL - 0.17, 0.040), (WR + 0.03, SL - 0.166, 0.050))
        part(finish("ridgecap", bm, M["roof"], rf[s]), 48.6, 1.8, (0, 0, 0.6))
        for a, b2 in ((-0.028, 0.024), (WR - 0.024, WR + 0.028)):
            bm = bmesh.new()
            bm_box(bm, (a, -0.03, 0.046), (b2, SL, 0.049))
            side = a if a < 0 else b2 - 0.003
            bm_box(bm, (side, -0.03, -0.07), (side + 0.003, SL, 0.049))
            part(finish("raketrim", bm, M["roof"], rf[s]), 47.6, 1.8, (0, 0, 0.5))
        # eave drip edge
        bm = bmesh.new()
        bm_box(bm, (-0.02, -0.032, 0.0100), (WR + 0.02, 0.05, 0.0138))
        bm_box(bm, (-0.02, -0.032, -0.05), (WR + 0.02, -0.029, 0.0138))
        part(finish("drip", bm, M["roof"], rf[s]), 43.6, 1.6, (0, -0.4, 0.0))

    # --- fascia, rake boards, soffits ---
    tr = M["trim"]
    for sgn in (1, -1):
        y0, y1 = sorted((sgn * (yt - 0.020), sgn * yt))
        part(box("fascia", (-L / 2 - RAKE - 0.02, y0, eave_z - 0.205), (L / 2 + RAKE + 0.02, y1, eave_z + 0.006), tr, root),
             42.6 + (0.3 if sgn < 0 else 0), 1.8, (0, 0.5 * sgn * -1, 0))
        poly = [(sgn * p[0], p[1]) for p in ((yt, zb(yt) - 0.012), (-D / 2 - 0.012, zb(-D / 2 - 0.012) - 0.012),
                                             (-D / 2 - 0.012, zb(-D / 2 - 0.012)), (yt, zb(yt)))]
        part(prism("soffit", poly, 0, -L / 2 - RAKE, L / 2 + RAKE, tr, root, 0.001), 43.0, 1.8, (0, 0, -0.5))
        for e, xs in enumerate((-L / 2 - RAKE - 0.02, L / 2 + RAKE)):
            poly = [(sgn * p[0], p[1]) for p in ((yt - 0.02, zt(yt) - 0.205), (0.0, zt(0) - 0.205),
                                                 (0.0, zt(0) + 0.012), (yt - 0.02, zt(yt) + 0.012))]
            part(prism("rake", poly, 0, xs, xs + 0.02, tr, root), 43.2 + 0.3 * e, 1.8, (0.5 * (-1 if e == 0 else 1), 0, 0))
            xa, xb2 = (-L / 2 - RAKE, -L / 2 - 0.012) if e == 0 else (L / 2 + 0.012, L / 2 + RAKE)
            poly = [(sgn * p[0], p[1]) for p in ((yt, zb(yt) - 0.012), (0.0, zb(0) - 0.012), (0.0, zb(0)), (yt, zb(yt)))]
            part(prism("rakesoffit", poly, 0, xa, xb2, tr, root, 0.001), 43.4 + 0.3 * e, 1.8, (0, 0, -0.5))

    # --- interior (drywall shell) so the windows look into a room ---
    shell = empty("shell", root)
    for wi in range(4):
        holes = [o[:4] for o in OPENINGS[wi]]
        p = panel("drywall", (0.0, WALL_LEN[wi], 0.0, WH), holes, SW, SW + 0.013, M["drywall"], skins[wi])
        part(p, 42.9, 0.01, (0, 0, 0))
    part(box("ceiling", (-L / 2 + SW, -D / 2 + SW, WH - 0.013), (L / 2 - SW, D / 2 - SW, WH), M["drywall"], root, 0), 42.9, 0.01, (0, 0, 0))
    part(box("floor", (-L / 2 + SW, -D / 2 + SW, 0.0), (L / 2 - SW, D / 2 - SW, 0.014), M["floor"], root, 0), 42.9, 0.01, (0, 0, 0))
    # a few simple furnishings so the lit windows are not empty boxes
    part(box("table", (-2.6, 0.2, 0.0), (-1.2, 1.1, 0.75), M["floor"], root, 0.01), 42.9, 0.01, (0, 0, 0))

    # --- windows and door ---
    wk = 0
    cas_holes = {wi: [] for wi in range(4)}
    for wi in (0, 3, 1, 2):
        for o in OPENINGS[wi]:
            u0, u1, z0, z1, kind = o
            unit = empty("unit", skins[wi])
            if kind == "win":
                build_window(unit, o, M)
                cas_holes[wi].append((u0 - 0.09, u1 + 0.09, z0 - 0.135, z1 + 0.11))
            else:
                build_door(unit, o, M)
                cas_holes[wi].append((u0 - 0.09, u1 + 0.09, -1.0, z1 + 0.11))
            part(unit, 43.2 + 0.28 * wk, 2.0, (0, -0.7, 0.0))
            wk += 1

    # --- corner boards ---
    ztop_e = WH - 0.045
    for wi in range(4):
        gable = wi in (1, 3)
        for end in (0, 1):
            ln = WALL_LEN[wi]
            a, b2 = (-0.045, 0.085) if end == 0 else (ln - 0.085, ln + 0.045)
            if gable:
                a, b2 = (0.0, 0.085) if end == 0 else (ln - 0.085, ln)
            top = ztop_e if not gable else zb(a - D / 2 if end == 0 else b2 - D / 2) - 0.014
            if gable:
                top = min(zb(a - D / 2), zb(b2 - D / 2)) - 0.014
            part(box("corner", (a, -0.045, -0.035), (b2, -OSB_T, top), tr, skins[wi]), 45.0 + 0.1 * wi, 1.8, (0, -0.5, 0))

    # --- lap siding, course by course from the bottom ---
    th = 0.010
    kk = th / EXPO
    zc0 = -0.035

    def lap(bm, verts, ztc):
        for v in verts:
            v.co.y = v.co.y - (ztc - v.co.z) * kk

    ncourse = int(math.ceil((RIDGE_Z - zc0) / EXPO))
    for wi in range(4):
        gable = wi in (1, 3)
        ln = WALL_LEN[wi]
        ua, ub = (0.085, ln - 0.085)
        for c in range(ncourse):
            zc = zc0 + c * EXPO
            ztc = zc + EXPO + 0.022
            bm = bmesh.new()
            if not gable:
                if zc >= ztop_e - 0.01:
                    bm.free()
                    break
                zhi = min(ztc, ztop_e)
                for r in rect_minus((ua, ub, zc, zhi), cas_holes[wi]):
                    vs = bm_box(bm, (r[0], -OSB_T - th, r[2]), (r[1], -OSB_T, r[3]))
                    lap(bm, vs, ztc)
            else:
                def roof(u):
                    return zb(u - D / 2) - 0.014
                if zc < WH - 0.2:
                    for r in rect_minus((ua, ub, zc, ztc), cas_holes[wi]):
                        vs = bm_box(bm, (r[0], -OSB_T - th, r[2]), (r[1], -OSB_T, r[3]))
                        lap(bm, vs, ztc)
                else:
                    # clip the course against the two roof lines
                    def ux(z):          # half width available at height z
                        return (zb(0) - 0.014 - z) / TP
                    wlo, whi = ux(zc), ux(ztc)
                    if wlo <= 0.05:
                        bm.free()
                        break
                    cu = D / 2
                    a0, b0 = max(ua, cu - wlo), min(ub, cu + wlo)
                    if whi > 0.02:
                        a1, b1 = max(ua, cu - whi), min(ub, cu + whi)
                        pts = [(a0, zc), (b0, zc), (b1, ztc), (a1, ztc)]
                        if a0 == ua and cu - wlo < ua:
                            zk = roof(ua)
                            pts = [(a0, zc), (b0, zc), (b0, min(max(roof(ub), zc), ztc)), (b1, ztc), (a1, ztc),
                                   (a0, min(max(zk, zc), ztc))]
                    else:
                        pts = [(a0, zc), (b0, zc), (cu, zc + wlo * TP)]
                    vs = bm_prism(bm, pts, 1, -OSB_T - th, -OSB_T)
                    lap(bm, vs, ztc)
            if len(bm.verts) == 0:
                bm.free()
                continue
            p = finish("siding", bm, M["siding"], skins[wi])
            part(p, 45.6 + 0.2 * c + 0.05 * wi, 1.2, (0, -0.24, 0.0))

    # --- porch light and interior lights ---
    fx = empty("porchlight", skins[0])
    lu, lz = 3.66 + 0.49 + 0.09 + 0.24, 1.86
    box("plate", (lu - 0.055, -0.060, lz - 0.11), (lu + 0.055, -0.040, lz + 0.11), M["dark_metal"], fx, 0.004)
    box("arm", (lu - 0.012, -0.14, lz + 0.085), (lu + 0.012, -0.06, lz + 0.105), M["dark_metal"], fx, 0.003)
    box("cap", (lu - 0.07, -0.21, lz + 0.075), (lu + 0.07, -0.07, lz + 0.092), M["dark_metal"], fx, 0.004)
    box("base", (lu - 0.05, -0.19, lz - 0.095), (lu + 0.05, -0.09, lz - 0.082), M["dark_metal"], fx, 0.003)
    for a in (-0.05, 0.044):
        for b2 in (-0.19, -0.096):
            box("bar", (lu + a, b2, lz - 0.085), (lu + a + 0.006, b2 + 0.006, lz + 0.078), M["dark_metal"], fx, 0.001)
    g = box("lampglass", (lu - 0.043, -0.183, lz - 0.082), (lu + 0.043, -0.097, lz + 0.075), M["lamp_glass"], fx, 0.002)
    g.visible_shadow = False
    ld = bpy.data.lights.new("porch", "POINT")
    ld.color = (1.0, 0.66, 0.36)
    ld.shadow_soft_size = 0.04
    lo = bpy.data.objects.new("porch_lamp", ld)
    link(lo)
    lo.parent = fx
    lo.location = (lu, -0.14, lz)
    STATE["porch_lamp"] = ld
    part(fx, 46.5, 1.8, (0, -0.5, 0))
    STATE["room_lamps"] = []
    for (x, y) in ((-2.0, 0.2), (1.9, -0.3), (0.0, 1.0)):
        ld = bpy.data.lights.new("room", "POINT")
        ld.color = (1.0, 0.70, 0.40)
        ld.shadow_soft_size = 0.12
        lo = bpy.data.objects.new("room_lamp", ld)
        link(lo)
        lo.parent = root
        lo.location = (x, y, 2.05)
        STATE["room_lamps"].append(ld)
    return root


def build_window(unit, o, M):
    u0, u1, z0, z1, _ = o
    tr = M["trim"]
    f = 0.042
    # frame
    box("wf", (u0, -0.03, z0), (u0 + f, 0.10, z1), tr, unit, 0.002)
    box("wf", (u1 - f, -0.03, z0), (u1, 0.10, z1), tr, unit, 0.002)
    box("wf", (u0, -0.03, z1 - f), (u1, 0.10, z1), tr, unit, 0.002)
    box("wf", (u0, -0.03, z0), (u1, 0.10, z0 + f), tr, unit, 0.002)
    a, b, c, d = u0 + f, u1 - f, z0 + f, z1 - f
    zm = (c + d) / 2
    s = 0.045
    # upper sash (outer), lower sash (inner)
    for (za, zb_, ya, yb) in ((zm - 0.02, d, -0.022, 0.008), (c, zm + 0.02, 0.008, 0.038)):
        box("sash", (a, ya, za), (a + s, yb, zb_), tr, unit, 0.002)
        box("sash", (b - s, ya, za), (b, yb, zb_), tr, unit, 0.002)
        box("sash", (a, ya, zb_ - s), (b, yb, zb_), tr, unit, 0.002)
        box("sash", (a, ya, za), (b, yb, za + s), tr, unit, 0.002)
        box("glass", (a + s - 0.005, (ya + yb) / 2 - 0.002, za + s - 0.005), (b - s + 0.005, (ya + yb) / 2 + 0.002, zb_ - s + 0.005),
            M["glass"], unit, 0.0)
    # casing, head with a drip cap, sill and apron
    for (x0, x1) in ((u0 - 0.09, u0 + 0.004), (u1 - 0.004, u1 + 0.09)):
        box("casing", (x0, -0.047, z0 - 0.04), (x1, -OSB_T, z1 + 0.004), tr, unit, 0.002)
    box("casing", (u0 - 0.105, -0.050, z1 - 0.004), (u1 + 0.105, -OSB_T, z1 + 0.11), tr, unit, 0.002)
    box("dripcap", (u0 - 0.115, -0.062, z1 + 0.11), (u1 + 0.115, -OSB_T, z1 + 0.122), tr, unit, 0.002)
    box("sill", (u0 - 0.11, -0.075, z0 - 0.045), (u1 + 0.11, -0.02, z0 + 0.004), tr, unit, 0.003)
    box("apron", (u0 - 0.09, -0.040, z0 - 0.135), (u1 + 0.09, -OSB_T, z0 - 0.045), tr, unit, 0.002)


def build_door(unit, o, M):
    u0, u1, z0, z1, _ = o
    tr, wood = M["trim"], M["door"]
    f = 0.036
    box("df", (u0, -0.03, 0.0), (u0 + f, 0.10, z1), tr, unit, 0.002)
    box("df", (u1 - f, -0.03, 0.0), (u1, 0.10, z1), tr, unit, 0.002)
    box("df", (u0, -0.03, z1 - f), (u1, 0.10, z1), tr, unit, 0.002)
    box("threshold", (u0, -0.055, 0.0), (u1, 0.10, 0.016), M["alu"], unit, 0.002)
    a, b, c, d = u0 + f + 0.003, u1 - f - 0.003, 0.02, z1 - f - 0.003
    st = 0.115
    holes = []
    # two tall lower panels, three small lites on top
    mid = (a + b) / 2
    holes.append((a + st, mid - st / 2, c + 0.22, c + 1.34))
    holes.append((mid + st / 2, b - st, c + 0.22, c + 1.34))
    lw = (b - a - 2 * st - 2 * 0.045) / 3
    lites = []
    for i in range(3):
        x0 = a + st + i * (lw + 0.045)
        lites.append((x0, x0 + lw, c + 1.50, d - st))
    slab = panel("doorslab", (a, b, c, d), holes + lites, -0.012, 0.033, wood, unit)
    for h in holes:
        box("doorpanel", (h[0] - 0.005, 0.0, h[2] - 0.005), (h[1] + 0.005, 0.022, h[3] + 0.005), wood, unit, 0.0)
        box("raised", (h[0] + 0.035, -0.006, h[2] + 0.035), (h[1] - 0.035, 0.0, h[3] - 0.035), wood, unit, 0.004)
    for h in lites:
        box("lite", (h[0] - 0.004, 0.008, h[2] - 0.004), (h[1] + 0.004, 0.012, h[3] + 0.004), M["glass"], unit, 0.0)
    # shelf under the lites
    box("shelf", (a + 0.02, -0.030, c + 1.435), (b - 0.02, -0.012, c + 1.47), wood, unit, 0.004)
    # lever and deadbolt
    hu, hz = b - 0.065, 0.98
    dm = M["dark_metal"]
    bm = bmesh.new()
    bm_cyl(bm, (hu, -0.017, hz), 0.029, 0.010)
    bm_cyl(bm, (hu, -0.037, hz), 0.010, 0.040)
    bm_box(bm, (hu - 0.115, -0.060, hz - 0.009), (hu + 0.012, -0.046, hz + 0.009))
    bm_cyl(bm, (hu, -0.019, hz + 0.16), 0.027, 0.016)
    finish("hardware", bm, dm, unit)
    for (x0, x1) in ((u0 - 0.09, u0 + 0.004), (u1 - 0.004, u1 + 0.09)):
        box("casing", (x0, -0.047, -0.03), (x1, -OSB_T, z1 + 0.004), tr, unit, 0.002)
    box("casing", (u0 - 0.105, -0.050, z1 - 0.004), (u1 + 0.105, -OSB_T, z1 + 0.11), tr, unit, 0.002)
    box("dripcap", (u0 - 0.115, -0.062, z1 + 0.11), (u1 + 0.115, -OSB_T, z1 + 0.122), tr, unit, 0.002)


# ----------------------------------------------------------------------------
# State: what is built at time T, where the sun is, which lights are on
# ----------------------------------------------------------------------------
def ease_out(p):
    p = min(max(p, 0.0), 1.0)
    return 1 - (1 - p) ** 3


def ease_io(p):
    p = min(max(p, 0.0), 1.0)
    return p * p * p * (p * (p * 6 - 15) + 10)


def _set_hidden(ob, hid, cache={}):
    key = ob.name
    if key not in cache:
        cache[key] = [ob] + list(ob.children_recursive)
    for o in cache[key]:
        o.hide_render = hid
        o.hide_viewport = hid


def apply_build(T):
    for w in WALLS:
        vis = T >= w["appear"]
        _set_hidden(w["ob"], not vis)
        p = ease_io((T - w["t0"]) / w["dur"])
        ang = -math.radians(90) * (1 - p)
        w["ob"].matrix_basis = (w["base"] @ Matrix.Translation((0, SW, 0)) @ Matrix.Rotation(ang, 4, "X")
                                @ Matrix.Translation((0, -SW, 0)))
    for pt in PARTS:
        vis = T >= pt["t0"]
        _set_hidden(pt["ob"], not vis)
        if vis:
            e = ease_out((T - pt["t0"]) / pt["dur"])
            pt["ob"].matrix_basis = Matrix.Translation(pt["off"] * (1 - e)) @ pt["base"]


def lerp_keys(keys, t):
    if t <= keys[0][0]:
        return keys[0][1]
    for (a, va), (b, vb) in zip(keys[:-1], keys[1:]):
        if t <= b:
            f = (t - a) / (b - a)
            f = f * f * (3 - 2 * f)
            return va + (vb - va) * f
    return keys[-1][1]


SUN_AZ = 0.0        # filled in by set_sun; world-space direction to the sun
SEQ_SUN = [(1, 11.0), (22, 8.0), (42, 4.5), (50, 1.2), (55, -2.0), (60, -4.6)]
SEQ_AZ = -113.0     # degrees: sun is front-left of the house, behind the camera's left shoulder


def set_sun(elev_deg, az_deg, size_deg=1.6, strength=1.0):
    if REAL:        # photographed skies: midday above 9 degrees, sunset near the horizon, night below it
        STATE["mix_day"].inputs["Factor"].default_value = min(1.0, max(0.0, (9.0 - elev_deg) / 7.0))
        STATE["mix_night"].inputs["Factor"].default_value = min(1.0, max(0.0, (1.0 - elev_deg) / 5.0))
        STATE["bg"].inputs["Strength"].default_value = strength
        return
    sky = STATE["sky"]
    sky.sun_elevation = math.radians(elev_deg)
    sky.sun_rotation = math.radians(az_deg)
    sky.sun_size = math.radians(size_deg)
    STATE["bg"].inputs["Strength"].default_value = strength


def set_lights(room, porch):
    for ld in STATE["room_lamps"]:
        ld.energy = 110.0 * room
    STATE["porch_lamp"].energy = 26.0 * porch
    STATE["lamp_glass"].inputs["Strength"].default_value = 30.0 * porch
    STATE["lights"] = (room, porch)


REAL = bool(os.environ.get("REAL_TEX"))


def build_world_real(nt):
    """Option A of the realism round: three photographed skies of one open field (Poly Haven Kloppenheim 05, 06
    and 02: midday, sunset, night) light the scene and show behind it. set_sun() blends between them."""
    A = os.path.expanduser("~/.cache/avello-fx-assets/polyhaven/hdri")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Rotation"].default_value = (0, 0, math.radians(float(os.environ.get("SKY_ROT", "0"))))
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
    env = []
    for name in ("kloppenheim_05", "kloppenheim_06", "kloppenheim_02"):
        e = nt.nodes.new("ShaderNodeTexEnvironment")
        e.image = bpy.data.images.load(os.path.join(A, name + "_4k.exr"))
        nt.links.new(mp.outputs["Vector"], e.inputs["Vector"])
        env.append(e)
    m1 = nt.nodes.new("ShaderNodeMix"); m1.data_type = "RGBA"
    m2 = nt.nodes.new("ShaderNodeMix"); m2.data_type = "RGBA"
    nt.links.new(env[0].outputs["Color"], m1.inputs["A"]); nt.links.new(env[1].outputs["Color"], m1.inputs["B"])
    nt.links.new(m1.outputs["Result"], m2.inputs["A"]); nt.links.new(env[2].outputs["Color"], m2.inputs["B"])
    bg = nt.nodes.new("ShaderNodeBackground")
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(m2.outputs["Result"], bg.inputs[0]); nt.links.new(bg.outputs[0], out.inputs[0])
    STATE["sky"], STATE["bg"], STATE["mix_day"], STATE["mix_night"] = None, bg, m1, m2


def build_world():
    w = bpy.data.worlds.new("sky")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    if REAL:
        return build_world_real(nt)
    sky = nt.nodes.new("ShaderNodeTexSky")
    try:
        sky.sky_type = "MULTIPLE_SCATTERING"
    except Exception:
        pass
    sky.sun_disc = True
    sky.altitude = 120.0
    sky.air_density = 1.0
    sky.aerosol_density = 1.6
    sky.ozone_density = 1.0
    bg = nt.nodes.new("ShaderNodeBackground")
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(sky.outputs[0], bg.inputs[0])
    nt.links.new(bg.outputs[0], out.inputs[0])
    STATE["sky"], STATE["bg"] = sky, bg


def build_real_plants():
    """Poly Haven's scanned fir trees in a loose line behind and beside the lot, and its grass clumps in patches
    around the bare ground. Every copy shares the one downloaded mesh, so they cost little memory."""
    import random
    import real_common as R
    rnd = random.Random(7)

    def sources(model, keep):
        root, objs = R.polyhaven_model(model)
        out = []
        for o in objs:
            if o.type == "MESH" and any(k in o.name for k in keep):
                mn, mx = R.bbox([o])
                out.append((o, Matrix.Translation((-(mn.x + mx.x) / 2, -(mn.y + mx.y) / 2, -mn.z)) @ o.matrix_world.copy()))
        for o in objs:
            o.hide_render = True
        return out

    def place(src, x, y, s, sink):
        o, base = src
        c = bpy.data.objects.new(o.name + "_copy", o.data)
        link(c)
        z = float(ground_h(np.array([x]), np.array([y]))[0]) - sink
        c.matrix_world = (Matrix.Translation((x, y, z)) @ Matrix.Rotation(rnd.uniform(0, 6.283), 4, "Z")
                          @ Matrix.Diagonal((s, s, s, 1.0)) @ base)

    firs = sources("fir_tree_01", ("_a_", "_b_", "_c_"))
    for k in range(64):      # behind the house (+Y) and out to both sides; the cameras all stand in front (-Y)
        ang = math.radians(-24 + 228 * (k + rnd.uniform(-0.4, 0.4)) / 63.0)
        r = rnd.uniform(30.0, 46.0) if k % 3 == 0 else rnd.uniform(48.0, 85.0)
        place(firs[k % len(firs)], r * math.cos(ang), r * math.sin(ang), rnd.uniform(0.75, 1.2), 0.25)
    grass = sources("grass_medium_01", ("large", "mid"))
    n = 0
    while n < 3200:
        x, y = rnd.uniform(-40, 40), rnd.uniform(-34, 40)
        if abs(x) < 6.6 and abs(y) < 5.2:                      # the slab and the trodden ground around it
            continue
        if vnoise(x * 0.16, y * 0.16, 3) < 0.45:               # patches, not an even lawn
            continue
        place(grass[rnd.randrange(len(grass))], x, y, rnd.uniform(1.2, 2.4), 0.01)
        n += 1
    bpy.context.scene.cycles.transparent_max_bounces = 24


def set_camera(pos, target, lens=35.0, fstop=None, focus=None, shift=(0.0, 0.0)):
    cam = STATE["cam"]
    pos, target = Vector(pos), Vector(target)
    cam.location = pos
    cam.rotation_euler = (target - pos).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens
    cam.data.shift_x, cam.data.shift_y = shift
    cam.data.dof.use_dof = fstop is not None
    if fstop is not None:
        cam.data.dof.aperture_fstop = fstop
        cam.data.dof.focus_distance = focus if focus else (target - pos).length


def build_scene():
    sc = reset_scene()
    M = make_materials()
    build_world()
    build_ground(M)
    build_rocks(M)
    if REAL:                # real scanned firs and grass replace the code-built trees and weeds
        build_real_plants()
    else:
        build_trees(M)
        build_weeds(M)
    build_house(M)
    cd = bpy.data.cameras.new("cam")
    cd.sensor_width = 36.0
    cd.clip_start, cd.clip_end = 0.05, 20000
    cam = bpy.data.objects.new("cam", cd)
    link(cam)
    sc.camera = cam
    STATE["cam"] = cam
    set_lights(0, 0)
    return sc


# ----------------------------------------------------------------------------
# Rendering
# ----------------------------------------------------------------------------
def render_to(path, w, h, spp, tries=6):
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y = int(w), int(h)
    sc.render.resolution_percentage = 100
    sc.cycles.samples = spp
    sc.render.filepath = path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    for k in range(tries):
        try:
            if os.path.exists(path):
                os.remove(path)
            bpy.ops.render.render(write_still=True)
            if os.path.exists(path):
                return True
        except RuntimeError as e:        # the GPU is shared; a busy moment can fail a render
            print("RENDER RETRY", k, str(e)[:120])
        time.sleep(8 + 6 * k)
    raise SystemExit("render failed: " + path)


def measure(w=160, h=90):
    """Small linear probe render -> log-average luminance of the frame (for auto exposure)."""
    sc = bpy.context.scene
    keep = (sc.render.image_settings.file_format, sc.cycles.use_denoising, sc.view_settings.exposure,
            sc.view_settings.view_transform, sc.view_settings.look)
    sc.render.image_settings.file_format = "OPEN_EXR"
    sc.cycles.use_denoising = False
    path = os.path.join(OUT, "work", "probe_%d.exr" % os.getpid())
    render_to(path, w, h, 12)
    img = bpy.data.images.load(path)
    a = np.array(img.pixels[:], dtype=np.float64).reshape(-1, 4)[:, :3]
    bpy.data.images.remove(img)
    sc.render.image_settings.file_format = keep[0]
    sc.render.image_settings.color_mode = "RGB"
    sc.render.image_settings.color_depth = "8"
    sc.cycles.use_denoising = keep[1]
    lum = a @ np.array([0.2126, 0.7152, 0.0722])
    lum = np.clip(lum, 1e-6, np.percentile(lum, 98))
    return float(np.exp(np.mean(np.log(lum))))


def auto_exposure(key=0.16, w=160, h=90):
    return math.log2(key / measure(w, h))


# --- the scroll sequence ------------------------------------------------------
CAM_DIR = Vector((DRIVE_DIR[0], DRIVE_DIR[1], 0.0)).normalized()


def seq_camera(T, kind):
    s = ease_io((T - 1) / 59.0)
    if kind == "d":
        dist = 29.0 - 4.0 * s
        lens = 35.0
        tgt = Vector((0.15, 0.0, 2.25))
        z = 2.3 - 0.45 * s
    else:
        dist = 29.0 - 4.0 * s
        lens = 48.0
        tgt = Vector((0.15, 0.0, 2.25))
        z = 2.3 - 0.45 * s
    pos = CAM_DIR * dist
    pos.z = z
    set_camera(pos, tgt, lens)


def seq_env(T):
    el = lerp_keys(SEQ_SUN, T)
    set_sun(el, SEQ_AZ)
    room = float(sstep(50.0, 55.5, T))
    porch = float(sstep(52.0, 56.5, T))
    set_lights(room, porch)
    return el


def seq_key(T):
    # how bright the frame is metered: full daylight key early, a little under at blue hour
    return lerp_keys([(1, 0.165), (44, 0.165), (52, 0.135), (60, 0.095)], T)


def seq_exposure_table(kind, w, h):
    """Meter a handful of frames and interpolate, so exposure glides instead of flickering."""
    import json
    cache = os.path.join(OUT, "work", "meter_%s.json" % kind)
    if os.path.exists(cache):           # a restarted run must reuse the same exposures
        return [tuple(k) for k in json.load(open(cache))]
    keys = []
    for T in (1, 8, 16, 24, 32, 38, 42, 45, 48, 50, 52, 54, 56, 58, 60):
        apply_build(T)
        seq_env(T)
        seq_camera(T, kind)
        ev = math.log2(seq_key(T) / measure(*( (160, 90) if w > h else (90, 160) )))
        keys.append((T, ev))
        print("METER", kind, T, round(ev, 3), flush=True)
    json.dump(keys, open(cache, "w"))
    return keys


SKIP = False        # skip=1: leave files that already exist (lets a crashed run pick up where it stopped)


def cmd_seq(kind, frames, scale, spp):
    w, h = (1280, 720) if kind == "d" else (720, 1280)
    w, h = int(w * scale), int(h * scale)
    if SKIP:
        frames = [T for T in frames if not os.path.exists(os.path.join(OUT, "seq", "%s_%03d.png" % (kind, T)))]
        if not frames:
            return
    table = seq_exposure_table(kind, w, h)
    sc = bpy.context.scene
    for T in frames:
        apply_build(T)
        seq_env(T)
        seq_camera(T, kind)
        sc.view_settings.exposure = lerp_keys(table, T)
        t = time.time()
        render_to(os.path.join(OUT, "seq", "%s_%03d.png" % (kind, T)), w, h, spp)
        print("FRAME", kind, T, "%.1fs" % (time.time() - t), flush=True)


# --- stills ------------------------------------------------------------------
def shot(name, folder, size, T, pos, target, lens, sun, key=0.16, lights=(0, 0), fstop=None, spp=160, focus=None,
         shift=(0, 0)):
    return dict(name=name, folder=folder, size=size, T=T, pos=pos, target=target, lens=lens, sun=sun, key=key,
                lights=lights, fstop=fstop, spp=spp, focus=focus, shift=shift)


def all_shots():
    S = []
    T_WALLS, T_FRAMED, T_DONE = 22.1, 32.7, 60.0
    # sun = (elevation, azimuth): direction to the sun is (sin az, cos az); the house front faces -Y
    day = (40.0, -128.0)
    rv = dict(pos=(-9.6, -13.2, 1.75), target=(0.1, 0.0, 2.1), lens=42.0, sun=day, key=0.20, spp=220)
    S.append(shot("framed", "reveal", (1600, 1200), T_FRAMED, **rv))
    S.append(shot("finished", "reveal", (1600, 1200), T_DONE, **rv))
    P = (640, 800)
    S.append(shot("p_01", "projects", P, T_DONE, (0.6, -15.5, 1.6), (0.0, 0.0, 2.2), 45, (8.0, -138.0), 0.17))
    S.append(shot("p_02", "projects", P, T_DONE, (10.8, -10.6, 2.3), (0.0, -0.3, 2.1), 40, (52.0, 150.0), 0.17))
    S.append(shot("p_03", "projects", P, T_DONE, (1.9, -6.3, 1.5), (0.3, -2.44, 1.3), 48, (-3.6, -113.0), 0.11,
                  lights=(1, 1), fstop=2.8))
    S.append(shot("p_04", "projects", P, T_DONE, (-6.7, -5.7, 1.45), (-3.9, -2.75, 2.6), 50, (30.0, -100.0), 0.16, fstop=4.0))
    S.append(shot("p_05", "projects", P, T_DONE, (-3.7, -5.1, 1.6), (-2.14, -2.44, 1.66), 55, (20.0, -138.0), 0.16, fstop=4.0))
    S.append(shot("p_06", "projects", P, T_FRAMED, (-5.7, -5.3, 0.5), (0.0, 0.0, 2.9), 22, (14.0, -20.0), 0.16))
    S.append(shot("p_07", "projects", P, 40.3, (9.2, -11.4, 3.3), (0.0, 0.0, 2.2), 40, (30.0, 170.0), 0.17))
    S.append(shot("p_08", "projects", P, T_DONE, (-7.6, -11.6, 1.4), (0.0, -0.5, 2.4), 35, (-4.6, -113.0), 0.095,
                  lights=(1, 1)))
    V = (800, 600)
    S.append(shot("s_01", "services", V, 3.0, (-6.3, -5.5, 0.8), (-1.0, -0.8, 0.1), 35, (15.0, -113.0), 0.17, fstop=5.6))
    S.append(shot("s_02", "services", V, T_WALLS, (-3.0, -5.0, 1.5), (-1.5, -2.3, 1.6), 35, (25.0, -138.0), 0.16, fstop=4.0))
    S.append(shot("s_03", "services", V, T_FRAMED, (-7.6, -6.6, 4.7), (0.0, 0.0, 3.3), 40, (25.0, -113.0), 0.16))
    S.append(shot("s_04", "services", V, T_DONE, (-5.3, -5.5, 3.7), (-1.5, -1.6, 3.3), 50, (35.0, -150.0), 0.15, fstop=5.6))
    S.append(shot("s_05", "services", V, T_DONE, (-5.4, -4.1, 1.35), (-3.4, -2.44, 1.5), 60, (50.0, -150.0), 0.16, fstop=4.0))
    S.append(shot("s_06", "services", V, T_DONE, (-1.3, -8.4, 1.55), (0.3, -2.44, 1.3), 45, (28.0, -140.0), 0.16))
    return S


def render_shot(s, scale=1.0, spp=None, ev=None):
    sc = bpy.context.scene
    import json
    evf = os.path.join(OUT, "work", "ev_%s.json" % s["name"])
    if SKIP and os.path.exists(os.path.join(OUT, s["folder"], s["name"] + ".png")) and os.path.exists(evf):
        return json.load(open(evf))
    apply_build(s["T"])
    set_sun(*s["sun"])
    set_lights(*s["lights"])
    set_camera(s["pos"], s["target"], s["lens"], s["fstop"], s["focus"], s["shift"])
    w, h = int(s["size"][0] * scale), int(s["size"][1] * scale)
    if ev is None:
        pw = 160 if w >= h else int(160 * w / h)
        ph = int(pw * h / w)
        sc.render.resolution_x, sc.render.resolution_y = pw, ph
        ev = math.log2(s["key"] / measure(pw, ph))
    sc.view_settings.exposure = ev
    t = time.time()
    render_to(os.path.join(OUT, s["folder"], s["name"] + ".png"), w, h, spp or s["spp"])
    json.dump(ev, open(evf, "w"))
    print("SHOT", s["name"], "ev %.2f" % ev, "%.1fs" % (time.time() - t), flush=True)
    return ev


def parse_frames(txt):
    out = []
    for p in txt.split(","):
        if "-" in p:
            a, b = p.split("-")
            out += list(range(int(a), int(b) + 1))
        else:
            out.append(int(p))
    return out


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    pos = [a for a in argv if "=" not in a]
    kw = dict(a.split("=", 1) for a in argv if "=" in a)
    cmd = pos[0] if pos else "test"
    scale = float(kw.get("scale", 1.0))
    spp = int(kw["spp"]) if "spp" in kw else None
    global SKIP
    SKIP = kw.get("skip", "0") == "1"
    t0 = time.time()
    build_scene()
    print("BUILT in %.1fs, %d objects" % (time.time() - t0, len(bpy.data.objects)), flush=True)
    shots = all_shots()
    if cmd == "test":
        kind = kw.get("cam", "d")
        res = int(kw.get("res", 480))
        sc = bpy.context.scene
        for T in [float(t) for t in kw.get("T", "60").split(",")]:
            apply_build(T)
            seq_env(T)
            seq_camera(T, kind)
            w, h = (res, int(res * 9 / 16)) if kind == "d" else (int(res * 9 / 16), res)
            if "el" in kw:
                set_sun(float(kw["el"]), float(kw.get("az", SEQ_AZ)))
            sc.view_settings.exposure = float(kw["ev"]) if "ev" in kw else math.log2(
                seq_key(T) / measure(*((160, 90) if w > h else (90, 160))))
            print("EV", T, sc.view_settings.exposure)
            render_to(kw.get("out", os.path.join(OUT, "work", "t%s_%g.png" % (kind, T))), w, h, spp or 32)
    elif cmd == "meter":     # meter d 1,8,16: a few exposure readings per run (see the black-ground note at the top)
        import json
        kind = pos[1]
        part = os.path.join(OUT, "work", "meter_%s.part.json" % kind)
        os.makedirs(os.path.dirname(part), exist_ok=True)
        got = dict((float(k), v) for k, v in json.load(open(part))) if os.path.exists(part) else {}
        for T in parse_frames(pos[2]):
            apply_build(T); seq_env(T); seq_camera(T, kind)
            got[float(T)] = math.log2(seq_key(T) / measure(*((160, 90) if kind == "d" else (90, 160))))
            print("METER", kind, T, round(got[float(T)], 3), flush=True)
        json.dump(sorted(got.items()), open(part, "w"))
        if len(got) >= 15:
            json.dump(sorted(got.items()), open(os.path.join(OUT, "work", "meter_%s.json" % kind), "w"))
    elif cmd == "seq":
        kinds = [pos[1]] if len(pos) > 1 else ["d", "m"]
        frames = parse_frames(pos[2]) if len(pos) > 2 else list(range(1, 61))
        for k in kinds:
            cmd_seq(k, frames, scale, spp or (72 if k == "d" else 72))
    elif cmd in ("reveal", "projects", "services", "stills"):
        ev = None
        for s in shots:
            if cmd in (s["folder"], "stills"):
                e = render_shot(s, scale, spp, ev if s["folder"] == "reveal" else None)
                if s["folder"] == "reveal":
                    ev = e          # identical exposure for the pair
    elif cmd == "shot":
        for s in shots:
            if s["name"] in pos[1:]:
                render_shot(s, scale, spp, float(kw["ev"]) if "ev" in kw else None)
    elif cmd == "all":
        for k in ("d", "m"):
            cmd_seq(k, list(range(1, 61)), scale, spp or 72)
        ev = None
        for s in shots:
            e = render_shot(s, scale, spp, ev if s["folder"] == "reveal" else None)
            if s["folder"] == "reveal":
                ev = e
    print("DONE in %.1fs" % (time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
