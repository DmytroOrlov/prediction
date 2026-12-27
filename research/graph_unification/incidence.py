"""B. Именованная операция владеет всеми позициями, группа адресует версии участников."""
import json
from collections import defaultdict
from copy import deepcopy

from .model import Fact, check, encode, unique


class Incidence:
    name = "B"

    def __init__(self, facts):
        self.items, self.groups = [], defaultdict(list)
        for item in unique(facts):
            f = deepcopy(item)
            p = f.p.copy()
            for group in p.pop("groups", ()):
                self.groups[group].append(f.key)
            self.items.append([f.uid, f.op, f.ports, p])

    def records(self):
        members = defaultdict(list)
        for group, keys in self.groups.items():
            for key in keys:
                members[tuple(key)].append(group)
        for uid, op, args, data in self.items:
            groups = members.pop((uid, data["known"]), [])
            if groups or data.get("role") == "concept":
                data = dict(data, groups=sorted(groups))
            yield Fact(uid, op, args, data)
        check(not members, "Участник без версии")

    def dump(self):
        return encode([self.items, self.groups])

    @classmethod
    def load(cls, content):
        result = cls([])
        result.items, result.groups = json.loads(content)
        return result

    def counts(self):
        return dict(items=len(self.items), groups=len(self.groups),
                    memberships=sum(map(len, self.groups.values())),
                    ports=sum(len(t) if role == "user" else 1 for _, _, args, _ in self.items
                              for role, t in args.items()),
                    sources=sum(op == "needs" for _, op, _, _ in self.items))


class Keyed:
    """C. Участник знает все ключи группы. Производный индекс строится после среза."""
    name = "C"

    def __init__(self, facts):
        self.items = deepcopy([[f.uid, f.op, f.ports, f.p] for f in unique(facts)])

    def records(self):
        for row in self.items:
            yield Fact(*row)

    def dump(self):
        return encode(self.items)

    @classmethod
    def load(cls, content):
        result = cls([])
        result.items = json.loads(content)
        return result

    def counts(self):
        return dict(items=len(self.items), groups=0,
                    memberships=sum(len(p.get("groups", ())) for _, _, _, p in self.items),
                    ports=sum(len(t) if role == "user" else 1 for _, _, args, _ in self.items
                              for role, t in args.items()),
                    sources=sum(op == "needs" for _, op, _, _ in self.items))
