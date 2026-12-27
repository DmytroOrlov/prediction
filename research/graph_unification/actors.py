"""A. Запись у владельца, локальные поля и действия, по дуге на потребителя."""
import json
from collections import defaultdict
from copy import deepcopy

from .model import Fact, WITH_RESULT, check, encode, shape, unique


class Actors:
    name = "A"

    def __init__(self, facts):
        self.objects = defaultdict(list)
        self.headers = []
        self.edges = defaultdict(list)
        for item in unique(facts):
            f = deepcopy(item)
            shape(f)
            if f.op == "needs":
                self.headers.append([f.uid, f.p])
                for user in f.ports["user"]:
                    self.edges[user].append([f.uid, f.p["known"], f.ports["input"]])
                continue
            spec = WITH_RESULT[f.op]
            owner = f.ports[next(iter(spec))] if spec else f.uid
            local = [f.ports[k] for k in list(spec)[1:]]
            self.objects[owner].append([f.uid, f.op, local, f.p])

    def records(self):
        for owner, actions in self.objects.items():
            for uid, op, args, data in actions:
                names = WITH_RESULT[op]
                check(len(args) == max(0, len(names) - 1), uid)
                yield Fact(uid, op, dict(zip(names, [owner, *args])), data)
        ends = defaultdict(list)
        for user, edges in self.edges.items():
            for key, stamp, source in edges:
                ends[key, stamp].append((user, source))
        for uid, data in self.headers:
            rows = ends.pop((uid, data["known"]), [])
            check(len({src for _, src in rows}) == 1, f"Разные источники {uid}")
            yield Fact(uid, "needs", dict(user=sorted(u for u, _ in rows), input=rows[0][1]), data)
        check(not ends, "Дуга без заголовка")

    def dump(self):
        return encode([self.objects, self.headers, self.edges])

    @classmethod
    def load(cls, content):
        result = cls([])
        result.objects, result.headers, result.edges = json.loads(content)
        return result

    def counts(self):
        return dict(owners=len(self.objects), local=sum(map(len, self.objects.values())),
                    headers=len(self.headers), edges=sum(map(len, self.edges.values())))
