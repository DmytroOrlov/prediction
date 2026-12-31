"""Read only the saved G. No source reader, NLP, policy table by ID or second network."""
from collections import defaultdict, Counter, deque
from datetime import date, timedelta
from .algebra import check, utc, validate, evaluate, calendar_months
from .storage import load, stamp

CORE = ("E", "L", "B", "geo", "place", "ref", "georef", "doc", "object")
LINKS = ("cause", "signal", "feedback", "modify", "conflict")
TYPES = {"ref": "R", "template": "X_template", "value": "X"}
ROLES = {"cause": {"x": "E", "y": "E"}, "signal": {"x": "E", "y": "E"},
         "feedback": {"x": "E", "y": "E"}, "conflict": {"left": "E", "right": "E"},
         "modify": {"state": "E", "target": "L"}, "geo": {"part": "place", "whole": "place"},
         "needs": {"input": "object", "user": "object"}, "open": {},
         "template": {"definition": "E"}, "ref": {}, "match": {"case": "object B", "concept": "E place"},
         "bind": {"subject": "E L B"}}

# Context roles are additional typed references, separate from the original D ports.
ATTACHMENTS = {
    "E": {"scope": "scope", "place": "place", "opposite": "E", "scenario": "family E",
          "family": "family", "evidence": "ref"},
    "L": {"evidence": "ref", "root": "E", "via": "L", "design": "spec", "pair": "pair",
          "family": "review", "Conditional_upstream_Link_ID": "L", "Mirror_Link_ID": "L"},
    "B": {"evidence": "doc"}, "place": {"evidence": "georef"}, "geo": {"evidence": "georef"},
    "spec": {"family": "review"}, "scope": {"place": "place"}, "pair": {"family": "review", "link": "L"}}
OPERATORS = {
    "L": LINKS, "B": ("needs", "open"), "test": ("bind",), "X": ("template",),
    "map": ("match",), "geo": ("geo",)}
MULTIPLE = {"evidence", "definition", "place", "user", "link", "design"}


def space(key):
    return key.partition("/")[0]


def one(row, role):
    value, = row["roles"][role]
    return value


def stable(key):
    return key.partition("@")[0]


def address_key(key, row):
    return dict(namespace=space(key), id=stable(key).split("/", 1)[1], known=row["p"]["known"],
                version=key.partition("@")[2] or row["p"].get("version") or row["p"]["known"])


def signature_counts(rows):
    sorts = Counter(TYPES.get(r["op"], "M") for r in rows.values())
    ports = Counter()
    for r in rows.values():
        for role, values in r["roles"].items():
            ports[role] += len(values)
    return dict(sorts={k: sorts[k] for k in ("R", "X", "X_template", "M")},
                roles=sum(ports.values()), by_role=ports, total=len(rows),
                operators=Counter(r["op"] for r in rows.values()))


