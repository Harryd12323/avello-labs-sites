"""real_camera.py -- the camera build frames for /styles/ (camera-build page and tile), as a product photo.

A real pro camera model's own parts float in and assemble, then it turns to a three-quarter hero angle, sitting on a dark
studio sweep under large soft boxes (broad highlights, dark gaps between them, a real contact shadow). Nothing made up:
no shutter blades, no flash. The page fades the last frames into the photo.

Camera: "Nikon D6" by The Clipping Path Service, LLC. on Sketchfab (CC-BY 4.0, credited on the page and /styles/). The
maker's names, badges and the red grip stripe are painted out first (clean_dslr_textures.py in ~/design-library-poc, into
textures_clean/); the model's painted lens discs are replaced by curved coated glass and the inside of the lens is blackened.
Model prep and the assembly come from ~/design-library-poc/pipeline/scenes/camera_dslr.py; lighting and story are new.
The model lives in ~/.cache/avello-fx-assets/sketchfab/nikon_d6/ (not in git).

  B="/opt/homebrew/bin/blender -b --factory-startup --disable-autoexec --offline-mode"
  $B --python scripts/fx/real_camera.py -- --t 0.9 --res 1600x900 --samples 160 --out /tmp/cam.png      one still
  $B --python scripts/fx/real_camera.py -- --frames 96 --first 1 --last 4 --res 1600x900 --out DIR       frames 1-4 of 96
  --res 1600x900 desktop, 720x1280 phone. One Blender job at a time (the GolfSnag reels render with Blender too).
"""
import math
import sys
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Euler, Vector

ARGS = dict(t=0.9, res="1600x900", samples=160, out="test.png", frames=0, first=1, last=0, view="", film="120,260,540", spec=0.1)
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
for i in range(0, len(argv) - 1, 2):
    k = argv[i].lstrip("-")
    ARGS[k] = type(ARGS[k])(argv[i + 1]) if k in ARGS else argv[i + 1]
W, H = (int(x) for x in ARGS["res"].split("x"))
PORTRAIT = H > W
ASSETS = Path.home() / ".cache/avello-fx-assets"
MODEL = ASSETS / "sketchfab/nikon_d6/scene.gltf"
CLEAN = ASSETS / "sketchfab/nikon_d6/textures_clean"


def smooth(a, b, x):
    """0 before a, 1 after b, eased in and out between."""
    if x <= a:
        return 0.0
    if x >= b:
        return 1.0
    u = (x - a) / (b - a)
    return u * u * u * (u * (u * 6 - 15) + 10)


def lerp(a, b, u):
    return a + (b - a) * u


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
try:
    prefs.compute_device_type = "METAL"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = d.type == "METAL"
    scene.cycles.device = "GPU"
except TypeError:
    scene.cycles.device = "CPU"
scene.cycles.samples = ARGS["samples"]
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 24
scene.cycles.transmission_bounces = 24
scene.cycles.transparent_max_bounces = 12
scene.cycles.glossy_bounces = 8
scene.render.resolution_x, scene.render.resolution_y = W, H
scene.render.dither_intensity = 1.0
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.view_settings.exposure = float(ARGS.get("exposure", 0.0))

# ---------- light: a dark product studio ----------
# Black cameras are photographed in a dark room between large soft boxes: the boxes give broad, clean highlights along
# the body and glass, the dark gaps between them give the contrast that makes black metal and rubber read. The room
# itself is near black; the only shapes the camera can mirror are the boxes. Each box fades toward its edges like
# diffusion cloth, so its highlights are soft-edged, not hard rectangles.
world = bpy.data.worlds.new("dark room")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.006, 0.006, 0.0065, 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.0
scene.world = world
GLASS_FADE = None


