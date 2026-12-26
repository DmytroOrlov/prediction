"""Из корня: python -m dependencies"""
import argparse
import subprocess
import sys

from .core import DATA, load
from .report import compare, coverage, explain
from .scenario import deadline, r003


def main():
    parser = argparse.ArgumentParser(description="Сборка и запросы к графу поставок")
    parser.add_argument("query", nargs="?", choices=("needs", "impact"))
    parser.add_argument("node", nargs="?", help="ID объекта")
    parser.add_argument("--on", default="2023-12-20", help="дата действия ГГГГ-ММ-ДД")
    parser.add_argument("--known", help="граница знания ГГГГ-ММ-ДДTчч:мм:ссZ")
    parser.add_argument("--compare", nargs=2, metavar=("A", "B"), help="общие входы двух вариантов")
    parser.add_argument("--details", action="store_true", help="показать места, даты и URL оснований")
    args = parser.parse_args()
    if args.query and not args.node:
        parser.error("Нужен ID объекта")
    if not args.query:
        root = DATA.parents[1]
        subprocess.run([sys.executable, "tools/check.py"], cwd=root, check=True)
    reg = load()
    try:
        graph = reg.snapshot(args.on, args.known)
        print(coverage(reg))
        print(f"Действие на {args.on}. Знание: {args.known or 'последний сохранённый срез'}.")
        if args.query:
            print(explain(graph, args.node, args.query == "impact", args.details))
        else:
            print(explain(graph, "EPYC9654P", detailed=args.details))
            print(explain(graph, "ZEISS-OPT", reverse=True, detailed=args.details))
            print(compare(graph, "DELL-R6615-P", "HPE-DL345-P"))
            print("Независимость складов продавцов без данных о партиях неизвестна.")
        if args.compare:
            print(compare(graph, *args.compare))
    except (ValueError, KeyError) as error:
        parser.error(str(error))
    if not args.query:
        print("\nR-003 · синтетический пример · 14 суток")
        for label, result in [("норма", r003(normal=True)), ("общая квота", r003()),
                              ("резерв с 8", r003(8)), ("резерв с 13", r003(13))]:
            print(f"{label} · выпуск {result.output}, первый срыв "
                  f"{result.first_shortage or 'нет'}, остаток {result.remaining}")
        print(f"Срок решения — начало дня {deadline()}")


if __name__ == "__main__":
    main()
