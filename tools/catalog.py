"""Derive the compact reading index from record titles and tags."""
import argparse
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"
KINDS = {"decisions": "D", "hypotheses": "H", "experiments": "X", "research": "R"}


def records():
    ids = set()
    for folder, prefix in KINDS.items():
        for path in sorted((DOCS / folder).glob("*.md")):
            head, tags = path.read_text(encoding="utf-8").splitlines()[:2]
            uid, status, title = head.removeprefix("# ").split(" | ")
            if (uid in ids or not uid.startswith(prefix+"-") or uid != path.stem
                    or not tags.startswith("Темы: ") or not status or not title):
                raise ValueError(path)
            ids.add(uid)
            yield uid, status, title, tags[6:], path.relative_to(DOCS).as_posix()


def render():
    lines = ["# Указатель проектной памяти", "",
             "[Сейчас](NOW.md) · [Хронология](HISTORY.md) · [Добавить запись](README.md)", "",
             "| ID | Статус | Вопрос или решение | Темы |", "|---|---|---|---|"]
    for uid, status, title, tags, path in records():
        lines.append(f"| [{uid}]({path}) | {status} | {title} | {tags} |")
    return "\n".join(lines)+"\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("query", nargs="?", default="")
    parser.add_argument("--write",action="store_true")
    args = parser.parse_args()
    if args.write:
        with (DOCS/"INDEX.md").open("w",encoding="utf-8",newline="\n") as f:
            f.write(render())
    else:
        for row in records():
            if args.query.casefold() in " ".join(row).casefold():
                print(" · ".join(row))
