"""make_avif.py -- gives every .webp in assets/fx/img/ a smaller .avif twin (browsers that can't show AVIF get the WebP).

    /opt/homebrew/bin/python3.12 scripts/fx/make_avif.py [MASTERS]     # only the ones missing or older than their .webp
    /opt/homebrew/bin/python3.12 scripts/fx/make_avif.py --check       # exit 1 if any .webp has no .avif twin

Run it after the WebP scripts. Each AVIF is made from the PNG master when one is found under MASTERS (default
~/.cache/avello-fx-masters/real), scaled and cropped to the WebP's exact size; otherwise from the WebP itself
(the camera frames, which are copied in from another project). Needs avifenc (brew install libavif) and ffmpeg.
"""
import re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

IMG = Path(__file__).resolve().parents[2] / "assets" / "fx" / "img"
FF, FFP, AVIFENC = "/opt/homebrew/bin/ffmpeg", "/opt/homebrew/bin/ffprobe", "/opt/homebrew/bin/avifenc"
# masters whose name differs from the picture made from them:  site path (regex) -> master path
RENAMED = [
    (r"^(\w+)/hero-s$", r"\1/hero-wide"), (r"^build/card-s$", "build/seq/d_060"),
    (r"^bakery/menu/(m_\d+)$", r"bakery/\1"), (r"^(\w+)/reveal/(\w+)$", r"\1/reveal-\2"), (r"^garden/card-s$", "garden/seq/d_048"),
]


def master(rel, masters):
    """rel is like 'build/seq-s/s_004' (no extension)."""
    names = [rel, re.sub(r"-s(/|$)", r"\1", rel)]                  # pieces-s/p_01 and reveal/framed-s share a master
    m = re.match(r"^build/seq-s/s_(\d+)$", rel)
    if m: names.append("build/seq/d_%03d" % (int(m[1]) * 2 - 1))   # the tile film is every second desktop frame
    m = re.match(r"^camera/seq/([dm])_(\d+)$", rel)
    if m: names = ["camera/%s/frame_%s" % (m[1], m[2])]                # real_camera.py's frames
    m = re.match(r"^camera/seq-s/s_(\d+)$", rel)
    if m: names = ["camera/d/frame_%03d" % (int(m[1]) * 3 - 2)]        # the camera tile is every third desktop frame
    m = re.match(r"^jewelry/flip-s/f_(\d+)$", rel)
    if m: names = ["jewelry/flip/f_%03d" % (int(m[1]) * 3 - 2)]    # the ring tile is every third frame of the turn
    for n in list(names):
        for pat, to in RENAMED:
            if re.match(pat, n): names.append(re.sub(pat, to, n))
    for n in names:
        if (masters / (n + ".png")).exists(): return masters / (n + ".png")
    return None


def convert(webp, masters):
    rel = str(webp.relative_to(IMG).with_suffix(""))
    out = webp.with_suffix(".avif")
    w, h = subprocess.run([FFP, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(webp)],
                          capture_output=True, text=True, check=True).stdout.strip().split(",")[:2]
    src = master(rel, masters) or webp
    film = "/seq" in rel or "/flip" in rel                       # frame sets: a touch lower quality, there are many of them
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "a.png"
        subprocess.run([FF, "-loglevel", "error", "-y", "-i", str(src), "-vf",
                        f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h}", str(png)], check=True)
        for q in ([40, 34, 28] if film else [56, 48, 40, 32]):   # step down until it beats the WebP by a fifth
            subprocess.run([AVIFENC, "-q", str(q), "--qalpha", "80", "-s", "3", "--yuv", "420", str(png), str(out)], capture_output=True, check=True)
            if out.stat().st_size <= webp.stat().st_size * 0.8: break
    return rel, src is not webp, webp.stat().st_size, out.stat().st_size


if __name__ == "__main__":
    args = sys.argv[1:]
    webps = sorted(IMG.rglob("*.webp"))
    if "--check" in args:
        missing = [str(w.relative_to(IMG)) for w in webps if not w.with_suffix(".avif").exists()]
        print("\n".join(missing) if missing else f"all {len(webps)} pictures have an .avif twin")
        sys.exit(1 if missing else 0)
    masters = Path(args[0]) if args else Path.home() / ".cache" / "avello-fx-masters" / "real"
    todo = [w for w in webps if not w.with_suffix(".avif").exists() or w.with_suffix(".avif").stat().st_mtime < w.stat().st_mtime]
    a = b = 0
    with ThreadPoolExecutor(6) as pool:
        for rel, from_master, was, now in pool.map(lambda w: convert(w, masters), todo):
            a += was; b += now
            if not from_master: print(f"no master found, made from the WebP: {rel}")
    print(f"{len(todo)} made: {a // 1024} KB of WebP -> {b // 1024} KB of AVIF")
