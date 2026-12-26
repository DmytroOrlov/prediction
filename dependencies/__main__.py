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
    parser.add_argument("--on", help="дата действия ГГГГ-ММ-ДД")
    parser.add_argument("--known", help="граница знания ГГГГ-ММ-ДДTчч:мм:ссZ")
    parser.add_argument("--compare", nargs=2, metavar=("A", "B"), help="общие входы двух вариантов")
    parser.add_argument("--details", action="store_true", help="показать места, даты и URL оснований")
    args = parser.parse_args()
    if args.query and not args.node:
        parser.error("Нужен ID объекта")
    if args.compare and not args.query:
        parser.error("Для сравнения укажите запрос needs или impact и ID объекта")
    if not args.query:
        root = DATA.parents[1]
        subprocess.run([sys.executable, "tools/check.py"], cwd=root, check=True)
    reg = load()
    try:
        day = args.on or "2023-12-20"
        graph = reg.snapshot(day, args.known)
        print(coverage(reg, args.known))
        print(f"Получено к {args.known}." if args.known else "Ретроспектива по всем сохранённым данным.")
        print(f"Действие на {day}.")
        if args.query:
            print(explain(graph, args.node, args.query == "impact", args.details))
        else:
            print(explain(graph, "EPYC9654P", detailed=args.details))
            other_day = args.on or "2021-11-03"
            second = reg.snapshot(other_day, args.known)
            print(f"\nДействие на {other_day}.")
            print(explain(second, "CF-CO2", reverse=True, detailed=args.details))
            print(compare(second, "AL-UK", "NIP-UK"))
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
