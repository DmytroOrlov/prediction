"""X-009. Reproduce, inspect or try new data on the last accepted language."""
import argparse
import json
from pathlib import Path

from research.transfer.storage import load
from .network import Network
from .runtime import execute, numbers, scenario


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("check", help="build one G and verify in a fresh directory")
    build.add_argument("folder", type=Path)
    build.add_argument("--base", type=Path, help="use a previously built X-008 after checking its canonical hash")
    verify = sub.add_parser("verify", help="verify the manifest and replay the saved graph without rebuilding it")
    verify.add_argument("folder", type=Path)
    compare = sub.add_parser("compare", help="verify and compare two independent builds")
    compare.add_argument("first", type=Path)
    compare.add_argument("second", type=Path)
    measurement = sub.add_parser("measure", help="explicit substitution for a reviewed definition")
    measurement.add_argument("graph", type=Path)
    measurement.add_argument("subject")
    measurement.add_argument("query", type=Path)
    for name in ("run", "try"):
        cmd = sub.add_parser(name)
        cmd.add_argument("graph", type=Path)
        cmd.add_argument("book", type=Path)
        cmd.add_argument("run")
        cmd.add_argument("--trace", action="store_true")
        if name == "try":
            cmd.add_argument("--model", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "check":
        from .checks import run
        run(args.folder, args.base)
        return
    if args.command == "verify":
        from .verification import verify_saved
        verify_saved(args.folder)
        return
    if args.command == "compare":
        from .verification import identical
        identical(args.first, args.second)
        return
    data = load(args.graph)
    if args.command == "measure":
        from .measurement import measure
        answer = measure(Network(data), args.subject, load(args.query))
        print(json.dumps(answer, indent=2, ensure_ascii=False, sort_keys=True))
        return
    if args.command == "try":
        from .compile import extend
        extend(data["facts"], load(args.model))
    trace = execute(Network(data), scenario(load(args.book), args.run))
    print(json.dumps(trace if args.trace else numbers(trace), indent=2, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, EOFError) as exc:
        raise SystemExit("X009: " + str(exc))
