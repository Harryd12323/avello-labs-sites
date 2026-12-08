# real_garden.py -- the landscaper pictures for /styles/landscaper/ (Mosswicket Gardens, an invented name), made from
# Poly Haven's scanned plants, trees, furniture, textures and sky (all CC0, see ASSETS.md): one back yard, shown bare
# and then built: patio laid, beds mulched, shrubs and flowers planted, turf rolled out, furniture set.
#
#   B="/opt/homebrew/bin/blender -b --factory-startup --disable-autoexec" ; S=scripts/fx/real_garden.py
#   $B -P $S -- reveal OUT            # OUT/reveal-before.png (bare yard) and reveal-after.png (finished): 1600x1200
#   $B -P $S -- views OUT [1,4]       # OUT/views/p_01.png ... p_06.png 960x1200: corners of the finished garden
#   $B -P $S -- seq OUT d 1-12        # OUT/seq/d_001.png ... (1280x720, or m: 720x1280): the yard being built, 48 frames
# Add scale=0.5 or spp=64 for a quick look. Few frames per Blender run; one Blender job at a time.
import bpy, sys, os, math, random
from mathutils import Matrix
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import real_common as R

argv = sys.argv[sys.argv.index("--") + 1:]
pos = [a for a in argv if "=" not in a]; kw = dict(a.split("=", 1) for a in argv if "=" in a)
cmd, OUT = pos[0], pos[1]
SCALE, SPP = float(kw.get("scale", 1)), int(kw.get("spp", 160))
FRAMES = 48
PATIO = (0.6, 4.8, 0.0, 3.4)        # x0, x1, y0, y1
BED_Y = (5.0, 6.9)                  # the planting bed runs along the back wall
WALL_Y = 7.0


def ramp(t, a, b):
    return min(1.0, max(0.0, (t - a) / (b - a)))


def sources(model, keep=("",), drop=()):
    """The separate plants in a Poly Haven pack, each with a matrix that stands it on the origin."""
    root, objs = R.polyhaven_model(model)
    out = []
    for o in sorted(objs, key=lambda o: o.name):
        if o.type == "MESH" and any(k in o.name for k in keep) and not any(k in o.name for k in drop):
            mn, mx = R.bbox([o])
            out.append((o, Matrix.Translation((-(mn.x + mx.x) / 2, -(mn.y + mx.y) / 2, -mn.z)) @ o.matrix_world.copy()))
    for o in objs:
        o.hide_render = True
    return out


def place(src, x, y, s=1.0, rz=0.0, z=0.0):
    o, base = src
    c = bpy.data.objects.new(o.name + "_copy", o.data); bpy.context.scene.collection.objects.link(c)
    c.matrix_world = Matrix.Translation((x, y, z)) @ Matrix.Rotation(rz, 4, "Z") @ Matrix.Diagonal((s, s, s, 1.0)) @ base
    return c


def rect(x0, x1, y0, y1, mat, z=0.0, per_m=1.0):
    """A flat rectangle whose texture is laid out in meters, so it doesn't stretch when the rectangle grows."""
    if x1 - x0 < 0.01 or y1 - y0 < 0.01:
        return None
    bpy.ops.mesh.primitive_plane_add(size=1, location=((x0 + x1) / 2, (y0 + y1) / 2, z))
    o = bpy.context.object; o.scale = (x1 - x0, y1 - y0, 1)
    for l, loop in zip(o.data.uv_layers.active.data, o.data.loops):
        v = o.data.vertices[loop.vertex_index].co
        l.uv = ((x0 + (v.x + 0.5) * (x1 - x0)) * per_m, (y0 + (v.y + 0.5) * (y1 - y0)) * per_m)
    o.data.materials.append(mat)
    return o