class Graph:
    def __init__(self, data):
        check(data["schema"] == "X008/1", "schema")
        self.data, self.rows, self.snapshot = data, data["facts"], data["snapshot"]
        self.core, self.versions = [], defaultdict(list)
        self.incident = defaultdict(list)
        self.short = defaultdict(list)
        self.derived = defaultdict(list)
        self.by_alias = defaultdict(set)
        self.maps = defaultdict(list)
        self.guards = defaultdict(list)
        self.inherited = defaultdict(list)
        self.properties = defaultdict(list)
        self.property_keys = {}
        # Addresses, never another copy of an edge or a property value.
        for name, table in sorted(data["layers"].items()):
            for field, prefix in (("Event_ID", "E/"), ("Link_ID", "L/"), ("Geo_ID", "place/")):
                if field not in table["fields"]:
                    continue
                col = table["fields"].index(field)
                for index, row in enumerate(table["rows"]):
                    if row[col]:
                        target = prefix + row[col]
                        prop = "layers/" + name + "/rows/" + str(index)
                        check(target in self.rows, (prop, target))
                        self.properties[target].append(prop)
                        self.property_keys[prop] = target
        for key, r in self.rows.items():
            if space(key) in CORE:
                self.core.append(key)
                self.short[stable(key).split("/", 1)[1]].append(key)
            if space(key) == "B":
                self.versions[stable(key)].append(key)
            for role, targets in r["roles"].items():
                for target in targets:
                    self.incident[target].append((key, role))
            if r["op"] == "bind":
                sub = one(r, "subject")
                self.derived[sub].append(key)
                self.guards[sub].append(key)
            elif r["op"] == "template":
                for origin in r["roles"]["definition"]:
                    self.derived[origin].append(key)
            elif r["op"] == "match":
                self.derived[one(r, "case")].append(key)
                for role in ("case", "concept"):
                    self.maps[one(r, role)].append(key)
            elif space(key) == "place":
                for alias in r["p"]["aliases"] + [r["p"]["label"]]:
                    self.by_alias[alias.casefold()].add(key)
        for key, versions in self.versions.items():
            versions.sort()
        self.core.sort()
        for k in self.core:
            for upstream in self.rows[k]["roles"].get("via", []):
                self.guards[k].extend(self.guards[upstream])
                for test in self.guards[upstream]:
                    self.inherited[test].append(k)

    @classmethod
    def read(cls, path):
        return cls(load(path))

    def validate(self):
        for key, r in self.rows.items():
            op, roles, p = r["op"], r["roles"], r["p"]
            ns = space(key)
            check(ns in (*CORE, "test", "map", "X", "review", "pair", "scope", "family", "spec") and
                  op in ROLES and op in OPERATORS.get(ns, ("ref",)), ("invalid operation", key))
            meta = ATTACHMENTS.get(ns, {})
            for name, targets in roles.items():
                if name in ROLES[op]:
                    continue
                expected = "X" if ((ns == "E" and name.startswith("quantity.")) or
                                   (ns == "test" and name in p["parts"])) else meta.get(name, "")
                check(expected and all(space(x) in expected.split() for x in targets) and
                      (name in MULTIPLE or len(targets) == 1), ("role", key, name))
            if ns in ("E", "L", "place", "geo", "B"):
                check("evidence" in roles, ("missing evidence", key))
            if ns in ("E", "L", "B"):
                check(p["meaning_origin"] == "interpretation" and p["meaning_rule"] == p["rule"] and
                      p["has_test"] == bool(self.guards.get(key)), ("derived record", key))
                if ns != "B" and not p["loss"]:
                    check(bool(self.guards[key]), ("missing required program", key))
            if ns == "E":
                check(p["status"] == "HYPOTHESIS_ONLY" and "scope" in roles, key)
            if ns == "spec":
                check(p["policy"] == "BLOCK_PENDING_TEST", key)
            for role, target in ROLES[op].items():
                refs = roles.get(role, [])
                check(refs and (len(refs) == 1 or role in ("user", "definition"))
                      and all(space(x) in target.split() for x in refs), (key, role))
            for role, values in roles.items():
                check(isinstance(values, list) and len(values) == len(set(values)) > 0 and
                      all(k in self.rows for k in values), ("reference", key, role))
            if space(key) in CORE:
                check("raw" in r and p.get("origin") in ("M1", "4.4.1"), key)
            if op == "bind":
                validate(p)
                check(set(roles) == {"subject", *p["parts"]}, key)
                for name, part in p["parts"].items():
                    sub, quantity = one(r, "subject"), one(r, name)
                    check(name in p["in"] and space(quantity) == "X" and
                          one(self.rows[sub], "quantity." + part) == quantity, ("input", key, name))
                    u = self.rows[quantity]["p"]["unit"]
                    port = p["in"][name]
                    check(port not in ("bool", "key", "instant") and (u == port or
                          (u.startswith("?") and u.partition("/")[2] == port.partition("/")[2])),
                          ("incompatible X", key, name))
            elif op == "template":
                check(p["owner"] == "?owner" and p["unit"] and p["measure"], key)
                if self.data["variant"] >= 3:
                    frame = {k: v for k, v in p.items() if k != "rule"}
                    check(key == "X/" + stamp(frame)[:24], ("template address", key))
                for src in roles["definition"]:
                    check(self.rows[src]["p"]["scope"] == p["scope"] and any(
                        key in v for k, v in self.rows[src]["roles"].items() if k.startswith("quantity.")),
                        ("different X", key, src))
            elif op in LINKS:
                check(p["status"] == "HYPOTHESIS_ONLY" and p["policy"] == "BLOCK_PENDING_TEST", key)
                if op == "modify":
                    check(self.rows[one(r, "target")]["op"] == "cause" and "y" not in roles, key)
                if "via" in roles:
                    prior = self.rows[one(r, "via")]
                    check(prior["op"] == "cause" and one(prior, "y") == one(r, "x") and
                          one(prior, "x") == one(r, "root"), ("upstream", key))
            elif op == "open":
                check(not ({"user", "input"} & set(roles)) and p["status"] in ("candidate", "narrowed"), key)
            elif op == "needs":
                check(p["status"] == "confirmed" and one(r, "input") not in roles["user"], key)
            elif op == "match":
                check(p["executable"] is False and p["status"] in ("applies", "candidate", "context"), key)
            if space(key) == "B":
                check(key.endswith("@" + p["known"]) and p["since"] < p["until"] and
                      all(self.rows[q]["p"]["known"] <= p["known"] for q in roles["evidence"]), key)
        return signature_counts(self.rows)

    def slice(self, known=None, on=None):
        known = self.snapshot if known is None else known
        utc(known)
        if on is not None:
            check(date.fromisoformat(on).isoformat() == on, "date")
        latest = {}
        for name, versions in self.versions.items():
            key = next((k for k in reversed(versions) if self.rows[k]["p"]["known"] <= known), None)
            if key:
                latest[name] = key
        active = {}
        if on:
            for uid, k in latest.items():
                r = self.rows[k]
                if r["op"] == "needs" and r["p"]["since"] <= on < r["p"]["until"]:
                    active[uid] = k
        return Slice(self, latest, active, known, on)

    def addresses(self, key):
        f = self.rows[key]
        shared = [k for k in self.guards[key] if k not in self.derived[key]]
        # Also expose specification, scope, aliases through place, and membership keys.
        aux = [v for role, values in f["roles"].items() if role in ("design", "family", "scope", "pair")
               for v in values]
        return [key, *sorted(self.derived[key]), *shared, *aux]

    def test(self, key, values):
        check(self.rows[key]["op"] == "bind", "predicate required")
        return evaluate(self.rows[key]["p"], values)

    def relation(self, key):
        item = self.rows[key]
        op, p = item["op"], item["p"]
        check(op in LINKS, key)
        if op == "modify":
            end = one(self.rows[one(item, "target")], "y")
            start = one(item, "state")
        elif op == "conflict":
            start, end = one(item, "left"), one(item, "right")
        else:
            start, end = one(item, "x"), one(item, "y")
        return dict(endpoints=[start, end], op=op, target=item["roles"].get("target", []),
                    direction=p["orientation"], timing=p["timing"], sign=p["sign"],
                    sign_role=p["sign_role"], lag=p["lag"], activation=p["activation"],
                    guard=self.guards[key], policy=p["policy"], automatic=False)

    def window(self, key, anchor):
        p = self.rows[key]["p"]
        kind, lo, hi, _ = p["lag"]
        if kind == "CALENDAR_MONTHS":
            return [calendar_months(anchor, int(float(m))) for m in (lo, hi)]
        if kind == "HOURS_EXACT":
            hours = [float(x) for x in p["hours"]]
            if p["timing"] == "BEFORE_TARGET":
                hours = [-h for h in reversed(hours)]
            return [(utc(anchor) + timedelta(hours=h)).isoformat() + "Z" for h in hours]
        return None

    def origins(self, key):
        if key in self.property_keys:
            return [self.property_keys[key]]
        r = self.rows[key]
        if space(key) in CORE:
            return [key]
        if r["op"] == "bind":
            return [one(r, "subject"), *self.inherited.get(key, ())]
        if r["op"] in ("template", "match"):
            return r["roles"]["definition" if r["op"] == "template" else "case"]
        return sorted({k for k, _ in self.incident[key] if space(k) in CORE})

    def property_row(self, key):
        if key in self.property_keys:
            _, name, _, index = key.split("/")
            table = self.data["layers"][name]
            return dict(zip(table["fields"], table["rows"][int(index)]))
        r = self.rows[key]
        if "layer" not in r["p"]:
            return None
        table = self.data["layers"][r["p"]["layer"]]
        return dict(zip(table["fields"], table["rows"][r["p"]["row"]]))


