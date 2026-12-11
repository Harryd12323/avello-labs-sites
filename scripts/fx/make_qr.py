"""make_qr.py -- the "View on your phone" QR codes for /styles/ and each page under it (assets/fx/qr/<name>.svg).

    <python with segno> scripts/fx/make_qr.py        # pip install segno (not needed by the site itself)

One code per page folder in styles/, pointing at the live address. Run it again after adding a page.
"""
from pathlib import Path
import segno

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "assets" / "fx" / "qr"
OUT.mkdir(parents=True, exist_ok=True)
pages = [("styles", "https://avellolabs.com/styles/")]
pages += [(d.name, f"https://avellolabs.com/styles/{d.name}/") for d in sorted((ROOT / "styles").iterdir()) if (d / "index.html").exists()]
for name, url in pages:
    segno.make(url, error="m").save(str(OUT / f"{name}.svg"), border=2, dark="#061325", light="#ffffff", xmldecl=False, svgns=True, nl=False, omitsize=True)
    print(name, url)