def softbox(name, pos, aim, size, watts, color=(1.0, 0.98, 0.95), feather=0.42):
    sd = bpy.data.lights.new(name, "AREA")
    sd.shape = "RECTANGLE"
    sd.size, sd.size_y = size
    sd.energy = watts
    sd.color = color
    sd.use_nodes = True
    ln = sd.node_tree
    geo = ln.nodes.new("ShaderNodeNewGeometry")
    sep = ln.nodes.new("ShaderNodeSeparateXYZ")
    ln.links.new(geo.outputs["Parametric"], sep.inputs[0])
    fades = []
    for axis in ("X", "Y"):
        tent = ln.nodes.new("ShaderNodeMath"); tent.operation = "PINGPONG"; tent.inputs[1].default_value = 0.5
        ln.links.new(sep.outputs[axis], tent.inputs[0])
        ease = ln.nodes.new("ShaderNodeMapRange"); ease.interpolation_type = "SMOOTHERSTEP"
        ease.inputs["From Min"].default_value = 0.0; ease.inputs["From Max"].default_value = feather
        ln.links.new(tent.outputs[0], ease.inputs["Value"]); fades.append(ease)
    mul = ln.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"
    ln.links.new(fades[0].outputs["Result"], mul.inputs[0]); ln.links.new(fades[1].outputs["Result"], mul.inputs[1])
    ln.links.new(mul.outputs[0], ln.nodes["Emission"].inputs["Strength"])
    so = bpy.data.objects.new(name, sd)
    so.location = pos
    so.rotation_euler = (Vector(aim) - so.location).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(so)
    return so


# The camera faces -Y (toward the viewer). Positions in scene units (the model is worked at 10x real size).
SOFTBOXES = [
    ("overhead", (0.0, 0.2, 6.5), (0, 0, 0), (4.0, 2.6), 1900),             # the big one above: the top plate's long highlight, a soft pool of light under it            # the big one above: the top plate's long highlight, soft shadow
    ("key strip", (-6.5, -5.5, 3.2), (0, -0.6, 0.2), (1.6, 6.0), 1500),       # tall strip front-left: the edge line down the grip and lens
    ("fill strip", (6.8, -4.0, 2.0), (0, -0.6, 0.2), (1.2, 5.0), 520),        # a weaker strip front-right
    ("rim", (3.5, 6.5, 4.0), (0, 0, 0.3), (5.0, 2.2), 1400, (0.95, 0.97, 1.0)),  # behind and right, a hair cool: separates the body from the dark
    ("kicker", (-5.0, 5.0, 1.6), (0, 0, 0.2), (2.0, 3.0), 500),              # behind left, low: picks out the back edge
]
for sb in SOFTBOXES:
    softbox(*sb)
key = None

# ---------- the camera model, split into its own parts ----------
bpy.ops.import_scene.gltf(filepath=str(MODEL), merge_vertices=True)
for img in bpy.data.images:                                                # swap in the textures with markings removed
    src = Path(bpy.path.abspath(img.filepath)).name if img.filepath else ""
    if src and (CLEAN / src).exists():
        if img.packed_file:
            img.unpack(method="REMOVE")                                    # the importer keeps its own copy; drop it
        img.filepath = str(CLEAN / src)
        img.reload()
glass_mat = bpy.data.materials["Lens"]                                     # the model's glass is painted solid; make it
gnt = glass_mat.node_tree                                                  # thin clear glass with a faint green coating
for n in list(gnt.nodes):
    if n.type != "OUTPUT_MATERIAL":
        gnt.nodes.remove(n)
gl = gnt.nodes.new("ShaderNodeBsdfGlossy")
gl.inputs["Roughness"].default_value = 0.0
gl.inputs["Color"].default_value = (0.75, 1.0, 0.8, 1)
tr = gnt.nodes.new("ShaderNodeBsdfTransparent")
tr.inputs["Color"].default_value = (0.93, 0.96, 0.93, 1)
fr = gnt.nodes.new("ShaderNodeFresnel")
fr.inputs["IOR"].default_value = 1.4
gmix = gnt.nodes.new("ShaderNodeMixShader")
gnt.links.new(fr.outputs[0], gmix.inputs[0])
gnt.links.new(tr.outputs[0], gmix.inputs[1])
gnt.links.new(gl.outputs[0], gmix.inputs[2])
gnt.links.new(gmix.outputs[0], next(n for n in gnt.nodes if n.type == "OUTPUT_MATERIAL").inputs["Surface"])

