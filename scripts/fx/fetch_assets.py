"""fetch_assets.py -- downloads the real models, textures and HDRIs the /styles/ renders use (see ASSETS.md).

    /opt/homebrew/bin/python3.12 scripts/fx/fetch_assets.py            # everything not already downloaded
    /opt/homebrew/bin/python3.12 scripts/fx/fetch_assets.py polyhaven  # just one site (polyhaven | sketchfab | blenderkit)

Files go to ~/.cache/avello-fx-assets/<site>/<name>/ (outside git). Poly Haven needs no login. Sketchfab and
BlenderKit read their keys from ~/.config/sketchfab/token and ~/.config/blenderkit/token. The keys are only ever
sent to their own site, and are never printed or written anywhere.
Downloaded archives and .blend files are other people's files: each is unpacked into its own folder, and Blender
must open them with --disable-autoexec.
"""
import json, os, sys, uuid, zipfile, urllib.request, urllib.parse, urllib.error
from pathlib import Path

DEST = Path.home() / ".cache" / "avello-fx-assets"
UA = {"User-Agent": "asset-fetch-script"}

# name: (kind, resolution)   kind = model (glTF), texture (blend-free PBR maps as a glTF-style folder), hdri (EXR)
POLYHAVEN = {
    # bakery
    "croissant": ("model", "2k"), "carrot_cake": ("model", "2k"), "strawberry_chocolate_cake": ("model", "2k"),
    "hamburger_buns": ("model", "2k"), "wooden_cutting_board": ("model", "2k"), "tea_set_01": ("model", "2k"),
    "wood_table_worn": ("texture", "2k"), "marble_01": ("texture", "2k"), "rough_linen": ("texture", "2k"),
    "lythwood_room": ("hdri", "2k"), "brown_photostudio_02": ("hdri", "2k"),
    # jewelry
    "studio_small_09": ("hdri", "2k"), "studio_small_08": ("hdri", "1k"), "monochrome_studio_02": ("hdri", "2k"), "velour_velvet": ("texture", "2k"),
    "slab_tiles": ("texture", "2k"),
    # house
    "oriented_strand_board": ("texture", "2k"), "plywood": ("texture", "2k"), "white_planks_clean": ("texture", "2k"),
    "weathered_plank_siding": ("texture", "2k"), "box_profile_metal_sheet": ("texture", "2k"),
    "concrete_floor": ("texture", "2k"), "brown_mud_dry": ("texture", "2k"), "raw_plank_wall": ("texture", "2k"),
    "pine_tree_01": ("model", "2k"), "fir_tree_01": ("model", "2k"), "grass_medium_01": ("model", "2k"),
    "evening_field": ("hdri", "4k"), "evening_meadow": ("hdri", "4k"),
    # one open field photographed at three times of day: the sky and horizon behind the house build
    "kloppenheim_05": ("hdri", "4k"), "kloppenheim_06": ("hdri", "4k"), "kloppenheim_02": ("hdri", "4k"),
    # garden (landscaper)
    "grass_bermuda_01": ("model", "2k"), "grass_medium_02": ("model", "2k"), "shrub_01": ("model", "2k"), "shrub_02": ("model", "2k"),
    "shrub_03": ("model", "2k"), "shrub_04": ("model", "2k"), "flower_gazania": ("model", "2k"), "flower_ursinia": ("model", "2k"),
    "periwinkle_plant": ("model", "2k"), "jacaranda_tree": ("model", "2k"), "tree_small_02": ("model", "2k"),
    "potted_plant_01": ("model", "2k"), "potted_plant_02": ("model", "2k"), "planter_box_01": ("model", "2k"),
    "planter_pot_clay": ("model", "2k"), "watering_can_metal_01": ("model", "2k"), "trowel_01": ("model", "2k"),
    "outdoor_table_chair_set_01": ("model", "2k"), "painted_wooden_bench": ("model", "2k"), "boulder_01": ("model", "2k"),
    "rock_moss_set_01": ("model", "2k"), "stone_fire_pit": ("model", "2k"), "weed_plant_02": ("model", "2k"), "dandelion_01": ("model", "2k"),
    "concrete_pavers": ("texture", "2k"), "red_brick_03": ("texture", "2k"), "brown_mud_leaves_01": ("texture", "2k"),
    "grass_ground": ("texture", "2k"), "forest_ground_05": ("texture", "2k"),
    "garden_nook": ("hdri", "4k"), "greenwich_park_02": ("hdri", "4k"),
    # restaurant
    "wine_bottles_01": ("model", "2k"), "brass_candleholders": ("model", "2k"), "wooden_bowl_01": ("model", "2k"),
    "carved_wooden_plate": ("model", "2k"), "lemon": ("model", "2k"), "dining_chair_02": ("model", "2k"), "brass_goblets": ("model", "2k"),
    "gingham_check": ("texture", "2k"), "comfy_cafe": ("hdri", "2k"), "medieval_cafe": ("hdri", "2k"), "fireplace": ("hdri", "2k"),
    # med spa
    "calathea_orbifolia_01": ("model", "2k"), "ceramic_vase_01": ("model", "2k"), "ceramic_vase_02": ("model", "2k"),
    "ceramic_vase_03": ("model", "2k"), "modern_arm_chair_01": ("model", "2k"), "side_table_01": ("model", "2k"), "wooden_bowl_02": ("model", "2k"),
    "beige_wall_001": ("texture", "2k"), "waffle_pique_cotton": ("texture", "2k"),
    "white_plaster_02": ("texture", "2k"), "white_oak_veneer": ("texture", "2k"),
    "en_suite": ("hdri", "2k"), "ferndale_studio_06": ("hdri", "2k"), "bathroom": ("hdri", "2k"),
    # heating and plumbing
    "exterior_aircon_unit": ("model", "2k"), "pipe_wrench": ("model", "2k"), "adjustable_wrench": ("model", "2k"),
    "tongue_groove_pliers": ("model", "2k"), "metal_toolbox": ("model", "2k"), "modular_pipes": ("model", "2k"),
    "measuring_tape_01": ("model", "2k"), "plunger": ("model", "2k"),
    # dental
    "potted_plant_04": ("model", "2k"), "white_plaster_rough_01": ("texture", "2k"), "brushed_concrete": ("texture", "2k"),
}
SKETCHFAB = {   # folder name: model uid
    "timber_truss_frame": "4cee9a687dc348e49851a40be6bac68a",
    "timber_frame_kindergarten": "8e50a69b2cf24c8eb56bafb93d4c0593",
    "antique_diamond_ring": "052e699d724243cd98f76efcf847b39a",
    "diamond_ring_rik": "523a594780b84e1c9cf8cfae662581a0",
    "gems_21_shapes": "1fb35b1aefae4d819dde9de90162602a",
    "baked_goods_rigsters": "d1ae09e3cb8343bc8790b15928452906",
    "homemade_bread_rawscan": "f95a2e18d8454902a779360306d680c5",
    "cream_horn_scan": "8c140109caaa47389e0d081ab35ad72f",
    "almond_croissant_scan": "03f6493537284dbd998d4b3a7dbffc29",
    # restaurant
    "pizza_margherita": "058dc197d2b5417a8f178cca22324442",
    "pizza_rigsters": "40d50989fec1460f8838b608d999ccd0",
    "pasta_vongole": "d6a37390d8684a95954430dbb50f9046",
    "melon_plate": "3502e3ee9af04429beb345bc998626a8",
    "cannoli": "ce72b7cb24f04cf4879c76fcf1cdd674",
    "focaccia": "5787ed1f965e436b96c5bb5fc95eb4a7",
}
BLENDERKIT = {  # folder name: asset base id
    "round_brilliant_diamond": "c2669b53-4b5b-4174-9605-ef8ce0d97351",
    "pear_cut_diamond": "9fd8f30f-7399-4425-a3c5-514475da76df",
    "asscher_cut_diamond": "982ac45a-b981-46b3-a7f9-a2e0a0d312ab",
    "diamond_jewellery_ring": "ab797548-6f0e-40a6-bdd4-e9f36b2dc646",
    "whitegold_ring_diamonds": "1995b52e-f47a-448e-9d55-74075c0c0962",
    "diamond_ring_solitaire": "f46e3b3a-11a1-4125-a386-9ced5b787f88",
    "diamond_ring_deepsea": "7d40de0e-85c8-476c-a295-ba04e2025409",
    # med spa
    "serum_bottle": "3e9314a4-0184-48a8-88fe-60e0212924bf",
    "cosmetics_jar": "ac82d0e4-7e70-43ee-ae55-84d43b91ea5d",
    "glass_pump_bottle": "577fc464-ab7c-41ef-883d-dcb44ee7a9c6",
    "rolled_towels": "8ce021c5-811e-41dc-9091-42a5032c8be8",
    "candle_glass": "0dab3be7-d89b-40cc-b243-bfcd89efcfb3",
    "towel_stones_candles": "a2159139-14dd-4c33-9037-2d3accfac861",
    "orchid_vase": "db77b562-cdbd-453e-99b1-b27d551e189b",
    "reception_desk_fluted": "cd0c49bc-e72d-4acc-9bb8-19d08b2d9c9e",
    "bathrobe": "578a3dd0-6151-4386-8c11-460c6423e4a8",
    "round_mirror": "bbbf5a18-4741-4d57-9428-7a9ad50b6edf",
    # restaurant
    "white_soup_plate": "b34527f8-854b-4f06-a3ea-8acac490581e",
    "white_plate_deep": "840467e7-fff5-4af5-8293-b21fb3be3ed8",
    # dental
    "dental_setup": "5ba6ea63-16dc-4ca7-ba95-2ff1859e74d0",
    "dental_tools_tray": "176652b7-2d03-4754-a327-12cb5aea6ff1",
    "dental_instruments": "529703c0-6097-4f56-999f-67af67c8385e",
}


