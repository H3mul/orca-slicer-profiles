"""python tools/materialize.py [--machine] [outdir]   (default outdir: build/)

Writes a tree shaped like an Orca `user/<account>` dir: filament/ (flat, Orca-ready), filament/base/
(vendored system parents). --machine also copies machine/ and process/, whose secrets are blank:
copying them over Orca's presets blanks the printer host and API key there.
"""
import shutil
import sys
from pathlib import Path

from common import ROOT, dump, materialize

args = [a for a in sys.argv[1:] if a != "--machine"]
out = Path(args[0] if args else ROOT / "build")
shutil.rmtree(out, ignore_errors=True)
for f in sorted((ROOT / "filaments").glob("*.json")):
    dump(out / "filament" / f.name, materialize(f))
for src, dst in [("vendored/filament", "filament/base")] + ([("machine", "machine"), ("process", "process")] if "--machine" in sys.argv else []):
    for f in sorted((ROOT / src).rglob("*.json")):
        (out / dst / f.relative_to(ROOT / src)).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(f, out / dst / f.relative_to(ROOT / src))
print(f"wrote {out}")