def yard(t):
    """The yard at stage t: 0 is bare, 1 is finished."""
    rnd = random.Random(11)
    sc = R.reset()
    # ---- always there: the ground, the brick wall, the neighbors' trees, the sky
    R.plane(120, R.pbr("brown_mud_dry"), uv_scale=40)
    wall = rect(-14, 14, 0, 1.9, R.pbr("red_brick_03"), per_m=0.5)
    wall.rotation_euler = (math.radians(90), 0, 0); wall.location = (0, WALL_Y, 0.95)
    tree = sources("tree_small_02")[0]
    for x, y, s, r in ((-4.6, 9.4, 1.25, 0.4), (0.8, 10.2, 1.45, 2.1), (5.6, 9.2, 1.2, 4.0), (-9.5, 10.5, 1.4, 1.0), (10.5, 10.0, 1.35, 5.2)):
        place(tree, x, y, s, r)
    R.world("greenwich_park_02", strength=1.0, rot=150, res="4k")
    sun = bpy.data.lights.new("sun", "SUN"); sun.energy = 3.2; sun.angle = math.radians(2.5); sun.color = (1.0, 0.93, 0.82)
    so = bpy.data.objects.new("sun", sun); sc.collection.objects.link(so)
    so.rotation_euler = (math.radians(52), 0, math.radians(-38))
    sc.cycles.transparent_max_bounces = 24

    # ---- bare yard: weeds, until the ground is cleared
    if t < 0.06:
        weeds = sources("weed_plant_02") + sources("dandelion_01") + sources("grass_medium_02")
        for _ in range(520):
            x, y = rnd.uniform(-9, 9), rnd.uniform(-3, 6.8)
            place(weeds[rnd.randrange(len(weeds))], x, y, rnd.uniform(0.7, 1.5), rnd.uniform(0, 6.28))

    # ---- patio: pavers laid row by row from the back
    p = ramp(t, 0.08, 0.28)
    if p > 0:
        x0, x1, y0, y1 = PATIO
        rect(x0, x1, y1 - (y1 - y0) * p, y1, R.pbr("concrete_pavers"), z=0.035, per_m=0.6)

    # ---- bed: mulch spread along the wall from the left
    b = ramp(t, 0.28, 0.40)
    if b > 0:
        rect(-9, -9 + 18 * b, BED_Y[0], BED_Y[1], R.pbr("brown_mud_leaves_01", tint=(0.55, 0.42, 0.34)), z=0.03, per_m=0.7)

    # ---- shrubs, then flowers, planted left to right
    shrubs = [(-7.6, 6.2, 0.36), (-5.6, 6.3, 0.42), (-3.7, 6.2, 0.34), (-1.8, 6.3, 0.40), (0.1, 6.2, 0.36), (2.0, 6.3, 0.42), (3.9, 6.2, 0.35), (5.8, 6.3, 0.40), (7.7, 6.2, 0.37)]
    n = round(len(shrubs) * ramp(t, 0.40, 0.56))
    if n:                            # small ornamental trees along the wall, with broad-leaved plants between them
        leafy = sources("calathea_orbifolia_01", ("_a", "_b", "_c"))
        for k, (x, y, s) in enumerate(shrubs[:n]):
            place(tree, x, y, s, rnd.uniform(0, 6.28))
            for j in range(5):
                place(leafy[(k + j) % len(leafy)], x + 0.3 + 0.34 * j + rnd.uniform(-0.08, 0.08), y - 0.3 + rnd.uniform(-0.35, 0.3), rnd.uniform(1.2, 1.9), rnd.uniform(0, 6.28), 0.03)
    spots = [(-8.6 + 0.135 * k + rnd.uniform(-0.06, 0.06), BED_Y[0] + 0.35 + rnd.uniform(-0.2, 0.55), rnd.uniform(1.6, 2.4), rnd.uniform(0, 6.28), rnd.randrange(100)) for k in range(130)]
    n = round(len(spots) * ramp(t, 0.56, 0.68))
    if n:
        kinds = sources("flower_gazania", ("_e_", "_f_", "_g_", "_h_")) + sources("flower_ursinia", ("_a_", "_b_", "_c_")) + sources("periwinkle_plant", ("_01_", "_02_", "_03_"))
        for x, y, s, r, k in spots[:n]:
            place(kinds[k % len(kinds)], x, y, s, r, 0.03)

    # ---- turf, rolled out from the wall toward the camera
    g = ramp(t, 0.62, 0.86)
    if g > 0:
        front = BED_Y[0] - (BED_Y[0] + 5.0) * g
        px0, px1, py0, py1 = PATIO
        base = R.pbr("grass_ground", tint=(0.40, 0.60, 0.25))
        for x0, x1, y0, y1 in ((-14, px0, front, BED_Y[0]), (px1, 14, front, BED_Y[0]), (px0, px1, max(front, py1), BED_Y[0]), (px0, px1, front, min(py0, BED_Y[0]))):
            rect(x0, x1, y0, y1, base, z=0.02, per_m=0.5)
        blades = sources("grass_medium_01", ("large", "mid"))
        gm = blades[0][0].data.materials[0]; nt = gm.node_tree; bsdf = nt.nodes["Principled BSDF"]      # a fresher, mown-lawn green
        link = bsdf.inputs["Base Color"].links[0]; src = link.from_socket; nt.links.remove(link)
        gam = nt.nodes.new("ShaderNodeGamma"); gam.inputs["Gamma"].default_value = 0.5
        nt.links.new(src, gam.inputs["Color"]); nt.links.new(gam.outputs["Color"], bsdf.inputs["Base Color"])
        for _ in range(32000):
            x, y = rnd.uniform(-10, 10), rnd.uniform(-5.0, BED_Y[0])
            s, r, k = rnd.uniform(0.55, 0.95), rnd.uniform(0, 6.28), rnd.randrange(len(blades))
            if y < front or (px0 - 0.03 < x < px1 + 0.03 and py0 - 0.03 < y < py1 + 0.03) or y < -3.8:
                continue
            place(blades[k], x, y, s, r, 0.02)

    # ---- the finishing pieces, one at a time
    f = ramp(t, 0.86, 0.97)
    extras = [("outdoor_table_chair_set_01", 2.7, 1.8, 0.6, None), ("potted_plant_01", 4.3, 3.0, 0.0, 1.25), ("potted_plant_02", 1.05, 3.0, 1.0, 0.8),
              ("painted_wooden_bench", -3.4, 5.0, 0.0, None), ("planter_box_01", 2.7, 3.15, 0.0, None), ("watering_can_metal_01", 1.1, 0.75, 0.8, None),
              ("boulder_01", -6.2, 4.9, 0.5, 0.55)]
    for name, x, y, rz, h in extras[:round(len(extras) * f)]:
        root, objs = R.polyhaven_model(name)
        root.rotation_euler = (0, 0, rz)
        mn, mx = R.bbox(objs)
        R.fit(root, objs, height=h or (mx.z - mn.z), at=(x, y, 0.035 if PATIO[0] < x < PATIO[1] and y < PATIO[3] else 0.0))
    if f >= 1:                       # flowers in the planter box
        kinds = sources("periwinkle_plant", ("_01_", "_02_", "_04_"))
        for k in range(5):
            place(kinds[k % len(kinds)], 2.36 + 0.17 * k, 3.15, 0.8, k * 1.3, 0.36)