class Slice:
    def __init__(self, graph, latest, active, known, on):
        self.graph, self.latest, self.active, self.known, self.on = graph, latest, active, known, on
        self.rows = graph.rows
        self.up, self.down = defaultdict(list), defaultdict(list)
        for key in active.values():
            r = self.rows[key]
            for user in r["roles"]["user"]:
                parent = one(r, "input")
                self.up[user].append((parent, key))
                self.down[parent].append((user, key))

    def walk(self, start, reverse=False):
        check(self.on, "action date required")
        adj = self.down if reverse else self.up
        queue, seen = deque([start]), {start: []}
        while queue:
            parent = queue.popleft()
            for child, witness in sorted(adj.get(parent, [])):
                if child not in seen:
                    seen[child] = seen[parent] + [witness]
                    queue.append(child)
        del seen[start]
        return seen

    def visible(self, key):
        if key in self.graph.property_keys:
            return self.known >= self.graph.snapshot
        if key not in self.rows:
            return False
        if space(key) == "B":
            return self.latest.get(stable(key)) == key
        if space(key) == "doc":
            return self.rows[key]["p"]["known"] <= self.known
        if self.known < self.graph.snapshot:
            return False
        if space(key) in ("map", "test"):
            return self.visible(self.graph.origins(key)[0])
        return True

    def joins(self, key):
        result = []
        for mid in self.graph.maps.get(key, ()):
            if self.visible(mid):
                r = self.rows[mid]
                result.append(dict(address=mid, roles=r["roles"], reason=r["p"],
                                   active=one(r, "case") in self.active.values()))
        return result

    def lookup(self, identity):
        keys = [identity] if "/" in identity else self.graph.short.get(identity, [])
        if identity in self.latest:
            keys = [self.latest[identity]]
        if not keys:
            keys = sorted(self.graph.by_alias.get(identity.casefold(), []))
        return [k for k in keys if self.visible(k)]

    def query(self, identity):
        docs = []
        for key in self.lookup(identity):
            if key in self.graph.property_keys:
                docs.append(dict(key=key, origins=self.graph.origins(key), properties=self.graph.property_row(key)))
                continue
            r = self.rows[key]
            public = r
            if self.known < self.graph.snapshot:
                public = {**r, "p": {k: v for k, v in r["p"].items() if
                          k not in ("cluster", "meaning", "rule", "loss", "flags", "has_test", "meaning_origin", "meaning_rule")}}
            answer = dict(key=key, fact=public, origins=self.graph.origins(key),
                          properties=self.graph.property_row(key), matches=self.joins(key))
            if space(key) in CORE:
                answer["tests"] = {q: self.rows[q] for q in self.graph.guards[key] if self.visible(q)}
                answer["layers"] = [q for q in self.graph.properties.get(key, ()) if self.visible(q)]
                answer["addresses"] = [x for x in self.graph.addresses(key) if self.visible(x)]
                answer["references"] = {e: {k: v for k, v in self.rows[e]["p"].items() if k != "cluster"} for e in r["roles"].get("evidence", [])
                                        if self.visible(e)}
            if r["op"] in LINKS:
                answer["relation"] = self.graph.relation(key)
            if space(key) == "B":
                answer["active"] = key in self.active.values() if self.on else None
                answer["path_status"] = ("open" if r["op"] == "open" else
                                         "historical" if answer["active"] else "not_established")
            if space(key) == "object" and self.on:
                answer.update(inputs=self.walk(key), dependents=self.walk(key, True))
            if space(key) == "E":
                answer["links"] = [(k, role) for k, role in self.graph.incident[key] if space(k) == "L"]
                answer["group_members"] = {k: self.graph.data["groups"][k] for k in r["p"]["groups"]
                                           if k in self.graph.data["groups"]}
                answer["templates"] = {x: self.rows[x]["p"] for x in self.graph.derived[key] if space(x) == "X"}
            docs.append(answer)
        return docs
