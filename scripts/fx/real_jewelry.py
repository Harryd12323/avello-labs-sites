# real_jewelry.py -- the jewelry pictures for /styles/, made from real ring and gem models (see ASSETS.md).
# Hero ring: Antique Diamond Engagement Ring by muratgt (Sketchfab, CC-BY: needs a credit where it is shown).
#
#   B="/opt/homebrew/bin/blender -b --factory-startup --disable-autoexec" ; S=scripts/fx/real_jewelry.py
#   $B -P $S -- hero OUT              # OUT/hero-wide.png 1920x1200 and hero-tall.png 1000x1600 (sapphire)
#   $B -P $S -- flipstill OUT         # OUT/flip-start.png (sapphire) and flip-end.png (ruby): 800x800, see-through
#   $B -P $S -- flip OUT [19-22]      # OUT/flip/f_001.png ... f_120.png: the ring turning once in 3 degree steps, stone changing halfway
#   $B -P $S -- pieces OUT [3,5]      # OUT/pieces/p_01.png ... p_08.png 640x800
# Add scale=0.5 or spp=64 for a quick look.
import bpy, sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import real_common as R
import numpy as np
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
pos = [a for a in argv if "=" not in a]; kw = dict(a.split("=", 1) for a in argv if "=" in a)
cmd, OUT = pos[0], pos[1]
SCALE, SPP = float(kw.get("scale", 1)), int(kw.get("spp", 320))
BK, SK = R.A + "/blenderkit", R.A + "/sketchfab"
STONES = {"diamond": ((1, 1, 1), 2.417), "sapphire": ((0.03, 0.10, 0.75), 1.77), "ruby": ((0.80, 0.02, 0.07), 1.77),
          "emerald": ((0.03, 0.55, 0.20), 1.58)}
FLIP_N = 120             # frames in one full turn of the product flip
GOLD = {"yellow": (1.0, 0.72, 0.30), "rose": (0.95, 0.60, 0.48), "white": (0.86, 0.86, 0.84)}


def stone_mat(kind="diamond", mix=None):
    """A cut-stone material. mix=(other kind, 0..1) blends two stones (the flip's change halfway round)."""
    c, ior = STONES[kind]
    if mix:
        c2, ior2 = STONES[mix[0]]; t = mix[1]
        c = tuple(a + (b - a) * t for a, b in zip(c, c2)); ior = ior + (ior2 - ior) * t
    m = bpy.data.materials.new("stone_" + kind); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*c, 1); b.inputs["Roughness"].default_value = 0.0
    b.inputs["IOR"].default_value = ior; b.inputs["Transmission Weight"].default_value = 1.0
    return m


def antique(stone="sapphire", metal="yellow", mix=None):
    root, objs = R.gltf(f"{SK}/antique_diamond_ring/scene.gltf", "ring")
    sm = stone_mat(stone, mix)
    for o in objs:
        if o.type != "MESH":
            continue
        for i, m in enumerate(o.data.materials):
            if m and "diamond" in m.name.lower():          # the download's stone is a plain web material
                o.data.materials[i] = sm
                for p in o.data.polygons:
                    p.use_smooth = False
            elif m and "gold" in m.name.lower():           # its gold has no color map
                pb = m.node_tree.nodes.get("Principled BSDF")
                if pb:
                    pb.inputs["Base Color"].default_value = (*GOLD[metal], 1); pb.inputs["Metallic"].default_value = 1.0
    return root, objs


def upright(root, objs):
    """Stands a ring up: band in the X-Z plane (its hole facing the camera along Y), stone on top."""
    bpy.context.view_layer.update()
    gold = max((o for o in objs if o.type == "MESH"), key=lambda o: len(o.data.vertices))
    co = np.array([gold.matrix_world @ v.co for v in gold.data.vertices])
    c = co.mean(axis=0)
    w, v = np.linalg.eigh(np.cov((co - c).T))
    axis = Vector(v[:, 0]).normalized()                    # the band's axis: the direction it is thinnest in
    small = [o for o in objs if o.type == "MESH" and o is not gold]
    sc_ = np.array([o.matrix_world @ Vector(b) for o in small for b in o.bound_box]).mean(axis=0) if small else co[co[:, 2].argmax()]
    up = (Vector(sc_) - Vector(c)); up = (up - axis * up.dot(axis)).normalized()       # toward the stone
    side = up.cross(axis).normalized()
    rot = Matrix((side, axis, up)).to_4x4()                # rows: new X, Y, Z
    root.matrix_world = rot @ Matrix.Translation(-Vector(c)) @ root.matrix_world
    bpy.context.view_layer.update()


def velvet():
    return R.plane(14, R.pbr("velour_velvet", tint=(0.012, 0.013, 0.018)), uv_scale=10)


