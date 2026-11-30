"""Shared helpers: policy, store-form resolution, secret scrubbing. Stdlib only."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POLICY = json.loads((ROOT / "policy.json").read_text())
SHEET_KEYS = {f"{s}_plate_temp{suf}" for s in POLICY["sheets"] for suf in ("", "_initial_layer")}
REPO_KEYS = {"extends", "sheet_overrides"}  # store-only; never reach Orca


def load(p):
    return json.loads(Path(p).read_text())


def dump(p, d):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, indent=2, sort_keys=True, ensure_ascii=False) + "\n")


def classify(d):
    """PLA / PETG / None, from filament_type, then name and system parent."""
    ft = d.get("filament_type")
    ft = ft[0] if isinstance(ft, list) and ft else ft
    for text in (ft, f"{d.get('name', '')} {d.get('inherits', '')}"):
        for cls in POLICY["classes"]:
            if text and re.search(rf"(?<![A-Za-z]){cls}(?![A-Za-z])", str(text), re.I):
                return cls
    return None


def chain(path):
    """Files child -> root following `extends`; ValueError on a missing target or cycle."""
    seen, p = [], Path(path).resolve()
    while True:
        if p in seen:
            raise ValueError(f"extends cycle at {p.name}")
        if not p.is_file():
            raise ValueError(f"extends target missing: {p.name}")
        seen.append(p)
        ext = load(p).get("extends")
        if not ext:
            return seen
        p = (p.parent / ext).resolve()


def materialize(path):
    """Flat Orca-ready map: parent keys < own keys < own sheet_overrides, repo keys stripped."""
    out = {}
    for p in reversed(chain(path)):
        d = load(p)
        out.update({k: v for k, v in d.items() if k not in REPO_KEYS})
        out.update(d.get("sheet_overrides") or {})
    return out


def is_secret_key(k):
    return k in POLICY["wipe_keys"] or re.search(POLICY["secret_key_regex"], k, re.I) is not None


def scrub(d):
    """(clean copy, names of wiped keys). Values are never returned."""
    wiped = [k for k, v in d.items() if is_secret_key(k) and v not in ("", [], None)]
    return {k: ("" if k in wiped else v) for k, v in d.items()}, wiped


def other_nozzle(d, stem=""):
    """True if the preset's name, parent or compatible printers mention a nozzle size other than policy.nozzle."""
    text = " ".join([stem, str(d.get("name", "")), str(d.get("inherits", "")), *map(str, d.get("compatible_printers") or [])])
    return any(n != POLICY["nozzle"] for n in re.findall(r"(?<![\w.])\d\.\d{1,2}(?![\w.])", text))
