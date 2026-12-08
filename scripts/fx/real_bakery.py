# real_bakery.py -- the bakery pictures for /styles/, made from real scanned models (see ASSETS.md):
# pastries, cakes and bread on a real wood table, lit by a room with a window plus a low warm "morning sun".
#
#   B="/opt/homebrew/bin/blender -b --factory-startup --disable-autoexec" ; S=scripts/fx/real_bakery.py
#   $B -P $S -- hero-wide OUT      # OUT/hero-wide.png 1920x1200 (pastries right, calm left for the headline)
#   $B -P $S -- hero-tall OUT      # OUT/hero-tall.png 1000x1600 (pastries low, calm top)
#   $B -P $S -- menu OUT [1,4]     # OUT/m_01.png ... m_06.png 1200x900, one item each (optionally only some)
#   $B -P $S -- reveal OUT         # OUT/reveal-before.png (empty board, before sunrise) and reveal-after.png
#                                  # (the morning spread): same camera, 1600x1200
# Add scale=0.5 or spp=64 for a quick look.
import bpy, sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import real_common as R

argv = sys.argv[sys.argv.index("--") + 1:]
pos = [a for a in argv if "=" not in a]; kw = dict(a.split("=", 1) for a in argv if "=" in a)
cmd, OUT = pos[0], pos[1]
SCALE, SPP = float(kw.get("scale", 1)), int(kw.get("spp", 224))
SK = R.A + "/sketchfab"

# name: (how to load it, width in meters to scale it to, or None for its own size)
ITEMS = {
    "croissant":       (lambda: R.polyhaven_model("croissant"), None),
    "almond":          (lambda: R.gltf(f"{SK}/almond_croissant_scan/scene.gltf", "almond"), 0.19),
    "cream_horn":      (lambda: R.gltf(f"{SK}/cream_horn_scan/scene.gltf", "cream_horn"), 0.15),
    "loaf":            (lambda: R.gltf(f"{SK}/homemade_bread_rawscan/scene.gltf", "loaf"), 0.25),
    "carrot_cake":     (lambda: R.polyhaven_model("carrot_cake"), None),
    "strawberry_cake": (lambda: R.polyhaven_model("strawberry_chocolate_cake"), None),
}
MENU = ["croissant", "almond", "cream_horn", "loaf", "carrot_cake", "strawberry_cake"]


def put(name, x, y, rz=0.0, z=0.0):
    load, width = ITEMS[name]
    root, objs = load()
    if name == "almond":            # the scan comes with the flat plate it was photographed on
        objs = [o for o in objs if o.type != "MESH" or o.name != "Object_3"]
        for o in bpy.data.objects:
            if o.name == "Object_3":
                o.hide_render = True
    root.rotation_euler = (0, 0, math.radians(rz))
    mn, mx = R.bbox(objs)
    R.fit(root, objs, width=width or max(mx.x - mn.x, mx.y - mn.y), at=(x, y, z))     # centered on x, y
    if name == "almond":
        root.location.z -= 0.012    # its ragged scanned underside sits just below the table top
    return root, objs


def table():
    R.plane(5, R.pbr("wood_table_worn"), uv_scale=3.6)


def board(x=0.0, y=0.0, rz=6):
    b, _ = R.polyhaven_model("wooden_cutting_board")
    b.location = (x, y, 0); b.rotation_euler = (0, 0, math.radians(rz))
    return 0.041            # its top


def morning(key=150, room=0.6):
    R.world("lythwood_room", strength=room, rot=120)
    R.area((-1.25, 1.0, 0.62), (0, 0.05, 0.05), power=key, size=0.55, color=(1.0, 0.78, 0.55))


def spread(cx=0.0, cy=0.0, sides=True, cake_y=0.36):
    """The morning spread: croissants and an almond croissant on the board, a loaf and two cakes behind."""
    top = board(cx, cy)
    put("croissant", cx - 0.108, cy + 0.03, 14, top)
    put("croissant", cx + 0.110, cy - 0.03, -12, top)
    if sides:
        put("almond", cx + 0.37, cy + 0.0, 20)
        put("cream_horn", cx - 0.35, cy + 0.0, 55)
    put("carrot_cake", cx - 0.22, cy + 0.34)
    put("strawberry_cake", cx + 0.20, cy + cake_y, 35)
    put("loaf", cx - 0.02, cy + 0.66, 20)


def go(name, w, h, exposure=0.0):
    R.render(f"{OUT}/{name}.png", int(w * SCALE), int(h * SCALE), samples=SPP, exposure=exposure)


if cmd == "hero-wide":
    R.reset(); table(); spread(0.12, 0.0, sides=False, cake_y=0.47); morning()      # cake set back and camera raised so the croissant clears it
    R.camera((-0.08, -1.5, 0.74), (-0.08, 0.14, 0.02), lens=50, fstop=5.6)   # everything sits in the right half
    go("hero-wide", 1920, 1200)
elif cmd == "hero-tall":
    R.reset(); table(); spread(0.0, 0.0, sides=False); morning()
    R.camera((-0.22, -1.25, 0.66), (0.02, 0.16, 0.42), lens=42, fstop=4.5)   # table and pastries in the lower half
    go("hero-tall", 1000, 1600)
elif cmd == "menu":
    only = [int(v) for v in pos[2].split(",")] if len(pos) > 2 else range(1, 7)
    for i in only:
        R.reset(); table(); morning(key=120)
        name = MENU[i - 1]
        root, objs = put(name, 0, 0, 20 if name != "cream_horn" else 25)
        mn, mx = R.bbox(objs)
        size = max(mx.x - mn.x, mx.y - mn.y, (mx.z - mn.z) * 1.4)
        R.camera((-size * 0.9, -size * 2.3, size * 1.25), (0, 0, (mx.z - mn.z) * 0.4 + size * 0.12), lens=58, fstop=6.3)
        go("m_%02d" % i, 1200, 900)
elif cmd == "reveal":
    cam = lambda: R.camera((-0.12, -0.80, 0.86), (0.02, 0.14, 0.02), lens=40, fstop=8)
    R.reset(); table(); board(0.0, 0.0)          # before sunrise: the bare board, cool and dim, no sun yet
    R.world("lythwood_room", strength=0.04, rot=120)
    R.area((0.2, 0.3, 1.6), (0, 0.1, 0), power=110, size=1.6, color=(0.16, 0.36, 1.0))
    cam(); go("reveal-before", 1600, 1200)
    R.reset(); table(); spread(0.0, 0.0); morning()
    cam(); go("reveal-after", 1600, 1200)
