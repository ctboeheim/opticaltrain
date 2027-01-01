"""One working default per interface, with explicit pitches taking priority."""
from contextlib import closing
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
import sqlite3

DATABASE = Path(__file__).resolve().parents[1] / "data" / "opticaltrain.sqlite"

GUIDE = "https://agenaastro.com/articles/guides/astronomy-threads-explained.html"
PITCHES = {
    "M28.5": 0.6, "M42": 0.75, "M48": 0.75, "M54": 0.75, "M56": 0.75,
    "M63": 1, "M68": 1, "M72": 1, "M84": 1, "M92": 1, "M117": 1,
}


# Nominal inner diameter in mm, measured outside the bayonet lugs.
CANON = "https://www.usa.canon.com/pro/rf-lens-world/advantages"
MOUNTS = "https://www.craftfilmschool.com/crsartinfo/camera-lens-mounts-explained-for-all-camera"
MFT = "https://www.lightpoint.info/en/photo/lens-mounts/1628-lens-mount-micro-four-thirds"
BAYONETS = {
    "EOS": ("Canon EF", 54, CANON),
    "Canon RF": ("Canon RF", 54, CANON),
    "Nikon F": ("Nikon F", 47, MOUNTS),
    "Nikon Z": ("Nikon Z", 55, MOUNTS),
    "Sony E": ("Sony E", 46.1, MOUNTS),
    "Fuji X": ("Fujifilm X", 43.5, MOUNTS),
    "Pentax K": ("Pentax K", 48, MOUNTS),
    "MFT": ("Micro Four Thirds", 38, MFT),
}


def references():
    for label, (standard, diameter, source) in BAYONETS.items():
        yield label, standard, "bayonet", diameter, None, source
    for label, pitch in PITCHES.items():
        yield label, f"{label}×{pitch}", "thread", float(label[1:]), pitch, GUIDE
    yield ("M82", "M82×1", "thread", 82, 1,
           "https://www.apm-telescopes.net/en/apm-riccardi-apo-reducer-adapter-from-starlight-35-focuser-to-m82x1-id-thread")
    yield ("M52", "M52×0.75", "thread", 52, 0.75,
           "https://astronomyplus.com/products/takahashi-adaptor-m56-to-m52-tkp20001")
    yield "CS", '1"-32', "thread", 25.4, 25.4 / 32, GUIDE
    yield "SC (Schmidt-Cassegrain)", '2"-24 SCT', "thread", 50.8, 25.4 / 24, GUIDE
    for label, inches in [('1.25"', 1.25), ('2"', 2)]:
        yield label, f"{inches * 25.4:g} mm barrel", "slip", inches * 25.4, None, GUIDE


@lru_cache(maxsize=1)
def _metric_defaults(path, modified):
    # Invalidate the small lookup after a database update or rebuild.
    if modified is None:
        rows = ((label, pitch) for label, _, _, _, pitch, _ in references())
    else:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            rows = db.execute("SELECT label, pitch FROM reference_sizes WHERE kind='thread'").fetchall()
    return {label: Decimal(str(pitch)) for label, pitch in rows
            if label.startswith("M") and pitch is not None}


def default_pitch(label):
    # Connection strings express these two imperial standards in TPI.
    if label in ("CS", "SCT"):
        return Decimal(32 if label == "CS" else 24)
    if not label.startswith("M"):
        return None
    modified = DATABASE.stat().st_mtime_ns if DATABASE.exists() else None
    return _metric_defaults(DATABASE, modified).get(label)
