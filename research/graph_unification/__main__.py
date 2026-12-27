"""Одна офлайн-команда из корня проекта. Запись подробной ведомости необязательна."""
import argparse
import json
import sys
import unittest
from pathlib import Path

from . import test_isolated, test_trials
from .actors import Actors
from .incidence import Compact, Incidence, Keyed
from .audit import audit

VARIANTS = [Actors, Incidence, Keyed, Compact]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="новый каталог для ведомости по каждой версии ID")
    args = parser.parse_args()
    folder = Path(__file__).resolve().parent
    suite = unittest.defaultTestLoader.discover(str(folder), top_level_dir=str(folder.parents[1]))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful() or result.skipped:
        return 1
    data, rows = test_trials.source()
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        test_isolated.save_mixed(args.out)
    for cls in VARIANTS:
        graph = cls(rows)
        print(cls.name, "байт JSON", len(graph.dump().encode()), json.dumps(graph.counts(), sort_keys=True))
    records = tuple(graph.records())
    if args.out:
        with (args.out / "coverage.csv").open("w", newline="", encoding="utf-8") as file:
            report = audit(data, records, file)
    else:
        report = audit(data, records)
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