meshes = [o for o in scene.objects if o.type == "MESH"]
bpy.ops.object.select_all(action="DESELECT")
for o in meshes:
    o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
bpy.ops.object.join()
model = bpy.context.view_layer.objects.active
for o in [o for o in scene.objects if o.type != "MESH" and o.type != "LIGHT"]:
    bpy.data.objects.remove(o)                                             # the importer's empty holders

S = 10.0                                    # the model is real size (17 cm wide); work at 10x
AXIS_X, AXIS_Z = 0.019, 0.0835              # the lens axis in the model, so the lens centre becomes x=0, z=0
bpy.ops.object.select_all(action="DESELECT")
model.select_set(True)
bpy.context.view_layer.objects.active = model
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)   # bake the file's own placement first
model.scale = (S, S, S)
model.location = (-AXIS_X * S, 0, -AXIS_Z * S)
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
mat_names = [m.name for m in model.data.materials]

# A real lens is blackened inside. Mark everything behind the front glass (close to the lens axis) and paint it
# matt black, so head-on you look into a dark, deep lens instead of at lit metal steps.
mark = model.data.attributes.new("interior", "FLOAT", "POINT")
for v in model.data.vertices:
    mark.data[v.index].value = 1.0 if (math.hypot(v.co.x, v.co.z) < 0.365 and -1.915 < v.co.y < -0.40) else 0.0
body_mat = bpy.data.materials["Material__35"]
bnt = body_mat.node_tree
bpr = bnt.nodes["Principled BSDF"]
att = bnt.nodes.new("ShaderNodeAttribute")
att.attribute_name = "interior"
for socket, dark in (("Base Color", (0.002, 0.002, 0.002, 1)), ("Metallic", (0, 0, 0, 1)), ("Roughness", (0.95, 0.95, 0.95, 1))):
    src = bpr.inputs[socket].links[0].from_socket
    mx = bnt.nodes.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    mx.inputs["B"].default_value = dark
    bnt.links.new(att.outputs["Fac"], mx.inputs["Factor"])
    bnt.links.new(src, mx.inputs["A"])
    bnt.links.new(mx.outputs["Result"], bpr.inputs[socket])
bpy.ops.mesh.separate(type="LOOSE")
pieces = [o for o in scene.objects if o.type == "MESH"]
bpy.ops.object.select_all(action="DESELECT")
for o in pieces:
    o.select_set(True)
bpy.ops.object.origin_set(type="ORIGIN_GEOMETRY", center="BOUNDS")
bpy.context.view_layer.update()

rig = bpy.data.objects.new("rig", None)
scene.collection.objects.link(rig)
parts = []   # (object, exploded offset in rig space, exploded rotation, stagger 0..1)
LENS_FRONT_Y = -1.84                        # the front of the lens (scene units, lens axis along -Y)
BODY_C = Vector((-0.195, -0.06, 0.02))      # the body's centre


def info(o):
    xs = [v.co for v in o.data.vertices]
    lo = Vector((min(v.x for v in xs), min(v.y for v in xs), min(v.z for v in xs))) + o.location
    hi = Vector((max(v.x for v in xs), max(v.y for v in xs), max(v.z for v in xs))) + o.location
    return lo, hi


