# real_heating.py -- the pictures for /styles/heating-plumbing/ (Kettlebrook Heating & Plumbing, an invented name), made
# from Poly Haven's scanned models, textures and skies (all CC0, see ASSETS.md): an air conditioning unit on its pad beside
# a house in daylight (new, and the same spot with the old rusted unit), and the tools of the trade on a workbench.
#
#   B="/opt/homebrew/bin/blender -b --factory-startup --disable-autoexec" ; S=scripts/fx/real_heating.py
#   $B -P $S -- hero OUT            # OUT/hero-wide.png 1920x1200 (unit on the right) and hero-tall.png 1000x1600
#   $B -P $S -- reveal OUT          # OUT/reveal-before.png (the old rusted unit) and reveal-after.png (new): 1600x1200
#   $B -P $S -- cards OUT [1,4]     # OUT/cards/c_01.png ... c_06.png 1200x900
# Add scale=0.5 or spp=64 for a quick look. One Blender job at a time.
import bpy, sys, os, math, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import real_common as R

argv = sys.argv[sys.argv.index("--") + 1:]
pos = [a for a in argv if "=" not in a]; kw = dict(a.split("=", 1) for a in argv if "=" in a)
cmd, OUT = pos[0], pos[1]
SCALE, SPP = float(kw.get("scale", 1)), int(kw.get("spp", 192))


def model(name, keep=None, height=None, width=None, at=(0, 0, 0), rz=0.0):
    root, objs = R.polyhaven_model(name)
    if keep:
        for o in objs:
            if o.type == "MESH" and o.name not in keep:
                o.hide_render = True
        objs = [o for o in objs if not o.hide_render]
    root.rotation_euler = (0, 0, math.radians(rz))
    R.fit(root, objs, height=height, width=width, at=at)
    return root, objs


def yard(unit="exterior_aircon_unit"):
    """A house wall with white lap siding, a concrete pad, mulch and a few plants, and the unit on the pad."""
    R.reset()
    R.plane(60, R.pbr("brown_mud_leaves_01", tint=(0.75, 0.62, 0.5)), uv_scale=20)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 1.05, 2.2)); wall = bpy.context.object      # the house wall
    wall.scale = (14, 0.2, 4.4); bpy.ops.object.transform_apply(scale=True)
    sid = R.pbr("white_planks_clean", box=True, scale=1.4, tint=(0.93, 0.95, 0.97))
    next(n for n in sid.node_tree.nodes if n.type == "MAPPING").inputs["Rotation"].default_value = (0, math.radians(90), 0)   # boards run sideways
    wall.data.materials.append(sid)
    sole = R.plane(1, R.pbr("concrete_floor", box=True, scale=0.6)); sole.scale = (14, 0.3, 1); sole.location = (0, 0.92, 0.012)
    pad = R.plane(1, R.pbr("concrete_floor", box=True, scale=0.8)); pad.scale = (1.15, 0.6, 1); pad.location = (0.2, 0.62, 0.05)
    bpy.ops.object.select_all(action="DESELECT"); pad.select_set(True); bpy.context.view_layer.objects.active = pad
    bpy.ops.object.modifier_add(type="SOLIDIFY"); pad.modifiers[-1].thickness = 0.08
    model("exterior_aircon_unit", keep=[unit], height=0.93, at=(0.2, 0.765, 0.05))      # its brackets against the wall
    rnd = random.Random(4)
    for k, x in enumerate((-2.2, -1.5, -0.9, 1.25, 1.8, 2.5, 3.1)):
        name = ["calathea_orbifolia_01", "periwinkle_plant", "flower_gazania"][k % 3]
        root, objs = R.polyhaven_model(name)
        for o in objs[1:]:
            if o.type == "MESH":
                o.hide_render = True
        vis = [o for o in objs if o.type == "MESH" and not o.hide_render][:1]
        root.rotation_euler = (0, 0, rnd.uniform(0, 6.28))
        R.fit(root, vis, height=rnd.uniform(0.35, 0.55), at=(x, 0.62 + rnd.uniform(-0.06, 0.08), 0.0))
    R.world("kloppenheim_06", strength=1.0, rot=210, res="4k")
    sun = bpy.data.lights.new("sun", "SUN"); sun.energy = 3.0; sun.angle = math.radians(2); sun.color = (1, 0.95, 0.86)
    so = bpy.data.objects.new("sun", sun); bpy.context.scene.collection.objects.link(so); so.rotation_euler = (math.radians(50), 0, math.radians(-35))
    bpy.context.scene.cycles.transparent_max_bounces = 16