def go(name, w, h, exposure=0.0):
    R.render(f"{OUT}/{name}.png", int(w * SCALE), int(h * SCALE), samples=SPP, exposure=exposure)


WIDE = lambda: R.camera((-1.6, -4.6, 1.85), (0.9, 4.2, 0.7), lens=30)

if cmd == "reveal":
    for name, t in (("reveal-before", 0.0), ("reveal-after", 1.0)):
        if len(pos) > 2 and pos[2] not in name:
            continue
        yard(t); WIDE(); go(name, 1600, 1200)
elif cmd == "views":
    cams = [((0.2, -2.6, 1.5), (2.8, 2.6, 0.6), 38), ((-5.5, 1.5, 1.3), (-3.4, 5.6, 0.6), 40), ((4.1, 0.5, 1.15), (4.3, 3.1, 0.6), 45),
            ((-1.0, 3.0, 0.9), (1.2, 6.1, 0.45), 55), ((5.8, -1.5, 1.7), (1.5, 4.5, 0.6), 32), ((0.0, -0.25, 0.75), (1.1, 0.75, 0.1), 50)]
    only = [int(v) for v in pos[2].split(",")] if len(pos) > 2 else range(1, 7)
    for i in only:
        loc, tgt, lens = cams[i - 1]
        yard(1.0); R.camera(loc, tgt, lens=lens, fstop=5.6); go("views/p_%02d" % i, 960, 1200)
elif cmd == "seq":
    kind = pos[2]; a, b = (int(v) for v in pos[3].split("-"))
    for i in range(a, b + 1):
        yard((i - 1) / (FRAMES - 1))
        if kind == "d":
            WIDE(); go("seq/d_%03d" % i, 1280, 720)
        else:
            R.camera((1.5, -2.3, 2.6), (1.8, 3.6, 0.6), lens=24); go("seq/m_%03d" % i, 720, 1280)
