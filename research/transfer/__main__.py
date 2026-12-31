"""Full offline experiment."""
import argparse
from pathlib import Path
from .storage import write, load


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    b.add_argument("folder", type=Path)
    b.add_argument("--variant", type=int, default=1, choices=range(1, 6))
    args = parser.parse_args()
    from .importer import generate
    args.folder.mkdir(exist_ok=False, parents=True)
    g = generate(args.folder, args.variant)
    print("G", len(g["facts"]), write(args.folder / "G.json.gz", g), flush=True)


if __name__ == "__main__":
    main()
