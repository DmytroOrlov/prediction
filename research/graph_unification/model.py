"""Общий контракт проверяемых вопросов. Без импорта старых моделей и чтения файлов."""
import json
from collections import defaultdict, deque
from dataclasses import dataclass, replace
from datetime import date, datetime

SNAPSHOT = "2026-12-26T23:59:59Z"
HYPOTHESIS = "HYPOTHESIS_ONLY"
BLOCKED = "BLOCK_PENDING_TEST"
LINKS = {"cause", "signal", "modify", "feedback", "conflict"}
SYNTHETIC = "учебное"


def check(ok, why):
    if not ok:
        raise ValueError(why)


def utc(stamp):
    check(isinstance(stamp, str) and len(stamp) == 20 and stamp.endswith("Z"), "Нужна метка UTC")
    datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")
    return stamp


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


@dataclass(frozen=True)
class Fact:
    """Одна версия. ports содержит ID, для множественной роли user — список ID."""
    uid: str
    op: str
    ports: dict
    p: dict

    @property
    def key(self):
        return self.uid, self.p["known"]

    def refs(self):
        for name, value in self.ports.items():
            yield from value if name == "user" else (value,)
        yield from self.p.get("evidence", {})

    def revise(self, **params):
        return replace(self, p={**self.p, **params})


def sample(uid, op, **ports):
    """Только явный синтетический сценарий, отдельно от знаний на дату."""
    return Fact(uid, op, ports, dict(known=SNAPSHOT, origin=SYNTHETIC))


def unique(facts):
    seen = {}
    for row in facts:
        check(seen.setdefault(row.key, row) == row, f"Конфликт версий {row.uid}")
    return seen.values()


# У всех операторов фиксированная арность, кроме множества пользователей needs.
# Роли входа и результата различны даже при совпадающем адресе.
SIGNATURES = {
    "ref": {}, "open": {},
    "value": {"owner": "ref"},
    "geo": {"part": "ref", "whole": "ref"},
    "needs": {"user": "ref", "input": "ref"},
    "cause": {"x": "ref", "y": "ref"},
    "signal": {"x": "ref", "y": "ref"},
    "feedback": {"x": "ref", "y": "ref"},
    "conflict": {"left": "ref", "right": "ref"},
    "modify": {"state": "ref", "target": "cause"},
    "episode": {"pattern": "ref"},
    "report": {"about": "episode"},
    "question": {"event": "episode", "at": "ref", "concept": "ref"},
    "effect": {"on": "ref", "event": "episode"},
    "pool": {"at": "ref"},
    "order": {"to": "value", "via": "ref"},
    "job": {"stock": "value", "out": "value"},
    "difference": {"out": "value", "a": "value", "b": "value"},
}


# В A–C ещё хранится избыточный адрес результата.
WITH_RESULT = {**SIGNATURES, "modify": {**SIGNATURES["modify"], "y": "ref"}}


def shape(f):
    check(f.op in SIGNATURES, "Неизвестный оператор")
    spec = (WITH_RESULT if "y" in f.ports else SIGNATURES)[f.op]
    check(f.uid and f.ports.keys() == spec.keys() and f.p.get("origin"), f.uid)
    return spec


def validate(rows):
    for uid, f in rows.items():
        spec = shape(f)
        groups = f.p.get("groups", [])
        check(isinstance(groups, list) and all(isinstance(k, str) and k for k in groups)
              and len(groups) == len(set(groups)), uid)
        for key, target in f.ports.items():
            refs = target if key == "user" else [target]
            check(isinstance(refs, list) and refs and len(refs) == len(set(refs)), uid)
            check(all(k in rows and rows[k].op == spec[key] for k in refs), uid)
        if f.op == "value":
            check(f.p.get("unit") and f.p.get("time") in ("memory", "step", "instant"), uid)
        if f.op in LINKS:
            check(f.p["status"] == HYPOTHESIS and f.p["policy"] == BLOCKED, uid)
            if f.op == "modify" and "y" in f.ports:
                check(rows[f.ports["target"]].ports["y"] == f.ports["y"], uid)
        if f.op == "needs":
            check(f.p["status"] in ("confirmed", "test") and
                  f.ports["input"] not in f.ports["user"], uid)
            if f.p["status"] == "test":
                check(f.p["origin"] == SYNTHETIC, uid)
            if f.p["status"] == "confirmed":
                check(all(rows[u].p["role"] == "process" for u in f.ports["user"]), uid)
        if f.op == "open":
            check(f.p["status"] in ("candidate", "narrowed"), uid)
        if f.op in ("needs", "open") and f.p["status"] != "test":
            evidence = [rows[k].p for k in f.p["evidence"]]
            check(evidence and all(r["role"] == "document" and r["known"] <= f.p["known"]
                                   for r in evidence), uid)
            if f.op == "needs":
                check(len({r["publisher"] for r in evidence}) >= 2 and
                      any(r["kind"] == "primary" for r in evidence), uid)
        if f.op in ("job", "order", "effect", "pool", "difference"):
            check(f.p["origin"] == SYNTHETIC and "status" not in f.p and "policy" not in f.p, uid)


