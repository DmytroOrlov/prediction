"""End-to-end tests. Use a new directory even when the checkout contains previous exports."""
import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from . import workflow
from .isolate import RUNTIME
from .storage import load


class FullTransfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work = TemporaryDirectory()
        cls.addClassCleanup(work.cleanup)
        cls.root = Path(work.name)
        cls.out = cls.root / "export"
        workflow.build(cls.out)
        runtime = cls.root / "runtime"
        runtime.mkdir()
        for mod in (*RUNTIME, "__main__"):
            name = mod + ".py"
            shutil.copyfile(Path(__file__).with_name(name), runtime / name)
        shutil.copyfile(cls.out / "G.json.gz", cls.root / "one.gz")

    def query(self, *args):
        cmd = [sys.executable, "-B", "-E", "-S", "-m", "runtime", "query", "one.gz", *args]
        return json.loads(subprocess.check_output(cmd, cwd=self.root))

    def test_verify(self):
        workflow.verify(self.out)

    def test_registration_and_control_faults(self):
        checks = load(self.out / "checks.json")
        self.assertEqual(checks["versions"]["key_totals"], [32214, 32227])
        self.assertEqual(set(checks["versions"]["mutations"]),
                         {"target", "merge", "version", "context", "evidence", "gate"})
        self.assertEqual(checks["versions"]["automatic"], 0)
        self.assertEqual(checks["versions"]["calendar"]["grid"], 3640)
        self.assertEqual(checks["calculator"]["vectors"], 406)
        self.assertEqual(checks["versions"]["educational_predicates"], {
            "states": 1050, "level_comparisons": 1075, "metric_changes": 12742,
            "source_p95": 6760, "source_revision": 14})
        self.assertEqual(checks["holdout"]["held_ids"], 71)
        self.assertEqual(checks["transitions"]["lost"], 0)

    def test_inputs_not_overwritten(self):
        with self.assertRaises(FileExistsError):
            workflow.build(self.out)

    def test_changed_ledger_invalidates_manifest(self):
        tmp = self.root / "mutated"
        shutil.copytree(self.out, tmp)
        with (tmp / "checks.json").open("ab") as target:
            target.write(b" ")
        with self.assertRaisesRegex(ValueError, "files"):
            workflow.verify(tmp)

    def test_single_file_query(self):
        answer = self.query("E6224", "--test", "level", "--values",
                            '{"level":{"n":100,"unit":"part"}}')
        self.assertIsNone(answer["answer"]["test"])
        self.assertFalse(answer["automatic"])
        link, = self.query("L07208", "--brief")
        self.assertEqual(link["relation"]["target"], ["L/L01302"])
        self.assertEqual(link["assessment"]["permission"], "blocked")

    def test_same_period_revision(self):
        vals = {"now": {"n": "2.1", "unit": "pp"}, "base": {"n": "1.8", "unit": "pp"},
                "period": "Q1", "previous_period": "Q1", "correct_vintages": True,
                "baseline_known": "2020-04-30T00:00:00Z", "release": "2020-05-30T00:00:00Z",
                "threshold": {"n": "0.2", "unit": "pp"}}
        result = self.query("E12364", "--test", "anomaly", "--values", json.dumps(vals))
        self.assertIs(result["answer"]["candidate"], True)
        self.assertEqual(result["answer"]["signed_magnitude"], "3/10")
        self.assertNotIn("tail", result["answer"])

    def test_history(self):
        doc, = self.query("B123", "--known", "2026-12-26T02:24:49Z", "--on", "2022-02-23")
        self.assertTrue(doc["active"])
        self.assertEqual(doc["matches"], [])
        self.assertEqual(doc["tests"], {})
        old, new = self.query("B123", "--versions", "--on", "2022-02-23")
        self.assertTrue(old["active"] and not old["latest_at_cutoff"])
        self.assertTrue(new["latest_at_cutoff"] and not new["active"])
        self.assertNotIn("input", new["fact"]["roles"])

    def test_roles_and_property_lookup(self):
        doc, = self.query("L04164", "--layers")
        self.assertEqual(set(doc["fact"]["roles"]["design"]), {"spec/C321-136", "spec/P322-136"})
        address = next(key for key in doc["layers"] if "forecast_overlay" in key)
        reverse, = self.query(address)
        self.assertEqual(reverse["origins"], ["L/L04164"])
        self.assertEqual(reverse["properties"], doc["property_rows"][address])

    def test_replay(self):
        result = load(self.out / "runs.json")
        self.assertEqual(result["S3"]["deadline_at_start"], {"4": 7, "6": 5})
        self.assertEqual(result["inverse"]["estimate"]["lower_inclusive"], 2)
        self.assertEqual(result["inverse"]["estimate"]["upper_exclusive"], "11/5")
        self.assertEqual(result["S5"]["base"]["totals"]["C"], None)
        self.assertEqual([r["unserved_lower_bound"] for r in result["mixed"]], [1, 0])


if __name__ == "__main__":
    unittest.main()
