import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from common import ROOT, dump, materialize  # noqa: E402
from intake import intake  # noqa: E402
from lint import lint  # noqa: E402


def w(p, d):
    dump(p, d)
    return p


class Tools(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t)
        self.root, self.src = self.t / "root", self.t / "src"
        shutil.copytree(ROOT / "filaments" / "_shared", self.root / "filaments" / "_shared")
        w(self.src / "filament" / "Foo PLA.json", {
            "name": "Foo PLA", "inherits": "Generic PLA @System",
            "textured_plate_temp": ["45"],      # equals base -> dropped
            "hot_plate_temp": ["55"]})          # no base value -> override
        w(self.src / "filament" / "Foo 0.6 PLA.json", {"name": "Foo 0.6 PLA", "inherits": "Generic PLA @MINIIS 0.6"})
        w(self.src / "filament" / "Foo TPU.json", {"name": "Foo TPU", "inherits": "Generic TPU"})
        w(self.src / "machine" / "M.json", {"name": "M", "printhost_apikey": "SECRET", "print_host": "10.0.0.1"})
        w(self.src / "_local" / "spooler" / "filament" / "x.json", {"name": "x"})
        (self.src / "filament" / "Foo PLA.info").write_text("user_id = 1")

    def test_intake_shape_secrets_idempotent(self):
        intake(self.src, self.root)
        f = self.root / "filaments" / "Foo PLA.json"
        d = json.loads(f.read_text())
        self.assertEqual(d["extends"], "_shared/PLA.json")
        self.assertNotIn("textured_plate_temp", d)
        self.assertEqual(d["sheet_overrides"], {"hot_plate_temp": ["55"]})
        self.assertIsNone(json.loads((self.root / "filaments" / "Foo TPU.json").read_text())["extends"])
        self.assertNotIn("SECRET", (self.root / "machine" / "M.json").read_text())
        self.assertFalse((self.root / "filaments" / "x.json").exists())
        self.assertFalse((self.root / "filaments" / "Foo 0.6 PLA.json").exists())
        self.assertEqual(lint(self.root), [])
        self.assertEqual(materialize(f)["cool_plate_temp"], ["50"])
        before = {p: p.read_text() for p in self.root.rglob("*.json")}
        intake(self.src, self.root)
        self.assertEqual(before, {p: p.read_text() for p in self.root.rglob("*.json")})

    def bad(self, expect, drop=(), **kw):
        for f in (self.root / "filaments").glob("*.json"):
            f.unlink()
        intake(self.src, self.root)
        f = self.root / "filaments" / "Foo PLA.json"
        d = json.loads(f.read_text())
        for k, v in kw.items():
            d[k] = v
        for k in drop:
            d.pop(k)
        dump(f, d)
        self.assertTrue(any(expect in e for e in lint(self.root)), lint(self.root))

    def test_lint_negatives(self):
        self.bad("bare sheet key", cool_plate_temp=["50"])
        self.bad("outside PLA bounds", sheet_overrides={"cool_plate_temp": ["90"]})
        self.bad("equals the inherited", sheet_overrides={"cool_plate_temp": ["50"]})
        self.bad("missing 'extends'", drop=["extends"])
        self.bad("must extend _shared/PLA", extends=None)
        self.bad("extends target missing", extends="_shared/nope.json")
        self.bad("secret field", printhost_apikey="x")
        self.bad("is not a sheet temperature", sheet_overrides={"nozzle_temperature": ["200"]})

    def test_repo_is_clean(self):
        self.assertEqual(lint(ROOT), [])


if __name__ == "__main__":
    unittest.main()