def bench():
    """A worn wooden workbench under a soft window light, for the tools."""
    R.reset()
    R.plane(4, R.pbr("wood_table_worn", tint=(0.85, 0.75, 0.66)), uv_scale=3.0)
    R.world("brown_photostudio_02", strength=0.55, rot=120)
    R.area((-1.1, -0.9, 1.1), (0, 0, 0.05), power=110, size=0.9, color=(1.0, 0.95, 0.88))


def go(name, w, h, exposure=0.0):
    os.makedirs(os.path.dirname(f"{OUT}/{name}.png"), exist_ok=True)
    R.render(f"{OUT}/{name}.png", int(w * SCALE), int(h * SCALE), samples=SPP, look="AgX - Base Contrast", exposure=exposure)


if cmd == "hero":
    for name, (w, h), cam in [("hero-wide", (1920, 1200), ((-1.8, -4.2, 1.15), (-0.6, 0.4, 0.75), 42)),
                              ("hero-tall", (1000, 1600), ((0.0, -4.6, 1.0), (0.2, 0.4, 1.05), 34))]:
        yard(); R.camera(*cam[:2], lens=cam[2], fstop=8); go(name, w, h)
elif cmd == "reveal":
    for name, unit in (("reveal-before", "exterior_aircon_unit_rusted"), ("reveal-after", "exterior_aircon_unit")):
        yard(unit); R.camera((1.6, -2.1, 1.35), (0.2, 0.75, 0.5), lens=38, fstop=8); go(name, 1600, 1200)
elif cmd == "cards":
    only = [int(v) for v in pos[2].split(",")] if len(pos) > 2 else range(1, 7)
    for i in only:
        if i == 1:      # the unit, close
            yard(); R.camera((-0.9, -1.2, 0.95), (0.2, 0.76, 0.5), lens=45, fstop=5.6)
        else:
            bench()
            if i == 2:      # a brass valve and a length of pipe
                r, o = model("modular_pipes", keep=["pipe_valve_small_1_metal"], height=0.4, at=(0, 0, 0), rz=25)
                r.rotation_euler = (0, math.radians(90), math.radians(25)); R.fit(r, o, width=0.4, at=(0, 0, 0))     # lying on the bench
                look, d = (0, 0, 0.06), 0.8
            elif i == 3:    # the pipe wrench
                r, o = model("pipe_wrench", height=None, width=0.405, at=(0, 0, 0), rz=0)
                r.rotation_euler = (math.radians(90), 0, math.radians(30)); R.fit(r, o, width=0.405, at=(0, 0, 0))
                look, d = (0, 0, 0.02), 0.62
            elif i == 4:    # the plunger
                model("plunger", height=0.42, at=(0, 0.05, 0), rz=20); look, d = (0, 0.05, 0.18), 1.05
            elif i == 5:    # the toolbox
                model("metal_toolbox", height=0.35, at=(0, 0.05, 0), rz=-20); look, d = (0, 0.05, 0.15), 1.05
            else:           # pliers, adjustable wrench and tape
                r, o = model("tongue_groove_pliers", at=(-0.07, 0.0, 0), rz=10, width=0.244)
                r, o = model("adjustable_wrench", width=0.25, at=(0.07, 0.03, 0))
                r.rotation_euler = (math.radians(90), 0, math.radians(-15)); R.fit(r, o, width=0.25, at=(0.07, 0.03, 0))      # lying flat
                look, d = (0.0, 0.02, 0.01), 0.55
            R.camera((look[0] - d * 0.45, look[1] - d * 0.8, look[2] + d * 0.55), look, lens=55, fstop=5.6)
        go("cards/c_%02d" % i, 1200, 900)
