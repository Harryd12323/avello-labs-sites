# real_dental.py -- the pictures for /styles/dental/ (Bramblewood Dental, an invented name), made from real downloaded
# models (see ASSETS.md): a bright treatment room with a dental chair and its light, instruments on a tray, a plant on the
# counter, in soft window light.
#
#   B="/opt/homebrew/bin/blender -b --factory-startup --disable-autoexec" ; S=scripts/fx/real_dental.py
#   $B -P $S -- hero OUT [hero-tall]  # OUT/hero-wide.png 1920x1200 (the chair on the right, a calm wall left) and hero-tall.png
#   $B -P $S -- views OUT [1,4]   # OUT/views/p_01.png ... p_06.png 960x1200
# Add scale=0.5 or spp=64 for a quick look. One Blender job at a time.
import bpy, sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import real_common as R

argv = sys.argv[sys.argv.index("--") + 1:]
pos = [a for a in argv if "=" not in a]; kw = dict(a.split("=", 1) for a in argv if "=" in a)
cmd, OUT = pos[0], pos[1]
SCALE, SPP = float(kw.get("scale", 1)), int(kw.get("spp", 192))
BK = R.A + "/blenderkit"


def recolour(objs):
    """The chair's upholstery comes in purple-blue: a calm sage instead; its plastics a clean warm white."""
    for o in objs:
        if o.type != "MESH":
            continue
        for m in o.data.materials:
            if not m or not m.use_nodes:
                continue
            b = m.node_tree.nodes.get("Principled BSDF")
            if not b:
                continue
            if "Leather" in m.name:
                for l in list(b.inputs["Base Color"].links):
                    m.node_tree.links.remove(l)
                b.inputs["Base Color"].default_value = (0.20, 0.28, 0.23, 1); b.inputs["Roughness"].default_value = 0.45
            elif "BrightPlastic" in m.name:
                b.inputs["Base Color"].default_value = (0.82, 0.81, 0.78, 1)


def room():
    """Pale wood floor, soft white walls, a long window to the left (a soft area light outside it) and a counter."""
    sc = R.reset()
    R.plane(12, R.pbr("white_oak_veneer", tint=(1.05, 1.0, 0.95)), uv_scale=14)
    paint = bpy.data.materials.new("paint"); paint.use_nodes = True                  # flat painted walls: warm white with a faint roller texture
    nt = paint.node_tree; b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.80, 0.79, 0.76, 1); b.inputs["Roughness"].default_value = 0.85
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 180; bm = nt.nodes.new("ShaderNodeBump"); bm.inputs["Strength"].default_value = 0.04
    nt.links.new(nz.outputs["Fac"], bm.inputs["Height"]); nt.links.new(bm.outputs["Normal"], b.inputs["Normal"])
    for loc, rot, size in (((0, 2.2, 2.5), (math.radians(90), 0, 0), (9, 5)), ((2.6, 0, 2.5), (math.radians(90), 0, math.radians(90)), (9, 5)),
                           ((0, 0, 2.9), (math.radians(180), 0, 0), (9, 9))):        # back wall, side wall, ceiling
        bpy.ops.mesh.primitive_plane_add(size=1, location=loc, rotation=rot); w = bpy.context.object; w.scale = (size[0], size[1], 1)
        w.data.materials.append(paint)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(1.9, 1.7, 0.45)); c = bpy.context.object; c.scale = (1.4, 0.6, 0.9)      # the counter
    c.data.materials.append(R.pbr("white_oak_veneer", box=True, scale=2.0, tint=(1.05, 1.0, 0.95)))
    root, objs = R.blend(f"{BK}/dental_setup/dental_setup.blend", "dental"); recolour(objs)
    root.rotation_euler = (0, 0, math.radians(-35)); R.fit(root, objs, height=1.55, at=(0.3, 0.4, 0))
    p, po = R.polyhaven_model("potted_plant_04"); R.fit(p, po, height=0.30, at=(2.25, 1.75, 0.9))
    t, to = R.blend(f"{BK}/dental_tools_tray/dental_tools_tray.blend", "tray"); R.fit(t, to, width=0.32, at=(1.55, 1.62, 0.9))
    R.world("en_suite", strength=0.6, rot=90)
    R.area((-3.2, 0.6, 2.0), (0.3, 0.6, 0.8), power=900, size=3.0, color=(1.0, 0.98, 0.95))        # the window
    R.area((0.5, -3.0, 2.6), (0.3, 0.6, 0.6), power=260, size=2.5, color=(1.0, 0.97, 0.93))        # soft fill from the door side
    return sc


def go(name, w, h, exposure=0.15):
    os.makedirs(os.path.dirname(f"{OUT}/{name}.png"), exist_ok=True)
    R.render(f"{OUT}/{name}.png", int(w * SCALE), int(h * SCALE), samples=SPP, look="AgX - Base Contrast", exposure=exposure)


if cmd == "hero":
    for name, (w, h), cam in [("hero-wide", (1920, 1200), ((-2.4, -2.9, 1.4), (-0.75, 0.8, 0.95), 28)),
                              ("hero-tall", (1000, 1600), ((-0.4, -3.9, 1.0), (0.3, 0.5, 1.9), 35))]:       # the chair low, under the copy
        if len(pos) > 2 and name not in pos[2].split(","):
            continue
        room(); R.camera(*cam[:2], lens=cam[2], fstop=8); go(name, w, h)
elif cmd == "views":
    only = [int(v) for v in pos[2].split(",")] if len(pos) > 2 else range(1, 7)
    shots = {1: ((-1.4, -1.8, 1.2), (0.3, 0.4, 0.7), 40),            # the chair
             2: ((0.9, -0.6, 1.9), (0.5, 0.5, 1.35), 50),            # the light and arms
             3: ((1.55, 1.15, 1.3), (1.55, 1.62, 0.9), 60),          # instruments on the tray
             4: ((2.0, 1.05, 1.15), (2.25, 1.75, 1.0), 60),          # the plant on the counter
             5: ((1.0, 0.5, 1.45), (1.9, 1.65, 0.95), 40),           # the counter: tray and plant
             6: ((-2.4, -2.6, 1.6), (0.6, 0.9, 0.8), 28)}            # the whole room
    for i in only:
        room()
        if i == 3:          # the tray close: the loose instruments laid beside it
            ins, io = R.blend(f"{BK}/dental_instruments/dental_instruments.blend", "ins"); R.fit(ins, io, width=0.17, at=(1.32, 1.55, 0.9))
        loc, tgt, lens = shots[i]
        R.camera(loc, tgt, lens=lens, fstop=5.6 if i in (3, 4) else 8)
        go("views/p_%02d" % i, 960, 1200)