# Decide how each piece floats apart from where it sits.
lens_set, big, small = [], [], []
for o in pieces:
    lo, hi = info(o)
    c = (lo + hi) / 2
    rec = dict(o=o, lo=lo, hi=hi, c=c, n=len(o.data.vertices), size=(hi - lo).length)
    if c.y < -0.52 and rec["size"] > 0.25:
        lens_set.append(rec)
    elif rec["size"] < 0.12 or rec["n"] < 40:
        small.append(rec)
    else:
        big.append(rec)
shell = max(big, key=lambda r: r["size"])
lens_set.sort(key=lambda r: -r["c"].y)      # back of the lens first, front ring last
for i, r in enumerate(lens_set):
    n = len(lens_set)
    flat = (r["hi"].y - r["lo"].y) < 0.02                                   # a glass disc
    r["off"] = Vector((0.05 * math.sin(i * 2.1), -(0.25 + 1.9 * (i + 1) / n), 0.05 * math.cos(i * 1.7) + (0.12 if flat else 0)))
    r["rot"] = (12 if flat else 0, 0 if flat else 18 * (i % 2 * 2 - 1), 4)
    r["st"] = 0.10 + 0.60 * (n - 1 - i) / max(1, n - 1)
for r in big:
    lo, hi, c = r["lo"], r["hi"], r["c"]
    rel = c - BODY_C
    if r is shell:                                            # the body shell: it only eases forward into place
        r["off"], r["rot"], r["st"] = Vector((0, 0.30, 0)), (0, 0, 0), 0.0
    elif lo.z > 0.45:                                         # dials, buttons and the shoe on top: up
        r["off"], r["rot"], r["st"] = Vector((rel.x * 0.4, 0.10, 0.45 + 0.3 * abs(math.sin(c.x * 9)))), (0, 0, 30 * math.sin(c.x * 7)), 0.25 + 0.2 * abs(math.sin(c.x * 5))
    elif lo.y > 0.22:                                         # the screen, eyepiece and buttons on the back: back
        r["off"], r["rot"], r["st"] = Vector((rel.x * 0.25, 0.65 + 0.3 * abs(math.sin(c.z * 6 + c.x * 4)), rel.z * 0.25)), (0, 0, 0), 0.1 + 0.25 * abs(math.sin(c.x * 3 + c.z * 5))
    elif abs(rel.x) > 0.55:                                   # doors, lugs and the grip-side controls: out to the sides
        r["off"], r["rot"], r["st"] = Vector((math.copysign(0.5, rel.x), 0.05, rel.z * 0.3)), (0, math.copysign(25, rel.x), 0), 0.3 + 0.15 * abs(math.sin(c.z * 6))
    elif hi.z < -0.55:                                        # base fittings: forward (the camera stands on the floor, so not down)
        r["off"], r["rot"], r["st"] = Vector((0.1, -0.55, 0.05)), (0, 0, 20), 0.35
    else:                                                     # buttons and switches on the front: forward and out
        r["off"], r["rot"], r["st"] = Vector((rel.x * 0.6, -0.45 - 0.2 * abs(math.sin(c.z * 11)), rel.z * 0.5)), (0, 0, 25 * math.sin(c.x * 13)), 0.35 + 0.1 * abs(math.sin(c.x * 3))


