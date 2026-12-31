"""All code in this file runs from an empty directory with only the runtime, G and scenario."""
import os
from pathlib import Path
import sys
import _strptime  # preload before the guard
from .algebra import check, utc
from .dynamics import replay
from .reader import Graph
from .ledger import produce, render, stream
from .witness import exercise
from .storage import load, write

OUTPUTS = ("coverage.jsonl.gz", "exceptions.jsonl.gz", "ids.jsonl.gz", "matches.jsonl.gz",
           "graph-counts.json", "questions.json", "summary.json", "tables.md", "runs.json",
           "isolation.json", "witnesses.jsonl.gz", "domains.json")


def main():
    utc("2000-01-01T00:00:00Z")
    root = Path.cwd()
    read = {root / name for name in ("G.json.gz", "scenarios.json")}
    writes = {root / name for name in OUTPUTS}
    opened = set()

    def guard(event, args):
        if event == "open":
            name, mode, flags = args
            check(not isinstance(name, int), "unexpected file descriptor")
            path = Path(os.path.abspath(name))
            if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC):
                check(path in writes, "unexpected write")
            else:
                check(path in read or path in writes, "unexpected read")
                opened.add(path.name)
        if event.startswith(("subprocess.", "socket.", "os.system", "os.spawn", "os.exec")):
            raise ValueError(event)

    sys.addaudithook(guard)
    try:
        open("unavailable", "rb")
    except ValueError as exc:
        check(str(exc) == "unexpected read", exc)
    else:
        raise ValueError("unrestricted input")
    g = Graph.read(root / "G.json.gz")
    counts = g.validate()
    scenario = load(root / "scenarios.json")
    check(opened == {"G.json.gz", "scenarios.json"}, opened)
    answer = replay(g, scenario)
    with stream(root / "witnesses.jsonl.gz") as emit:
        write(root / "domains.json", exercise(g, emit))
    check(opened == {"G.json.gz", "scenarios.json"}, opened)
    write(root / "runs.json", answer)
    summary = produce(g, root)
    write(root / "summary.json", summary)
    (root / "tables.md").write_text(render(summary), encoding="utf-8")
    write(root / "isolation.json", dict(read_before_ledger=["G.json.gz", "scenarios.json"],
          later_read=sorted(opened - {"G.json.gz", "scenarios.json"}), denial=True,
          full_keys=len(g.core), elements=counts["total"], flags=["-I", "-S", "-B"]))
