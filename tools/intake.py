"""python tools/intake.py <orca user dir>   e.g. unsorted/user/<account-id>

Merges a raw OrcaSlicer user dir into the store. Idempotent.
- filament/*.json   -> filaments/<name>.json in store form (extends a _shared base, sheet temps
                       moved to sheet_overrides unless they equal the inherited value)
- filament/base/    -> vendored/filament/ (Orca's system-parent snapshots, kept as-is)
- machine/, process/ -> same paths, secrets wiped
- anything for a nozzle other than policy.json:nozzle (0.4) is skipped
Ignored: *.info, _local/ (plugin output, e.g. Spooler), sync_state, hidden dirs.
"""
import sys
from pathlib import Path

from common import POLICY, ROOT, SHEET_KEYS, REPO_KEYS, classify, dump, load, materialize, other_nozzle, scrub


def intake_filament(f, root):
    raw = load(f)
    old = raw.get("name") or f.stem
    name = POLICY["renames"].get(old, old)  # policy.json:renames keeps a renamed preset from reappearing
    raw["name"] = name
    if "filament_settings_id" in raw:
        raw["filament_settings_id"] = [name]
    dest = root / "filaments" / f"{name}.json"
    old = load(dest) if dest.exists() else {}
    cls = classify(raw)
    extends = old["extends"] if "extends" in old else (f"_shared/{cls}.json" if cls else None)
    parent = materialize(dest.parent / extends) if extends else {}
    ov = dict(old.get("sheet_overrides") or {})
    for k in SHEET_KEYS & raw.keys():
        if parent.get(k) == raw[k]:
            ov.pop(k, None)
        else:
            ov[k] = raw[k]
    new = {k: v for k, v in raw.items() if k not in SHEET_KEYS | REPO_KEYS}
    new["extends"] = extends
    if ov:
        new["sheet_overrides"] = ov
    dump(dest, new)
    return name, cls, len(ov)


def intake(src, root=ROOT):
    src, root, log = Path(src), Path(root), []
    for f in sorted(src.glob("filament/*.json")):
        if other_nozzle(load(f), f.stem):
            log.append(f"skipped (nozzle != {POLICY['nozzle']}): filament/{f.name}")
            continue
        name, cls, n = intake_filament(f, root)
        log.append(f"filament {name}: class={cls or 'other'} overrides={n}")
    for sub, dst in (("filament/base", "vendored/filament"), ("machine", "machine"), ("process", "process")):
        for f in sorted((src / sub).rglob("*.json")) if (src / sub).is_dir() else []:
            rel = f.relative_to(src / sub)
            if any(p.startswith((".", "_")) for p in rel.parts):
                continue
            if other_nozzle(load(f), f.stem):
                log.append(f"skipped (nozzle != {POLICY['nozzle']}): {sub}/{rel}")
                continue
            clean, wiped = scrub(load(f))
            dump(root / dst / rel, clean)
            log.append(f"{dst}/{rel}" + (f": wiped {', '.join(wiped)}" if wiped else ""))
    return log


if __name__ == "__main__":
    print("\n".join(intake(sys.argv[1])))
