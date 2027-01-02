"""Check the full artifact set, including inputs and canonical uncompressed checksums."""
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from research.transfer.algebra import check
from research.transfer.storage import digest, index, load
from .compile import BASE, HERE


FILES = {"G.json.gz", "requests.json", "results.json", "traces.json.gz", "mutations.json.gz",
         "comparison.json", "transmission.json", "sources.json", "audit.json", "revisions.json",
         "runs.csv", "sources.csv", "paths.md"}


def contract():
    from research.transfer.workflow import contract as original
    root = HERE.parents[1]
    review = root / "docs/simulation/transfer/review"
    items = [review / "X008_observations.json", review / "X008_candidates.csv", root / "docs/experiments/X-009.md"]
    for pattern in ("*.py", "*.json", "cases/*/*.json", "measurements/*.json", "probes/*.py",
                    "probes/*.json", "probes/*.txt"):
        items.extend(HERE.glob(pattern))
    return {**original(), **{p.relative_to(root).as_posix(): digest(p.read_bytes()) for p in sorted(items)}}


def manifest(folder):
    items = index(folder)
    check(items.keys() == FILES, ("wrong file set", sorted(FILES ^ items.keys())))
    return dict(schema="X009/1", baseline=BASE, graph=items["G.json.gz"]["canonical"],
                inputs=contract(), files=items)


def validated(folder):
    saved = load(folder / "manifest.json")
    check(saved == manifest(folder), ("file, input or implementation changed", str(folder)))
    return saved


def identical(first, second):
    check(not first.samefile(second), "independent directories required")
    a, b = validated(first), validated(second)
    check(a["inputs"] == b["inputs"] and a["baseline"] == b["baseline"], "different inputs")
    for name in sorted(FILES):
        x, y = a["files"][name], b["files"][name]
        check(x.get("canonical", x["sha256"]) == y.get("canonical", y["sha256"]), ("different payload", name))
    same = (first / "manifest.json").read_bytes() == (second / "manifest.json").read_bytes()
    print(len(FILES), "identical payloads, byte-identical manifests:", same, "G", a["graph"])


def verify_saved(folder):
    from .checks import check_graph
    saved = validated(folder)
    with TemporaryDirectory() as tmp:
        repeat = Path(tmp)
        shutil.copyfile(folder / "G.json.gz", repeat / "G.json.gz")
        check_graph(repeat, saved["graph"])
        identical(folder, repeat)
