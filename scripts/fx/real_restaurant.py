# real_restaurant.py -- the restaurant pictures for /styles/restaurant/ (Trattoria Montebrina, an invented name), made
# from real scanned dishes (see ASSETS.md, each CC-BY and credited on the page) on a dark wood table by candlelight.
#
#   B="/opt/homebrew/bin/blender -b --factory-startup --disable-autoexec" ; S=scripts/fx/real_restaurant.py
#   $B -P $S -- hero-wide OUT      # OUT/hero-wide.png 1920x1200 (the table on the right, dark and calm on the left)
#   $B -P $S -- hero-tall OUT      # OUT/hero-tall.png 1000x1600 (the table low, dark above)
#   $B -P $S -- menu OUT [1,4]     # OUT/menu/m_01.png ... m_06.png 1200x900, one dish each
#   $B -P $S -- reveal OUT         # OUT/reveal-before.png (the table laid, waiting) and reveal-after.png (dinner served)
# Add scale=0.5 or spp=64 for a quick look. One Blender job at a time.
import bpy, sys, os, math, glob
from mathutils import Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import real_common as R

argv = sys.argv[sys.argv.index("--") + 1:]
pos = [a for a in argv if "=" not in a]; kw = dict(a.split("=", 1) for a in argv if "=" in a)
cmd, OUT = pos[0], pos[1]
SCALE, SPP = float(kw.get("scale", 1)), int(kw.get("spp", 256))
SK = R.A + "/sketchfab"
skf = lambda n: (lambda: R.gltf(glob.glob(f"{SK}/{n}/*.gltf")[0], n))

# name: (loader, width in meters to scale it to, or None for its own size)
ITEMS = {
    "margherita": (skf("pizza_margherita"), 0.33),
    "prosciutto": (skf("pizza_rigsters"), 0.40),
    "vongole":    (skf("pasta_vongole"), 0.27),
    "melon":      (skf("melon_plate"), 0.25),
    "cannoli":    (skf("cannoli"), 0.13),
    "focaccia":   (skf("focaccia"), 0.27),
    "board":      (lambda: R.polyhaven_model("wooden_cutting_board"), 0.44),
    "plate":      (lambda: R.polyhaven_model("carved_wooden_plate"), None),
    "lemon":      (lambda: R.polyhaven_model("lemon"), None),
    "bowl":       (lambda: R.polyhaven_model("wooden_bowl_01"), 0.2),
}
DISHES = ["margherita", "vongole", "melon", "prosciutto", "focaccia", "cannoli"]


def replate(root, objs, keep=0.55):
    """The pasta scan's own bowl has a notched, scalloped rim. Keep the food and the middle of the bowl, cut the rim
    away, and set what is left into a real white soup plate (BlenderKit "White Soup Dish/Plate", free plan)."""
    import bmesh, numpy as np
    meshes = [o for o in objs if o.type == "MESH"]
    bpy.context.view_layer.update()
    pts = np.array([o.matrix_world @ v.co for o in meshes for v in o.data.vertices])
    c = (np.percentile(pts, 2, axis=0) + np.percentile(pts, 98, axis=0)) / 2
    r = np.linalg.norm(pts[:, :2] - c[:2], axis=1)
    rim = np.percentile(r, 98.5); cut = rim * keep
    edge_z = float(np.median(pts[(r > cut * 0.94) & (r < cut * 1.0), 2]))
    for o in meshes:
        bm = bmesh.new(); bm.from_mesh(o.data); mw = o.matrix_world
        far = [v for v in bm.verts if ((mw @ v.co).xy - Vector(c[:2])).length > cut]
        if far:
            bmesh.ops.delete(bm, geom=far, context="VERTS")
        bm.to_mesh(o.data); bm.free()
    proot, pobjs = R.blend(f"{R.A}/blenderkit/white_soup_plate/white_soup_plate.blend", "plate")
    R.fit(proot, pobjs, width=rim * 2.06, at=(c[0], c[1], 0.0))
    # how high the real plate's surface is where the scan was cut, so the food sits just on it
    dg = bpy.context.evaluated_depsgraph_get(); pm = next(o for o in pobjs if o.type == "MESH"); ev = pm.evaluated_get(dg)
    pv = np.array([ev.matrix_world @ v.co for v in ev.data.vertices]); pr = np.linalg.norm(pv[:, :2] - c[:2], axis=1)
    near = pv[(pr > cut * 0.8) & (pr < cut * 1.1), 2]
    root.location.z += float(near.max()) - edge_z + 0.0008
    return proot


def put(name, x, y, rz=0.0, z=0.0):
    load, width = ITEMS[name]
    root, objs = load()
    root.rotation_euler = (0, 0, math.radians(rz))
    mn, mx = R.bbox(objs)
    R.fit(root, objs, width=width or max(mx.x - mn.x, mx.y - mn.y), at=(x, y, z))
    if name in DISHES:               # scans carry stray points, so sit and center them by where most of the dish is
        import numpy as np
        bpy.context.view_layer.update()
        pts = np.array([o.matrix_world @ v.co for o in objs if o.type == "MESH" for v in o.data.vertices])
        mid = (np.percentile(pts, 2, axis=0) + np.percentile(pts, 98, axis=0)) / 2      # the middle of where the dish really is
        root.location.x += x - mid[0]; root.location.y += y - mid[1]; root.location.z += z - float(np.percentile(pts[:, 2], 1.5))
        bpy.context.view_layer.update()
    if name == "vongole":
        replate(root, objs)
    return root, objs