def key(site):
    return (Path.home() / ".config" / site / "token").read_text().strip()


def get(url, headers=None):
    return urllib.request.urlopen(urllib.request.Request(url, headers={**UA, **(headers or {})}), timeout=180)


def save(url, path, headers=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.stat().st_size:
        return 0
    tmp = path.with_suffix(path.suffix + ".part")
    with get(url, headers) as r, open(tmp, "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
    tmp.rename(path)
    return path.stat().st_size


def polyhaven():
    for name, (kind, res) in POLYHAVEN.items():
        files = json.load(get(f"https://api.polyhaven.com/files/{name}"))
        if kind == "hdri":
            n = save(files["hdri"][res]["exr"]["url"], DEST / "polyhaven" / "hdri" / f"{name}_{res}.exr")
        else:
            g = files["gltf"][res]["gltf"]
            folder = DEST / "polyhaven" / name
            n = save(g["url"], folder / os.path.basename(g["url"]))
            for rel, inc in g.get("include", {}).items():
                n += save(inc["url"], folder / rel)
        print(f"polyhaven  {name:<28} {kind:<8} {'downloaded ' + str(n // 1024) + ' KB' if n else 'already there'}")


def sketchfab():
    auth = {"Authorization": "Token " + key("sketchfab")}
    for name, uid in SKETCHFAB.items():
        folder = DEST / "sketchfab" / name
        if folder.exists() and any(folder.iterdir()):
            print(f"sketchfab  {name:<28} already there"); continue
        try:
            info = json.load(get(f"https://api.sketchfab.com/v3/models/{uid}"))
            links = json.load(get(f"https://api.sketchfab.com/v3/models/{uid}/download", auth))
        except urllib.error.HTTPError as e:
            print(f"sketchfab  {name:<28} FAILED: HTTP {e.code}"); continue
        archive = DEST / "sketchfab" / "_zips" / f"{name}.zip"
        n = save(links["gltf"]["url"], archive)
        folder.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(archive) as z:
            for m in z.infolist():                      # never write outside the asset's own folder
                target = (folder / m.filename).resolve()
                if folder.resolve() in target.parents or target == folder.resolve():
                    z.extract(m, folder)
        (folder / "CREDIT.json").write_text(json.dumps({
            "name": info["name"], "author": info["user"]["displayName"], "profile": info["user"]["profileUrl"],
            "licence": info["license"]["label"], "url": info["viewerUrl"], "uid": uid}, indent=1))
        print(f"sketchfab  {name:<28} downloaded {n // 1024} KB | {info['name']} by {info['user']['displayName']} | {info['license']['label']}")


def blenderkit():
    auth = {"Authorization": "Bearer " + key("blenderkit")}
    for name, base in BLENDERKIT.items():
        folder = DEST / "blenderkit" / name
        if folder.exists() and any(folder.glob("*.blend")):
            print(f"blenderkit {name:<28} already there"); continue
        try:
            found = json.load(get("https://www.blenderkit.com/api/v1/search/?" + urllib.parse.urlencode({"query": f"asset_base_id:{base}"}), auth))
            a = found["results"][0]
            blend = next(f for f in a["files"] if f["fileType"] == "blend")
            link = json.load(get(blend["downloadUrl"] + "?scene_uuid=" + str(uuid.uuid4()), auth))
            n = save(link["filePath"], folder / f"{name}.blend")
        except (urllib.error.HTTPError, StopIteration, IndexError, KeyError) as e:
            print(f"blenderkit {name:<28} FAILED: {type(e).__name__} {getattr(e, 'code', '')}"); continue
        (folder / "CREDIT.json").write_text(json.dumps({
            "name": a["name"], "author": a["author"].get("fullName", ""), "licence": a["license"],
            "url": f"https://www.blenderkit.com/get-blenderkit/{base}/", "id": base}, indent=1))
        print(f"blenderkit {name:<28} downloaded {n // 1024} KB | {a['name']} by {a['author'].get('fullName', '')} | {a['license']}")


if __name__ == "__main__":
    want = sys.argv[1:] or ["polyhaven", "sketchfab", "blenderkit"]
    for site in want:
        {"polyhaven": polyhaven, "sketchfab": sketchfab, "blenderkit": blenderkit}[site]()
