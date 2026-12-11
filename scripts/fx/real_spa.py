# real_spa.py -- the med spa pictures for /styles/med-spa/ (Sorrelwick Skin Studio, an invented name), made from
# real downloaded models (see ASSETS.md): towels, unlabeled bottles, a candle, stones and an orchid on a marble
# shelf against a plaster wall, in soft window light.
#
#   B="/opt/homebrew/bin/blender -b --factory-startup --disable-autoexec" ; S=scripts/fx/real_spa.py
#   $B -P $S -- hero-wide OUT      # OUT/hero-wide.png 1920x1200 (things on the right, calm wall left for the headline)
#   $B -P $S -- hero-tall OUT      # OUT/hero-tall.png 1000x1600 (things low, calm wall above)
#   $B -P $S -- items OUT [1,4]    # OUT/items/p_01.png ... p_06.png 960x1200, one subject each
#   $B -P $S -- flipstill OUT      # OUT/flip-start.png (coral) and flip-end.png (sea green): 800x800, see-through
#   $B -P $S -- flip OUT [19-22]   # OUT/flip/f_001.png ... f_040.png: the serum bottle turning once, glass changing halfway
# Add scale=0.5 or spp=64 for a quick look. One Blender job at a time.
import bpy, sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import real_common as R

argv = sys.argv[sys.argv.index("--") + 1:]
pos = [a for a in argv if "=" not in a]; kw = dict(a.split("=", 1) for a in argv if "=" in a)
cmd, OUT = pos[0], pos[1]
SCALE, SPP = float(kw.get("scale", 1)), int(kw.get("spp", 256))
BK = R.A + "/blenderkit"

# name: (loader, height in meters to scale it to, or None for its own size)
ITEMS = {
    "towels":  (lambda: R.blend(f"{BK}/rolled_towels/rolled_towels.blend", "towels"), None),
    "serum":   (lambda: R.blend(f"{BK}/serum_bottle/serum_bottle.blend", "serum"), 0.105),
    "jar":     (lambda: R.blend(f"{BK}/cosmetics_jar/cosmetics_jar.blend", "jar"), 0.07),
    "pump":    (lambda: R.blend(f"{BK}/glass_pump_bottle/glass_pump_bottle.blend", "pump"), 0.165),
    "candle":  (lambda: R.blend(f"{BK}/candle_glass/candle_glass.blend", "candle"), 0.12),
    "stones":  (lambda: R.blend(f"{BK}/towel_stones_candles/towel_stones_candles.blend", "stones"), None),
    "orchid":  (lambda: R.blend(f"{BK}/orchid_vase/orchid_vase.blend", "orchid"), 0.56),
    "vase":    (lambda: R.polyhaven_model("ceramic_vase_02"), 0.24),
    "bowl":    (lambda: R.polyhaven_model("wooden_bowl_02"), None),
}


def put(name, x, y, rz=0.0, z=0.0):
    load, height = ITEMS[name]
    root, objs = load()
    root.rotation_euler = (0, 0, math.radians(rz))
    mn, mx = R.bbox(objs)
    R.fit(root, objs, height=height or (mx.z - mn.z), at=(x, y, z))
    return root, objs


def room():
    """A pale oak shelf and a sage plaster wall behind it."""
    R.plane(4, R.pbr("white_oak_veneer"), uv_scale=5.0)
    w = R.plane(6, R.pbr("beige_wall_001", tint=(0.74, 1.0, 0.80)), uv_scale=3.0)
    w.rotation_euler = (math.radians(90), 0, 0); w.location = (0, 0.62, 2.0)


def daylight(key=75, fill=0.7, rot=40):
    """Soft light from a tall window on the left, a little warm, with the room filling the shadows."""
    R.world("en_suite", strength=fill, rot=rot)
    R.area((-1.5, -0.5, 1.15), (0.1, 0.1, 0.08), power=key, size=1.3, color=(1.0, 0.98, 0.95))


def shelf(cx=0.0):
    """The hero arrangement, about 0.6 m wide, centered on cx."""
    put("orchid", cx + 0.22, 0.30, 25)
    put("towels", cx + 0.02, 0.14, -14)
    put("pump", cx - 0.24, 0.18, 20)
    put("candle", cx - 0.15, 0.0, 0)
    put("serum", cx + 0.0, -0.03, 0)
    put("jar", cx + 0.15, 0.0, 30)


def go(name, w, h, exposure=0.55):
    R.render(f"{OUT}/{name}.png", int(w * SCALE), int(h * SCALE), samples=SPP, look="AgX - Base Contrast", exposure=exposure)


