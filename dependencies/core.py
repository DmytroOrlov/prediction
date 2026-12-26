"""Реестр ограничений и срез подтверждённых путей. Только стандартная библиотека."""
import csv
import json
from collections import defaultdict, namedtuple
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlparse

DATA = Path(__file__).parent / "data"
IDENTITY = ("sector", "family", "product", "stage", "scope")
RECORD = {"id", *IDENTITY, "status", "since", "until", "use", "limit", "check", "evidence"}
ENDS = {"consumers", "source"}
OBJECT = {"label", "role"}
REFERENCE = {"id", "origin", "kind", "published", "retrieved", "url", "title"}
PathResult = namedtuple("PathResult", "nodes facts")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def filled(value):
    return isinstance(value, str) and bool(value.strip())


def day(value):
    require(filled(value) and date.fromisoformat(value).isoformat() == value,
            f"Некорректная дата {value}")
    return value


def utc(value):
    require(filled(value) and len(value) == 20 and value.endswith("Z"),
            f"Нужна метка UTC с секундами: {value}")
    datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    return value


def unique_keys(items):
    result = {}
    for key, value in items:
        require(key not in result, f"Дубль ключа {key}")
        result[key] = value
    return result


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)


def references(path=DATA / "sources.csv"):
    with path.open(encoding="utf-8", newline="") as stream:
        return unique_keys((r["id"], r) for r in csv.DictReader(stream))


def check_references(refs):
    urls = set()
    for key, ref in refs.items():
        require(set(ref) == REFERENCE and key == ref["id"] and
                all(filled(ref[f]) for f in REFERENCE - {"published"}), f"{key}: поля источника")
        url = urlparse(ref["url"])
        require(url.scheme in ("https", "http") and url.hostname and not url.username
                and ref["url"] not in urls, f"{key}: URL или дубль")
        urls.add(ref["url"])
        require(ref["kind"] in ("primary", "analysis"), f"{key}: тип основания")
        received = utc(ref["retrieved"])
        # У неполной даты сравниваем только известную часть. Время знания берём по получению.
        pub = ref["published"]
        require(isinstance(pub, str) and len(pub) in (0, 4, 7, 10), f"{key}: дата публикации")
        if pub:
            day(pub + {4: "-01-01", 7: "-01", 10: ""}[len(pub)])
            require(pub <= received[:len(pub)], f"{key}: публикация позже получения")


class Registry:
    def __init__(self, refs=None, *, synthetic=False):
        self.refs = {} if refs is None else refs
        check_references(self.refs)
        self.synthetic = synthetic
        self.objects = {}
        self.versions = {}

    def _validate(self, r, objects):
        key = r.get("id")
        require(RECORD <= r.keys() and r.keys() <= RECORD | ENDS | {"recorded"}
                and all(filled(r[f]) for f in RECORD - {"evidence"}), f"{key}: поля ограничения")
        require(day(r["since"]) < day(r["until"]), f"{key}: пустой или обратный период")
        evidence = r["evidence"]
        require(isinstance(evidence, dict), f"{key}: формат оснований")
        if self.synthetic:
            require(r["status"] == "test" and not evidence, f"{key}: требуется тестовое происхождение")
            known = utc(r.get("recorded"))
        else:
            require(r["status"] in ("confirmed", "candidate", "narrowed"), f"{key}: статус")
            require(evidence and all(k in self.refs and filled(v) for k, v in evidence.items()),
                    f"{key}: неизвестное основание или нет места в источнике")
            sources = [self.refs[k] for k in evidence]
            latest = max(s["retrieved"] for s in sources)
            known = utc(r.get("recorded", latest))
            require(known >= latest, f"{key}: запись до получения оснований")
            if r["status"] == "confirmed":
                require(len({s["origin"] for s in sources}) >= 2
                        and any(s["kind"] == "primary" for s in sources),
                        f"{key}: нужны два происхождения, включая первичное")
        if r["status"] in ("confirmed", "test"):
            consumers, source = r.get("consumers"), r.get("source")
            require(filled(source) and source in objects and isinstance(consumers, list)
                    and consumers and all(filled(k) and k != source and k in objects
                                          and objects[k]["role"] == "process" for k in consumers)
                    and len(consumers) == len(set(consumers)), f"{key}: недопустимые концы")
        else:
            require(not (r.keys() & ENDS), f"{key}: нет допуска в граф")
        return known

    def add(self, batch):
        """Принять всю партию или оставить прежнее состояние. Повторный импорт идемпотентен."""
        objects, versions = self.objects.copy(), self.versions.copy()
        for key, obj in batch["objects"].items():
            require(filled(key) and set(obj) == OBJECT and filled(obj["label"])
                    and obj["role"] in ("process", "resource"), f"{key}: объект")
            require(objects.setdefault(key, obj) == obj, f"{key}: смена смысла объекта")
        local = set()
        identities = {}
        for (key, _), r in versions.items():
            identities[tuple(r[f] for f in IDENTITY)] = key
        for r in batch["records"]:
            when = self._validate(r, objects)
            uid = r["id"]
            identity = tuple(r[f] for f in IDENTITY)
            require(identities.setdefault(identity, uid) == uid, f"{uid}: дубль ограничения")
            rev = uid, when
            require(rev not in local and versions.setdefault(rev, r) == r, f"{uid}: дубль версии")
            local.add(rev)
        self.objects, self.versions = objects, versions
        return self

    def records(self, known=None):
        """Последнее доступное сообщение по ID до отсечения по дню действия."""
        if known is not None:
            utc(known)
        rows = {}
        for (uid, when), r in sorted(self.versions.items()):
            if known is None or when <= known:
                rows[uid] = r
        return rows

    def snapshot(self, on, known=None):
        day(on)
        facts = {uid: r for uid, r in self.records(known).items()
                 if r["status"] in ("confirmed", "test") and r["since"] <= on < r["until"]}
        return Snapshot(self.objects, facts, self.refs)


