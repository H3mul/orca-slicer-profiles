# orca-slicer-profiles

Git-backed store for my OrcaSlicer user presets. Orca saves flat, copy-pasted presets; this repo keeps them
as small deltas on a shared base so one edit (e.g. a new bed sheet) reaches every filament.

## Layout

```
filaments/_shared/PLA.json, PETG.json   global per-class bases (bed temps per sheet)
filaments/<Preset Name>.json            store-form preset: a delta that `extends` a base
vendored/filament/                      Orca's system-parent snapshots (from user/filament/base), as-is
machine/, process/                      printer / process presets, secrets wiped
policy.json                             sheet keys, bed-temp bounds, secret rules
tools/                                  intake.py, lint.py, materialize.py  (stdlib Python)
unsorted/                               raw Orca `user` dir inbox. Git-ignored: it contains secrets
```

## Inheritance flow

Orca has one `inherits` (a system preset) and no multiple inheritance, so the repo adds its own store-only
`extends`. Precedence, lowest to highest:

```
Orca system preset            "inherits": "Snapmaker PLA SnapSpeed @U1"   (resolved by Orca)
< _shared/PLA.json            global base: sheet temps for every PLA
< <vendor>.json               vendor delta: only what differs from the system preset, no sheet temps
< <vendor-colour>.json        optional per-filament delta (extends the vendor file)
< sheet_overrides             deliberate per-sheet exceptions, in any of the files above
```

`tools/materialize.py` flattens each chain into a plain Orca preset in `build/` (`extends` and
`sheet_overrides` removed; `inherits` kept, so system updates and AMS `filament_id` matching still work).
The materialized file's own keys beat the system parent, so the global base overrides the system's sheet temps
without copying the system preset.

### Bed sheets

| Sheet | Orca key | Global base |
|---|---|---|
| Textured PEI (current) | `textured_plate_temp` | PLA 45, PETG 60 (initial layer 45 / 65) |
| Smooth cool plate: BIQU CryoGrip Pro Glacier | `cool_plate_temp` | PLA 50, PETG 68 (allowed 45-55 / 60-75) |

- **Change the temp for every PLA/PETG on a sheet:** edit `filaments/_shared/PLA.json` or `PETG.json`.
- **A vendor or one filament needs a different temp on a sheet:** add it under `sheet_overrides` in that file
  (absolute value, so it pins that sheet and ignores later global changes):
  ```json
  { "extends": "_shared/PLA.json", "sheet_overrides": { "cool_plate_temp": ["52"], "cool_plate_temp_initial_layer": ["52"] } }
  ```
- **A new sheet:** add its keys to the `_shared` bases and to `bounds` in `policy.json`.
- Other sheets (`hot`, `eng`, `supertack`, `textured_cool`) inherit from the system preset until a base sets them.

## Intake

```
python3 tools/intake.py unsorted/user/<account-id>
python3 tools/lint.py
```

Intake is idempotent and merges, it never deletes. For each `filament/*.json` it picks the class (PLA/PETG from
`filament_type`, name or system parent), sets `extends`, and moves sheet temps into `sheet_overrides` unless they
equal the inherited value. A preset saved by Orca from a materialized file round-trips: values equal to the base
disappear, changed ones become overrides. Presets for any nozzle other than `policy.json:nozzle` (0.4) are skipped, judged by the size in the name, system parent or compatible printers; generic presets with no size are kept. Machine and process presets get secrets wiped. `*.info`, `_local/`
(Spooler's generated bundle), `sync_state` and hidden dirs are ignored.

## Adding a new filament

1. **Orca:** copy the closest existing preset (Save as copy) and name it `<Vendor> <Filament> <Plastic>`, e.g.
   `Acme Silk PLA`. The name is the repo file name. Set temps, density and diameter from the Spoolman record and
   change only what differs.
2. **Ingest just that file** (intake overwrites same-named store files, so don't point it at the whole Orca dir):
   ```
   mkdir -p unsorted/new/filament
   cp "<orca user dir>/filament/Acme Silk PLA.json" unsorted/new/filament/
   python3 tools/intake.py unsorted/new
   python3 tools/lint.py
   ```
3. Review `git diff` and commit. Intake sets `extends` and keeps only sheet-temp differences as `sheet_overrides`;
   other keys from the copy are stored as-is (no general key dedupe yet).
4. **Deploy back:** `python3 tools/materialize.py`, then copy `build/` into Orca's user dir (see Manual deploy).

## Lint (CI, every push and PR)

`tools/lint.py` fails on:
- `extends` missing, target missing, or a cycle; a PLA/PETG preset that doesn't end at its own `_shared` base;
  `name` differing from the file name
- a bare sheet temp key outside `_shared/` (must be in `sheet_overrides`); an override that equals the inherited
  value; an override that isn't a sheet key
- materialized sheet temps non-numeric or outside `policy.json` bounds (initial layer may exceed by 10)
- a secret-looking field (`print_host`, `*apikey*`, `*password*`, `*token*`, ...) that isn't empty; non-JSON stray files
  (e.g. `.info`)

`python3 -m unittest discover -s tests` covers intake and the lint rules, and runs lint on the repo.

## Manual deploy to Orca

```
python3 tools/materialize.py            # filaments only; add --machine for machine/process presets
```

`build/` mirrors an Orca `user/<account-id>` dir: `filament/*.json` (flat, with `extends`/`sheet_overrides` resolved)
and `filament/base/` (vendored system parents). To deploy:
1. Close Orca and back up `user/<account-id>` (Orca: Help > Show Configuration Folder).
2. Copy the contents of `build/` into `user/<account-id>/`, overwriting; start Orca.
3. Machine presets ship with blank host/API key, so skip `--machine` unless you re-enter them. Copying them over
   a configured printer erases its host and key.

`.info` files are not produced; Orca is expected to create them on load (not yet verified on a real install).
If you use OrcaCloud sync, a manual copy can conflict with it. Spooler's `_local/` bundle is never touched.

## Secrets

Intake blanks `print_host`, `print_host_webui`, `printhost_apikey`, `printhost_password`, `printhost_user`,
`printhost_cafile`, and any key matching `policy.json:secret_key_regex`. Extend those lists if Orca adds fields.
Re-sending to a printer needs the host and key re-entered locally after syncing a machine preset.

## Spooler (Spoolman) plugin

Spooler writes one standalone preset per Spoolman filament (so each colour becomes its own copy) into
`user/<account>/_local/spooler/`. Don't ingest those. To make every colour use one preset: in Spoolman set the
text extra field `orca_filament_preset` on the filament (or spool; the spool wins) to the exact name of the
materialized user preset, e.g. `Snapmaker SnapSpeed PLA`. Spooler then generates nothing for that
filament on printers the preset fits and uses your preset for Load Printer Filaments / Keep Slots Synced. The
target must be a normal user preset (names starting with `_local/` are rejected). Colour still comes from Spoolman.
