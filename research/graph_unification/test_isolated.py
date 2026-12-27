"""Проверка из чистого временного каталога без графов, импортёра и контролей."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from . import examples as ex
from .actors import Actors
from .incidence import Compact
from .model import View
from .test_trials import source


def save_mixed(folder):
    fragment = ex.billingham(View(source()[1], ex.ON))
    for backend in (Actors, Compact):
        file = folder / ("mixed-" + backend.name + ".json")
        file.write_text(backend(fragment).dump(), encoding="utf-8")


class Isolated(unittest.TestCase):
    def test_from_file(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            save_mixed(folder)
            package = folder / "experiment"
            package.mkdir()
            for name in ("__init__", "actors", "incidence", "model", "dynamics", "examples", "replay"):
                shutil.copyfile(Path(__file__).with_name(name + ".py"), package / (name + ".py"))
            script = ("import sys; sys.path.insert(0, '.'); "
                      "from experiment.replay import isolated; isolated()")
            results = []
            for name in ("A", "D"):
                result = subprocess.run(
                    [sys.executable, "-I", "-B", "-c", script, name, f"mixed-{name}.json"],
                    cwd=folder, stdout=subprocess.PIPE, check=True, timeout=30)
                answers = json.loads(result.stdout)
                self.assertEqual(answers["common"], ["CF-CO2", "CF-GAS", "CF-NH3"])
                self.assertEqual(answers["dependencies"], ["AL-UK", *answers["common"]])
                self.assertEqual(answers["alternatives"], ["NIP-RES", "NIP-UK"])
                self.assertEqual(answers["possible"], ["E2130"])
                cases = answers["runs"]
                self.assertEqual([r["output"] for r in cases], [42, 60, 52, 42])
                self.assertEqual([r["common"] for r in cases], [answers["common"], [],
                                                               answers["common"], answers["common"]])
                self.assertEqual(cases[0], cases[-1])
                results.append(answers)
            self.assertEqual(*results)
