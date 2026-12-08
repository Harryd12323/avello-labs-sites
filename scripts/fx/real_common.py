# real_common.py -- shared helpers for the scenes built from real downloaded assets (see ASSETS.md, fetch_assets.py).
# Always run Blender with --factory-startup --disable-autoexec: the .blend and glTF files are other people's files.
import bpy, os, math
from mathutils import Vector

A = os.path.expanduser("~/.cache/avello-fx-assets")


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return bpy.context.scene


def _root(name, objs):
    r = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(r)
    for o in objs:
        if o.parent is None:
            o.parent = r
    return r


def gltf(path, name):
    """Imports a glTF and returns (root empty, its objects)."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    objs = [o for o in bpy.data.objects if o not in before]
    return _root(name, objs), objs


def polyhaven_model(name, res="2k"):
    return gltf(f"{A}/polyhaven/{name}/{name}_{res}.gltf", name)


def blend(path, name):
    """Appends every object from a .blend and returns (root empty, its objects)."""
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.objects = list(src.objects)
    objs = [o for o in dst.objects if o]
    for o in objs:
        bpy.context.scene.collection.objects.link(o)
    return _root(name, objs), objs


def copy_of(root, objs, name):
    """A second copy of an imported model (meshes only), sharing its mesh data."""
    r = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(r)
    for o in objs:
        if o.type == "MESH":
            c = o.copy(); bpy.context.scene.collection.objects.link(c)
            c.parent = r; c.matrix_parent_inverse.identity(); c.matrix_basis = root.matrix_world.inverted() @ o.matrix_world
    return r


def bbox(objs):
    bpy.context.view_layer.update()
    mn, mx = Vector((1e9,) * 3), Vector((-1e9,) * 3)
    for o in objs:
        if o.type != "MESH":
            continue
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            for i in range(3):
                mn[i] = min(mn[i], w[i]); mx[i] = max(mx[i], w[i])
    return mn, mx


def fit(root, objs, height=None, width=None, at=(0, 0, 0)):
    """Scales a model to a height (or width) and stands it on z = at[2], centered on at[0], at[1]."""
    mn, mx = bbox(objs)
    s = height / (mx.z - mn.z) if height else width / max(mx.x - mn.x, mx.y - mn.y)
    root.scale = [v * s for v in root.scale]
    mn, mx = bbox(objs)
    root.location += Vector((at[0] - (mn.x + mx.x) / 2, at[1] - (mn.y + mx.y) / 2, at[2] - mn.z))
    return bbox(objs)


def pbr(name, scale=1.0, box=False, res="2k", tint=None):
    """A material from a Poly Haven texture folder (diffuse, roughness, normal). box=True projects it from all
    sides in object space, for meshes without usable UVs (scale is then repeats per meter)."""
    d = f"{A}/polyhaven/{name}/textures/{name}"
    m = bpy.data.materials.new(name + ("_box" if box else "")); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord"); mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (scale, scale, scale)
    nt.links.new(tc.outputs["Object" if box else "UV"], mp.inputs["Vector"])

    def tex(suffix, colorspace):
        p = f"{d}_{suffix}_{res}.jpg"
        if not os.path.exists(p):
            return None
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(p)
        t.image.colorspace_settings.name = colorspace
        if box:
            t.projection = "BOX"; t.projection_blend = 0.25
        nt.links.new(mp.outputs["Vector"], t.inputs["Vector"])
        return t
    diff, rough, nor = tex("diff", "sRGB"), tex("rough", "Non-Color"), tex("nor_gl", "Non-Color")
    if diff and tint:
        mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"; mix.inputs["Factor"].default_value = 1
        nt.links.new(diff.outputs["Color"], mix.inputs["A"]); mix.inputs["B"].default_value = (*tint, 1)
        nt.links.new(mix.outputs["Result"], b.inputs["Base Color"])
    elif diff:
        nt.links.new(diff.outputs["Color"], b.inputs["Base Color"])
    if rough:
        nt.links.new(rough.outputs["Color"], b.inputs["Roughness"])
    if nor:
        n = nt.nodes.new("ShaderNodeNormalMap"); nt.links.new(nor.outputs["Color"], n.inputs["Color"])
        nt.links.new(n.outputs["Normal"], b.inputs["Normal"])
    return m


def world(hdri, strength=1.0, rot=0.0, res="2k"):
    sc = bpy.context.scene
    w = bpy.data.worlds.new("world"); sc.world = w; w.use_nodes = True
    nt = w.node_tree
    env = nt.nodes.new("ShaderNodeTexEnvironment"); env.image = bpy.data.images.load(f"{A}/polyhaven/hdri/{hdri}_{res}.exr")
    mp = nt.nodes.new("ShaderNodeMapping"); tc = nt.nodes.new("ShaderNodeTexCoord")
    mp.inputs["Rotation"].default_value = (0, 0, math.radians(rot))
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"]); nt.links.new(mp.outputs["Vector"], env.inputs["Vector"])
    bg = nt.nodes["Background"]; nt.links.new(env.outputs["Color"], bg.inputs["Color"]); bg.inputs["Strength"].default_value = strength
    return w


def plane(size, mat, z=0.0, uv_scale=1.0):
    bpy.ops.mesh.primitive_plane_add(size=size, location=(0, 0, z))
    o = bpy.context.object
    for l in o.data.uv_layers.active.data:
        l.uv = (l.uv[0] * uv_scale, l.uv[1] * uv_scale)
    if mat:
        o.data.materials.append(mat)
    return o


def camera(loc, target, lens=50, fstop=None):
    sc = bpy.context.scene
    cam = bpy.data.cameras.new("cam"); o = bpy.data.objects.new("cam", cam); sc.collection.objects.link(o); sc.camera = o
    o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    cam.lens = lens; cam.clip_start = 0.01; cam.clip_end = 2000
    if fstop:
        cam.dof.use_dof = True; cam.dof.focus_distance = (Vector(target) - Vector(loc)).length; cam.dof.aperture_fstop = fstop
    return o


def area(loc, target, power, size, color=(1, 1, 1)):
    l = bpy.data.lights.new("area", "AREA"); l.energy = power; l.size = size; l.color = color
    o = bpy.data.objects.new("area", l); bpy.context.scene.collection.objects.link(o)
    o.location = loc; o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


def render(out, w, h, samples=192, look="AgX - Medium High Contrast", exposure=0.0):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"; sc.cycles.samples = samples; sc.cycles.use_denoising = True
    try:
        p = bpy.context.preferences.addons["cycles"].preferences; p.compute_device_type = "METAL"; p.get_devices()
        for d in p.devices:
            d.use = True
        sc.cycles.device = "GPU"
    except Exception as e:
        print("GPU not set:", e)
    sc.view_settings.view_transform = "AgX"; sc.view_settings.look = look; sc.view_settings.exposure = exposure
    sc.render.resolution_x, sc.render.resolution_y = w, h
    sc.render.filepath = out; sc.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(write_still=True)
    print("DONE", out)