def studio(rot=60, strength=0.5, key=260, h=1.0):
    w = R.world("monochrome_studio_02", strength=strength, rot=rot)
    nt = w.node_tree       # the studio lights the pieces and shows in their reflections, but the camera sees black
    lp = nt.nodes.new("ShaderNodeLightPath"); mix = nt.nodes.new("ShaderNodeMixShader"); dark = nt.nodes.new("ShaderNodeBackground")
    dark.inputs["Color"].default_value = (0.004, 0.004, 0.005, 1)
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs["Fac"]); nt.links.new(nt.nodes["Background"].outputs[0], mix.inputs[1])
    nt.links.new(dark.outputs[0], mix.inputs[2]); nt.links.new(mix.outputs[0], nt.nodes["World Output"].inputs["Surface"])
    R.area((1.6, -1.2, 2.6), (0, 0, h * 0.6), power=key, size=0.35)
    sc = bpy.context.scene
    sc.cycles.max_bounces = 24; sc.cycles.transmission_bounces = 16; sc.cycles.glossy_bounces = 12


def go(name, w, h):
    os.makedirs(os.path.dirname(f"{OUT}/{name}.png"), exist_ok=True)
    R.render(f"{OUT}/{name}.png", int(w * SCALE), int(h * SCALE), samples=SPP)


def turntable(angle, mix):
    """The see-through product-flip frame: the ring upright, turned by `angle`, floating over a soft shadow."""
    sc = R.reset()
    root, objs = antique("sapphire", mix=mix)
    upright(root, objs)
    mn, mx = R.fit(root, objs, height=1.0, at=(0, 0, 0.05))
    piv = bpy.data.objects.new("pivot", None); sc.collection.objects.link(piv)
    root.parent = piv; piv.rotation_euler = (0, 0, math.radians(angle))
    cat = R.plane(12, None); cat.is_shadow_catcher = True
    studio(rot=60, strength=0.6, key=220)
    R.camera((0, -5.2, 1.2), (0, 0, 0.52), lens=125)
    sc.render.film_transparent = True
    sc.render.image_settings.color_mode = "RGBA"


if cmd == "hero":
    for name, (w, h), cam in [("hero-wide", (1920, 1200), ((-0.4, -5.6, 1.5), (-0.62, 0, 0.5), 70)),
                              ("hero-tall", (1000, 1600), ((0.5, -5.2, 2.3), (0.0, 0, 1.25), 60))]:
        R.reset(); root, objs = antique("sapphire")
        mn, mx = R.fit(root, objs, width=1.0); velvet(); studio(h=mx.z)
        R.camera(cam[0], cam[1], lens=cam[2], fstop=6.3)
        go(name, w, h)
elif cmd == "flipstill":
    turntable(0, None); go("flip-start", 800, 800)
    turntable(0, ("ruby", 1.0)); go("flip-end", 800, 800)
elif cmd == "flip":
    frames = range(1, FLIP_N + 1)
    if len(pos) > 2:
        a, b = (pos[2].split("-") + [pos[2]])[:2]; frames = range(int(a), int(b) + 1)
    for i in frames:      # sapphire for frames 1-54, changing over 55-69, ruby for 70-120
        t = min(1.0, max(0.0, (i - 54) / 15.0))
        turntable((i - 1) * 360.0 / FLIP_N, ("ruby", t) if t > 0 else None); go("flip/f_%03d" % i, 800, 800)
elif cmd == "pieces":
    only = [int(v) for v in pos[2].split(",")] if len(pos) > 2 else range(1, 9)
    def bk(name):
        return R.blend(f"{BK}/{name}/{name}.blend", name)
    def gems(names, kinds):
        objs_all = []
        for k, (n, kind) in enumerate(zip(names, kinds)):
            root, objs = bk(n)
            for o in objs:
                if o.type == "MESH":
                    o.data.materials.clear(); o.data.materials.append(stone_mat(kind))
            R.fit(root, objs, width=0.36, at=[(-0.27, -0.12, 0), (0.27, -0.12, 0), (0.0, 0.30, 0)][k])
            objs_all += objs
        return objs_all
    P = {
        1: lambda: antique("diamond"), 2: lambda: antique("sapphire", "white"), 3: lambda: antique("ruby", "rose"),
        4: lambda: bk("diamond_jewellery_ring"), 5: lambda: bk("diamond_ring_deepsea"),
        6: lambda: bk("whitegold_ring_diamonds"),
        7: lambda: (None, gems(["round_brilliant_diamond", "pear_cut_diamond", "asscher_cut_diamond"], ["diamond"] * 3)),
        8: lambda: (None, gems(["pear_cut_diamond", "round_brilliant_diamond", "asscher_cut_diamond"], ["ruby", "sapphire", "emerald"])),
    }
    ROT = {1: 40, 2: 110, 3: 200, 4: 60, 5: 150, 6: 60, 7: 90, 8: 240}
    for i in only:
        R.reset(); root, objs = P[i]()
        if root:
            mn, mx = R.fit(root, objs, width=1.0)
        else:
            mn, mx = R.bbox(objs)
        velvet(); studio(rot=ROT[i], h=mx.z)
        hgt = mx.z
        cx, cy = (mn.x + mx.x) / 2, (mn.y + mx.y) / 2
        R.camera((cx + 0.7, cy - 3.3, 1.5 + hgt * 0.4), (cx, cy, hgt * 0.45), lens=62, fstop=8)
        go("pieces/p_%02d" % i, 640, 800)