def load(paths=None):
    reg = Registry(references())
    for path in sorted((DATA / "batches").glob("*.json")) if paths is None else paths:
        reg.add(read_json(path))
    return reg


class Snapshot:
    def __init__(self, objects, facts, refs):
        self.objects, self.facts, self.refs = objects, facts, refs
        self.forward, self.reverse = defaultdict(list), defaultdict(list)
        for key, r in facts.items():
            for consumer in r["consumers"]:
                source = r["source"]
                self.forward[consumer].append((source, key))
                self.reverse[source].append((consumer, key))

    def paths(self, start, reverse=False):
        """Все простые пути, в том числе к промежуточным процессам."""
        require(start in self.objects, f"Неизвестный объект {start}")
        index = self.reverse if reverse else self.forward
        stack = [PathResult((start,), ())]
        while stack:
            path = stack.pop()
            for node, fact in index.get(path.nodes[-1], ()):
                if node not in path.nodes:
                    result = PathResult(path.nodes + (node,), path.facts + (fact,))
                    yield result
                    stack.append(result)

    def common(self, left, right):
        """Общие входы. Пустое пересечение само по себе не доказывает независимость."""
        def upstream(node):
            return {node} | {p.nodes[-1] for p in self.paths(node)}
        return sorted(upstream(left) & upstream(right))

    def available(self, line, stage, quotas):
        """Однородная группа: прямая квота или продавцы с одним уровнем источников.

        Квота задаётся на доступный независимый пул, в одинаковых единицах и на один срок.
        Функция не оценивает мощности фабрик по описательным путям.
        """
        pools = set()
        for seller, key in self.forward.get(line, ()):
            if self.facts[key]["stage"] != stage:
                continue
            if self.objects[seller]["role"] == "resource":
                pools.add(seller)
                continue
            inputs = self.forward.get(seller, ())
            if len({self.facts[k]["stage"] for _, k in inputs}) != 1:
                return None
            for source, _ in inputs:
                if self.objects[source]["role"] != "resource":
                    return None
                pools.add(source)
        if not pools or any(quotas.get(k) is None for k in pools):
            return None
        require(all(type(quotas[k]) is int and quotas[k] >= 0 for k in pools), "Неверная квота")
        return sum(quotas[k] for k in pools)


def kits(capacity, needs, stock):
    """Максимальное целое число комплектов с учётом всех обязательных групп."""
    require(type(capacity) is int and capacity >= 0 and needs and
            all(type(n) is int and n > 0 for n in needs.values()), "Мощность или норма")
    if any(stock.get(k) is None for k in needs):
        return None
    require(all(type(stock[k]) is int and stock[k] >= 0 for k in needs), "Остаток")
    return min(capacity, min(stock[k] // n for k, n in needs.items()))