def one(pack, part, x, y, height, rz=0.0):
    """One object out of a Poly Haven pack (a single bottle, a single candlestick), stood at x, y."""
    root, objs = R.polyhaven_model(pack)
    keep = [o for o in objs if o.name.startswith(part)]
    for o in objs:
        if o.type == "MESH" and o not in keep:
            bpy.data.objects.remove(o)
    root.rotation_euler = (0, 0, math.radians(rz))
    R.fit(root, keep, height=height, at=(x, y, 0))
    return root, keep


def flame(x, y, z):
    """The candlestick model has its own flame, drawn on a small card. Its picture has no see-through channel, so the
    card showed as a black square: here the dark part of the picture is made see-through and the flame set glowing.
    A small warm light is added where it burns."""
    for m in bpy.data.materials:
        if m.name.startswith("brass_candleholders_flame") and m.use_nodes and not m.get("fixed"):
            nt = m.node_tree; b = nt.nodes["Principled BSDF"]; tex = b.inputs["Base Color"].links[0].from_node
            for l in list(b.inputs["Alpha"].links):
                nt.links.remove(l)
            bw = nt.nodes.new("ShaderNodeRGBToBW"); ramp = nt.nodes.new("ShaderNodeMapRange")
            ramp.inputs["From Min"].default_value = 0.04; ramp.inputs["From Max"].default_value = 0.3
            nt.links.new(tex.outputs["Color"], bw.inputs["Color"]); nt.links.new(bw.outputs["Val"], ramp.inputs["Value"])
            nt.links.new(ramp.outputs["Result"], b.inputs["Alpha"])
            b.inputs["Emission Strength"].default_value = 9.0
            m["fixed"] = 1
    l = bpy.data.lights.new("flame", "POINT"); l.energy = 2.2; l.color = (1.0, 0.56, 0.22); l.shadow_soft_size = 0.012
    o = bpy.data.objects.new("flame", l); bpy.context.scene.collection.objects.link(o); o.location = (x, y, z + 0.03)


def table():
    R.plane(9, R.pbr("wood_table_worn", tint=(0.62, 0.5, 0.42)), uv_scale=5.76)


def evening(key=60, room=0.16):
    """A dim warm room: one soft lamp low behind the table on the left, and the room itself barely there."""
    R.world("comfy_cafe", strength=room, rot=200)
    R.area((-0.95, 0.95, 0.75), (0.0, 0.0, 0.0), power=key, size=0.55, color=(1.0, 0.74, 0.5))
    R.area((0.8, -0.8, 0.8), (0, 0, 0), power=key * 0.22, size=1.2, color=(1.0, 0.86, 0.72))


def dressing(cx=0.0, cy=0.0):
    """What is on the table before the food: wine, candles, a bowl of lemons."""
    one("wine_bottles_01", "wine_bottles_01_bordeaux", cx - 0.40, cy + 0.36, 0.30, 30)
    one("brass_goblets", "brass_goblet_01", cx - 0.28, cy + 0.44, 0.15)
    one("brass_goblets", "brass_goblet_02", cx + 0.06, cy + 0.50, 0.15)
    for x, y, h in ((0.36, 0.40, 0.30), (0.47, 0.30, 0.24)):
        _, c = one("brass_candleholders", "brass_candleholder_01", cx + x, cy + y, h)
        mn, mx = R.bbox(c); flame(cx + x, cy + y, mx.z + 0.02)


def dinner(cx=0.0, cy=0.0):
    put("margherita", cx + 0.0, cy + 0.03, 15)
    put("vongole", cx + 0.31, cy - 0.13, 0)
    put("melon", cx - 0.30, cy - 0.12, 30)
    put("board", cx - 0.20, cy + 0.30, 24); put("focaccia", cx - 0.20, cy + 0.30, 20, 0.04)
    put("plate", cx + 0.20, cy + 0.27, 0); put("cannoli", cx + 0.17, cy + 0.27, -30, 0.02); put("cannoli", cx + 0.24, cy + 0.30, 20, 0.02)


def go(name, w, h, exposure=0.3):
    R.render(f"{OUT}/{name}.png", int(w * SCALE), int(h * SCALE), samples=SPP, exposure=exposure)


if cmd == "hero-wide":
    R.reset(); table(); dinner(0.05, 0.0); dressing(0.05, 0.0); evening()
    R.camera((-0.22, -1.9, 1.05), (-0.22, 0.12, 0.03), lens=50, fstop=6.3)
    go("hero-wide", 1920, 1200)
elif cmd == "hero-tall":
    R.reset(); table(); dinner(0.0, 0.0); dressing(0.0, 0.0); evening()
    R.camera((0.0, -1.0, 1.9), (0.0, 0.42, 0.0), lens=40, fstop=6.3)
    go("hero-tall", 1000, 1600)
elif cmd == "menu":
    only = [int(v) for v in pos[2].split(",")] if len(pos) > 2 else range(1, 7)
    for i in only:
        R.reset(); table(); evening(key=44)
        root, objs = put(DISHES[i - 1], 0, 0, 20)
        mn, mx = R.bbox(objs)
        size = max(mx.x - mn.x, mx.y - mn.y)
        R.camera((-size * 0.4, -size * 1.9, size * 1.45), (0, size * 0.03, 0), lens=58, fstop=6.3)
        go("menu/m_%02d" % i, 1200, 900)
elif cmd == "reveal":
    cam = lambda: R.camera((0.02, -1.02, 0.72), (0.02, 0.14, 0.05), lens=40, fstop=8)
    R.reset(); table(); dressing(); evening(key=30)
    cam(); go("reveal-before", 1600, 1200)
    R.reset(); table(); dinner(); dressing(); evening()
    cam(); go("reveal-after", 1600, 1200)