def visible(records, known, on=None):
    """Версии выбираются прежде фильтра действия. Отсутствие знания транзитивно."""
    utc(known)
    if on is not None:
        check(date.fromisoformat(on).isoformat() == on, "Дата действия")
    latest = {}
    stamps = set()
    for f in unique(records):
        if f.key[1] not in stamps:
            stamps.add(utc(f.key[1]))
        if "since" in f.p or "until" in f.p:
            check(date.fromisoformat(f.p["since"]) < date.fromisoformat(f.p["until"]), f.uid)
        if f.key[1] <= known and (f.uid not in latest or latest[f.uid].key < f.key):
            latest[f.uid] = f
    ready = {k: f for k, f in latest.items()
             if on is None or "since" not in f.p or f.p["since"] <= on < f.p["until"]}
    # Из уже зарегистрированного документа известны его участники по ID.
    # Их имена и роль источника из более позднего словаря не читаем.
    anonymous = {}
    for f in ready.values():
        if f.op != "needs" or f.p.get("status") != "confirmed":
            continue
        if not f.p.get("evidence") or not f.p["evidence"].keys() <= ready.keys():
            continue
        anonymous.setdefault(f.ports["input"], "endpoint")
        for user in f.ports["user"]:
            anonymous[user] = "process"
    for uid, role in anonymous.items():
        if uid not in ready:
            ready[uid] = Fact(uid, "ref", {}, dict(known=known, origin="из документа", role=role))
    # Оставляем замкнутый срез. Ссылки на будущие версии не дают подсказок.
    users, absent = defaultdict(list), deque()
    for k, f in ready.items():
        for ref in f.refs():
            if ref not in ready:
                absent.append(k)
            else:
                users[ref].append(k)
    while absent:
        key = absent.popleft()
        if ready.pop(key, None) is not None:
            absent.extend(users[key])
    return ready


class View:
    """Одноразовые индексы среза. Ни один индекс не редактируется вручную."""
    def __init__(self, records, on, known=SNAPSHOT):
        self.on, self.known = on, known
        self.rows = visible(records, known, on)
        validate(self.rows)
        self.by_op = defaultdict(list)
        self.up, self.down = defaultdict(list), defaultdict(list)
        self.related, self.members = defaultdict(list), defaultdict(set)
        for item in self.rows.values():
            self.by_op[item.op].append(item)
            for group in item.p.get("groups", ()):
                self.members[group].add(item.uid)
            if item.op == "needs":
                source = item.ports["input"]
                for user in item.ports["user"]:
                    self.up[user].append((source, item.uid))
                    self.down[source].append((user, item.uid))
            elif item.op == "order":
                # Структура допустимой заявки выводится из того же механизма.
                user = self.rows[item.ports["to"]].ports["owner"]
                source = item.ports["via"]
                self.up[user].append((source, item.uid))
                self.down[source].append((user, item.uid))
            elif item.op in LINKS or item.op == "geo":
                for role, endpoint in item.ports.items():
                    self.related[endpoint, item.op, role].append(item.uid)

    def walk(self, uid, reverse=False, stop=()):
        """Один кратчайший свидетель на достигнутый адрес, в том числе в цикле."""
        index = self.down if reverse else self.up
        todo, visited = deque([uid]), {uid}
        while todo:
            start = todo.popleft()
            if start in stop:
                continue
            for other, via in sorted(index.get(start, ())):
                if other not in visited:
                    visited.add(other)
                    todo.append(other)
                    yield start, other, via

    def upstream(self, uid):
        return {v for _, v, _ in self.walk(uid)}

    def common(self, left, right):
        if left not in self.rows or right not in self.rows:
            return set()
        return ({left} | self.upstream(left)) & ({right} | self.upstream(right))

    def links(self, uid, op, role):
        if (op, role) == ("modify", "y"):
            return {m for cause in self.links(uid, "cause", "y")
                    for m in self.links(cause, "modify", "target")}
        return set(self.related.get((uid, op, role), ()))

    def projected(self, row):
        if row.op == "modify":
            result = self.rows[row.ports["target"]].ports["y"]
            return replace(row, ports=dict(row.ports, y=result))
        return row

    def possible(self, uid):
        return {self.rows[key].ports["y"] for key in self.links(uid, "cause", "x")}

    def conflicts(self, uid):
        return {self.rows[k].ports[other] for role, other in (("left", "right"), ("right", "left"))
                for k in self.links(uid, "conflict", role)}

    def trace(self, episode):
        """Вопросы к каталогу и местные пути. Ни один путь не активирует эффект."""
        topics = {self.rows[episode].ports["pattern"]}
        places = set()
        for q in self.by_op["question"]:
            if q.ports["event"] == episode:
                topics.add(q.ports["concept"])
                places.add(q.ports["at"])
        places.update(f.ports["on"] for f in self.by_op["effect"] if f.ports["event"] == episode)
        exposed = {v for site in places for _, v, _ in self.walk(site, reverse=True)}
        return {y for x in topics for y in self.possible(x)}, exposed

    def availability(self, uid, *, ended=False):
        """Возможные состояния конкретного права. Подтверждение и объём различны."""
        check(type(ended) is bool, "Нужно явное основание прекращения")
        fact = self.rows.get(uid)
        if fact and fact.op == "needs" and fact.p["status"] == "confirmed":
            check(not ended, "Противоречивые основания")
            return (True,)
        return (False,) if ended else (False, True)

    def alternatives(self, stock):
        return {r.ports["via"] for r in self.by_op["order"] if r.ports["to"] == stock}