def glass_tint(objs, t):
    """The flip's change: the bottle's glass and serum go from coral (t=0) to sea green (t=1)."""
    amber, green = (0.92, 0.42, 0.04), (0.25, 0.78, 0.62)
    c = tuple(a + (b - a) * t for a, b in zip(amber, green))
    seen = set()
    for o in objs:
        if o.type != "MESH" or o.name.split(".")[0] not in ("Cube", "Liquid"):
            continue
        for m in o.data.materials:
            if not m or m.name in seen or not m.use_nodes:
                continue
            seen.add(m.name)
            for n in m.node_tree.nodes:
                if n.type == "BSDF_PRINCIPLED" and n.inputs["Transmission Weight"].default_value > 0.3:
                    for l in list(n.inputs["Base Color"].links):
                        m.node_tree.links.remove(l)
                    n.inputs["Base Color"].default_value = (*c, 1)
                elif n.type == "BSDF_GLASS":
                    n.inputs["Color"].default_value = (*c, 1)


def turntable(angle, t):
    """A see-through product-flip frame: the serum bottle turned by `angle`, standing over a soft shadow."""
    sc = R.reset()
    root, objs = put("serum", 0, 0, angle)
    for o in objs:                       # no label, so the glass and the serum show all the way round
        if o.name.startswith("Label"):
            o.hide_render = True
    glass_tint(objs, t)
    cat = R.plane(3, None); cat.is_shadow_catcher = True
    R.world("ferndale_studio_06", strength=0.9, rot=200)
    R.area((-0.5, -0.45, 0.42), (0, 0, 0.05), power=9, size=0.5)
    R.area((0.3, 0.5, 0.16), (0, 0, 0.05), power=14, size=0.35)        # from behind, so the glass glows
    sc.render.film_transparent = True
    sc.cycles.transparent_max_bounces = 16; sc.cycles.transmission_bounces = 12; sc.cycles.max_bounces = 16
    R.camera((0, -0.5, 0.13), (0, 0, 0.048), lens=110)


if cmd == "hero-wide":
    R.reset(); room(); shelf(0.14); daylight()
    R.camera((0.0, -1.5, 0.44), (0.0, 0.1, 0.25), lens=58, fstop=8)
    go("hero-wide", 1920, 1200)
elif cmd == "hero-tall":
    R.reset(); room(); shelf(0.0); daylight()
    R.camera((0.0, -1.15, 0.5), (0.0, 0.1, 0.46), lens=44, fstop=8)
    go("hero-tall", 1000, 1600)
elif cmd == "items":
    only = [int(v) for v in pos[2].split(",")] if len(pos) > 2 else range(1, 7)
    for i in only:
        R.reset(); room(); daylight(key=70)
        if i == 1:      # rolled towels
            put("towels", 0, 0.05, -18); look, dist = (0, 0.05, 0.05), 0.66
        elif i == 2:    # the three bottles
            put("pump", -0.085, 0.07, 15); put("serum", 0.0, -0.02, 0); put("jar", 0.105, 0.03, 30); look, dist = (0.0, 0.02, 0.07), 0.58
        elif i == 3:    # candle and hot stones
            put("candle", 0.05, 0.08, 0); put("stones", -0.1, -0.02, 30); look, dist = (-0.02, 0.02, 0.055), 0.56
        elif i == 4:    # orchid
            put("orchid", 0, 0.1, 20); look, dist = (0, 0.1, 0.3), 1.2
        elif i == 5:    # cream jar with a wooden bowl
            put("jar", 0.05, 0.0, 25); put("bowl", -0.07, 0.09, 0); look, dist = (-0.01, 0.03, 0.04), 0.56
        else:           # a vase and towels: the waiting corner
            put("vase", -0.12, 0.16, 0); put("towels", 0.1, 0.02, 12); put("serum", -0.05, -0.1, 0); look, dist = (0, 0.05, 0.13), 1.05
        R.camera((look[0] - dist * 0.25, look[1] - dist, look[2] + dist * 0.28), look, lens=70, fstop=6.3)
        go("items/p_%02d" % i, 960, 1200)
elif cmd == "flipstill":
    turntable(0, 0); go("flip-start", 800, 800, exposure=0)
    turntable(0, 1); go("flip-end", 800, 800, exposure=0)
elif cmd == "flip":
    a, b = (int(v) for v in pos[2].split("-")) if len(pos) > 2 else (1, 40)
    for i in range(a, b + 1):
        t = min(1.0, max(0.0, (i - 17) / 6))           # the color changes over frames 17 to 23, as the bottle passes side-on
        turntable((i - 1) * 9.0, t); go("flip/f_%03d" % i, 800, 800, exposure=0)