# ---------- real glass: the model's front lens elements are flat painted discs; swap them for curved glass ----------
def coated_glass(name, film_nm, ior):
    """Clear optical glass with a multi-coating: the thin film tints the reflections (green to purple), not the glass."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    g = m.node_tree.nodes["Principled BSDF"]
    g.inputs["Base Color"].default_value = (1, 1, 1, 1)
    g.inputs["Roughness"].default_value = 0.0
    g.inputs["Transmission Weight"].default_value = 1.0
    g.inputs["IOR"].default_value = ior
    g.inputs["Thin Film Thickness"].default_value = film_nm
    g.inputs["Thin Film IOR"].default_value = 1.38
    g.inputs["Specular IOR Level"].default_value = float(ARGS["spec"])     # coated glass reflects little: keeps the tint subtle
    return m


def glass_element(name, radius, sag_front, edge, sag_back, mat, seg=128, rings=28):
    """A solid lens element, optical axis along Y, front (toward -Y) bulging out by sag_front, back by sag_back
    (negative = hollowed, a meniscus), edge thickness `edge`. Centred on its own middle."""
    V, F = [], []
    half = (sag_front + edge + max(0.0, sag_back)) / 2
    for side, sag, y_edge in ((-1, sag_front, sag_front), (1, sag_back, sag_front + edge)):
        for i in range(rings + 1):
            rho = radius * i / rings
            bulge = sag * (1 - (rho / radius) ** 2)                 # 0 at the edge, sag at the centre
            y = y_edge + side * bulge - half
            if i == 0:
                V.append((0, y, 0))
            else:
                for k in range(seg):
                    a = 2 * math.pi * k / seg
                    V.append((rho * math.cos(a), y, rho * math.sin(a)))
    per = 1 + rings * seg
    for base in (0, per):
        for k in range(seg):
            F.append([base, base + 1 + k, base + 1 + (k + 1) % seg])
        for i in range(1, rings):
            a, b = base + 1 + (i - 1) * seg, base + 1 + i * seg
            for k in range(seg):
                F.append([a + k, b + k, b + (k + 1) % seg, a + (k + 1) % seg])
    a, b = 1 + (rings - 1) * seg, per + 1 + (rings - 1) * seg       # the ground edge joining front and back
    for k in range(seg):
        F.append([a + k, b + k, b + (k + 1) % seg, a + (k + 1) % seg])
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(V, [], F)
    o = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(o)
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.shade_auto_smooth(angle=math.radians(50))
    mesh.materials.append(mat)
    return o


# (bulge of the front face, edge thickness, bulge of the back face, coating thickness in nm, glass index), front to back
ELEMENTS = [(0.075, 0.030, -0.030, 540.0, 1.52), (0.040, 0.050, 0.035, 410.0, 1.62), (0.014, 0.022, 0.014, 480.0, 1.58)]
discs = sorted([r for r in lens_set if (r["hi"].y - r["lo"].y) < 0.03 and r["c"].y < -1.3], key=lambda r: r["c"].y)
FILMS = [float(x) for x in str(ARGS["film"]).split(",")]
for n_el, ((sf, edge, sb, film, ior), r) in enumerate(zip(ELEMENTS, discs)):
    film = FILMS[n_el]
    radius = max(r["hi"].x - r["lo"].x, r["hi"].z - r["lo"].z) / 2
    el = glass_element(f"glass {film:.0f}", radius * 0.995, sf, edge, sb, coated_glass(f"coated glass {film:.0f}", film, ior))
    el.location = (r["c"].x, r["c"].y + (edge + max(0.0, sb) - sf) / 2 * 0.3, r["c"].z)
    bpy.data.objects.remove(r["o"])
    r["o"] = el
    print("GLASS element r=%.3f at y=%.3f" % (radius, el.location.y))

for r in small:                                               # screws, pins and labels travel with the nearest larger piece
    host = min(big + lens_set, key=lambda b: (b["c"] - r["c"]).length - b["size"] * 0.25)
    r["off"], r["rot"], r["st"] = host["off"], host["rot"], host["st"]
for r in lens_set + big + small:
    o = r["o"]
    o.parent = rig
    o["home"] = list(o.location)
    parts.append((o, Vector(r["off"]), Euler([math.radians(a) for a in r["rot"]]), r["st"]))
print("PIECES", len(pieces), "lens", len(lens_set), "big", len(big), "small", len(small))
for r in lens_set:
    print("LENS piece n=%d y %.2f..%.2f r<=%.2f" % (r["n"], r["lo"].y, r["hi"].y, max(abs(r["lo"].x), abs(r["hi"].x))))

# ---------- the floor: a dark seamless studio sweep the camera stands on ----------
bpy.context.view_layer.update()
# the bottom of the assembled camera: the lowest real points (a percentile, so one stray vertex doesn't decide it)
_zs = sorted((o.matrix_world @ v.co).z for o, *_ in parts for v in o.data.vertices)
FLOOR_Z = _zs[int(len(_zs) * 0.0005)]
print("FLOOR_Z %.3f (absolute lowest %.3f)" % (FLOOR_Z, _zs[0]))
sweep_mat = bpy.data.materials.new("sweep")
sweep_mat.use_nodes = True
sp = sweep_mat.node_tree.nodes["Principled BSDF"]
sp.inputs["Base Color"].default_value = (0.02, 0.02, 0.021, 1)             # charcoal paper, a little sheen: dark, but the shadow still reads
sp.inputs["Roughness"].default_value = 0.75
sp.inputs["Specular IOR Level"].default_value = 0.12          # matte, so the side boxes don't show as bright patches on it
V, F, R, N = [], [], 3.0, 24                                                 # flat floor in front, curving up into a wall behind
for i in range(N + 1):
    a = math.pi / 2 * i / N
    y, z = 2.0 + R * math.sin(a), FLOOR_Z + R * (1 - math.cos(a))
    V += [(-60, y, z), (60, y, z)]
V = [(-60, -60, FLOOR_Z), (60, -60, FLOOR_Z)] + V + [(-60, 2.0 + R, FLOOR_Z + 60), (60, 2.0 + R, FLOOR_Z + 60)]
for i in range(len(V) // 2 - 1):
    F.append([2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2])
sm = bpy.data.meshes.new("sweep"); sm.from_pydata(V, [], F); sm.materials.append(sweep_mat)
for f in sm.polygons:
    f.use_smooth = True
sweep_obj = bpy.data.objects.new("sweep", sm); scene.collection.objects.link(sweep_obj)
extras = []

cam_data = bpy.data.cameras.new("cam")
cam_data.lens = 70
cam_data.dof.use_dof = True
cam_data.sensor_fit = "VERTICAL" if PORTRAIT else "HORIZONTAL"
cam_data.clip_end = 2000
cam = bpy.data.objects.new("cam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam

# The story, in parts of the scroll (0..1). Change the numbers here to retime it (the page's CONFIG follows them).
T_FACE = (0.35, 0.72)      # the camera turns round to its hero angle
T_PUSH = (0.56, 0.85)      # a gentle move closer
YAW_END = -24              # the hero angle: three-quarter, lens toward the viewer's left
# How much of the picture the camera may fill, as (left-right, top-bottom) parts of the frame. Phones crop the
# sides of the tall picture (a 9:16 picture on a 9:20 screen shows the middle 80%), so the phone set stays narrower.
FILL_START = (0.66, 0.70) if PORTRAIT else (0.78, 0.70)     # the parts floating apart (0.66: safe on tall 9:21 phones)
YAW_START = -30 if PORTRAIT else -55                         # a phone sees it more end-on, so the row of parts is narrower and can sit closer
FILL_MID = (0.50, 0.50) if PORTRAIT else (0.44, 0.56)       # the assembled camera, before the move closer
FILL_END = (0.64, 0.50) if PORTRAIT else (0.50, 0.78)       # the last frames (phones crop the sides of the tall picture)


def corners():
    pts = []
    for o, *_ in parts:
        if o in extras:
            continue
        for c in o.bound_box:
            pts.append(o.matrix_world @ Vector(c))
    return pts


def frame_view(t, f, p):
    """Aim at the middle of everything and stand just far enough back that it fits the allowed part of the frame."""
    bpy.context.view_layer.update()
    pts = corners()
    lo = Vector((min(v.x for v in pts), min(v.y for v in pts), min(v.z for v in pts)))
    hi = Vector((max(v.x for v in pts), max(v.y for v in pts), max(v.z for v in pts)))
    look = (lo + hi) / 2
    direction = Vector((0.0, -1.0, lerp(0.30, 0.16, f))).normalized()        # from a little above, as a product shot is
    a = smooth(0.05, 0.55, t)
    fx, fy = (lerp(lerp(s0, m, a), e, p) for s0, m, e in zip(FILL_START, FILL_MID, FILL_END))
    near, far = 1.5, 400.0
    for _ in range(26):                                                       # find the closest distance where it fits
        dist = (near + far) / 2
        cam.location = look + direction * dist
        cam.rotation_euler = (look - cam.location).to_track_quat("-Z", "Y").to_euler()
        bpy.context.view_layer.update()
        uv = [world_to_camera_view(scene, cam, v) for v in pts]
        fits = all(u.z > 0 and abs(u.x - 0.5) <= fx / 2 and abs(u.y - 0.5) <= fy / 2 for u in uv)
        near, far = (near, dist) if fits else (dist, far)
    cam.location = look + direction * far
    cam.rotation_euler = (look - cam.location).to_track_quat("-Z", "Y").to_euler()
    return look


def pose(t):
    """Everything for scroll position t (0..1)."""
    for obj, off, rot, st in parts:                               # 1) assemble, each piece on its own staggered curve
        a = smooth(0.02 + 0.25 * st, 0.30 + 0.25 * st, t)
        home = Vector(obj["home"])
        drift = Vector((0, 0, 0.03 * math.sin(6.0 * t + st * 9))) * (1 - a)
        obj.location = home + off * (1 - a) + drift
        obj.rotation_euler = Euler((rot.x * (1 - a), rot.y * (1 - a), rot.z * (1 - a)))
    f = smooth(*T_FACE, t)                                        # 2) a slow pan to face you
    rig.rotation_euler = Euler((0, 0, math.radians(lerp(YAW_START, YAW_END, f) + 3 * math.sin(3 * t) * (1 - f))))
    p = smooth(*T_PUSH, t)                                        # 3) the view eases in, always fitted to the frame
    cam_data.lens = 135                                           # a long lens from far back: true proportions, no bulging
    frame_view(t, f, p)
    lens_front = rig.matrix_world @ Vector((0, LENS_FRONT_Y, 0))
    focus = (rig.matrix_world @ Vector((0, -0.6, 0.0))).lerp(lens_front, p)
    cam_data.dof.focus_distance = max(0.2, (cam.location - focus).length)
    cam_data.dof.aperture_fstop = lerp(22.0, 16.0, p)
    if ARGS["view"]:                                              # checking views: not part of the story
        target = lens_front if ARGS["view"] == "lens" else rig.matrix_world @ Vector((0, -1.15, 0))
        cam.location = target + (Vector((0.25, -8.0, 0.18)) if ARGS["view"] == "lens" else Vector((7.0, -1.0, 1.4)))
        cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
        cam_data.sensor_fit = "HORIZONTAL"
        cam_data.dof.focus_distance = (cam.location - target).length
    bpy.context.view_layer.update()
    uv = world_to_camera_view(scene, cam, lens_front)
    print(f"POSE t={t:.3f} lens centre in picture: x={uv.x:.3f} y from top={1 - uv.y:.3f} distance={(cam.location - lens_front).length:.2f}")


def render_to(path):
    scene.render.filepath = str(Path(path).resolve())
    scene.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(write_still=True)


if ARGS["frames"]:
    out = Path(ARGS["out"])
    out.mkdir(parents=True, exist_ok=True)
    N = ARGS["frames"]
    for i in range(ARGS["first"], (ARGS["last"] or N) + 1):
        target = out / f"frame_{i:03d}.png"
        if target.exists():          # resumable: a stopped render picks up where it left off
            continue
        pose((i - 1) / (N - 1))
        render_to(target)
else:
    pose(ARGS["t"])
    render_to(ARGS["out"])
