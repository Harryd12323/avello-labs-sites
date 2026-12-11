# export.py -- run by build.sh: writes ring.glb (the product flip ring, stood up and sized as in the rendered frames:
# 1 unit tall, 0.05 above the floor) and studio.hdr (Poly Haven "Monochrome Studio 02", the studio the rendered frames
# use, at 512 x 256) into the folder given.
import bpy, sys, os, runpy
OUT = sys.argv[sys.argv.index("--") + 1]
FX = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, FX)
sys.argv = ["blender", "--", "none", OUT]
ns = runpy.run_path(os.path.join(FX, "real_jewelry.py"))
R = ns["R"]
R.reset(); root, objs = ns["antique"]("sapphire"); ns["upright"](root, objs)
R.fit(root, objs, height=1.0, at=(0, 0, 0.05))
for o in objs:
    if o.type != "MESH":
        continue
    stone = any(m and m.name.startswith("stone") for m in o.data.materials)
    for m in o.data.materials:
        if m:
            m.name = "stone" if stone else "gold"
    o.name = "stone" if stone else "gold"
img = bpy.data.images.load(R.A + "/polyhaven/hdri/monochrome_studio_02_2k.exr"); img.scale(512, 256)      # the rendered frames' own studio
img.file_format = "HDR"; img.filepath_raw = os.path.join(OUT, "studio.hdr"); img.save()
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "ring.glb"), export_format="GLB", export_apply=True, export_yup=True,
                          export_image_format="NONE", export_materials="EXPORT", export_normals=True, export_texcoords=False, export_tangents=False)
print("exported", OUT)
