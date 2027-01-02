"""Contracts shared by import, validation and execution. No industry dispatch."""
from datetime import date

from research.transfer.algebra import address, check, evaluate, number, utc, validate
from research.transfer.reader import one, stable
from research.transfer.storage import stamp


def day(iso):
    d = date.fromisoformat(iso)
    check(d.isoformat() == iso, ("date", iso))
    return d


def scalar(value, unit):
    if value is None:
        return None
    if unit == "bool":
        check(type(value) is bool, ("expected bool", value))
        return value
    n = number(value)
    if unit == "slots/day":
        check(n.denominator == 1 and n >= 0, ("indivisible", value, unit))
    return n


def quantity(raw, unit):
    check(isinstance(raw, list) and len(raw) == 2 and raw[1] == unit, ("unit", raw, unit))
    return scalar(raw[0], unit)


def identity(rows, x, when):
    """Address the series, then the observation. Reuse X-008's template checks."""
    p, roles = x["p"], x["roles"]
    fields = ("measure", "place", "unit", "window", "base", "version")
    check(all(isinstance(p[k], str) and p[k].strip() and not p[k].startswith("?")
              for k in fields), ("incomplete X", p))
    owner = one(x, "owner")
    check(rows[owner]["op"] == "ref" and owner.startswith(("object/", "actor/")), owner)
    frame = dict(owner=owner, time=when, **{k: p[k] for k in fields})
    if "template" in roles:
        template = one(x, "template")
        definition = one(x, "definition")
        t = rows[template]
        check(t["op"] == "template" and definition in t["roles"]["definition"] and
              one(rows[definition], "quantity." + p["part"]) == template, ("binding", template))
        tp = t["p"]
        check(tp["basis"].startswith("?") or tp["basis"] == p["base"], ("base", template))
        frame["binding"] = address(tp, dict(owner=owner, time=when, unit=p["unit"],
            window=p["window"], base=p["base"], series_version=p["version"],
            scope=p["scope"], measure=p["measure"]))
    return stamp(frame)


class Knowledge:
    """The same version and [since, until) convention as Graph.slice, at each tick."""
    def __init__(self, rows, snapshot):
        self.rows, self.snapshot = rows, snapshot
        self.revised = {}
        self.versions = {}
        for key in rows:
            if key.startswith("B/"):
                self.versions.setdefault(stable(key), []).append(key)
        for versions in self.versions.values():
            versions.sort(reverse=True)

    def latest(self, key, known):
        return next((k for k in self.versions.get(stable(key), ())
                     if self.rows[k]["p"]["known"] <= known), None)

    def visible_need(self, key, known):
        r = self.rows[key]
        return (self.latest(key, known) == key and r["op"] == "needs" and
                r["p"]["status"] == "confirmed"
                and all(self.rows[d]["p"]["known"] <= known for d in r["roles"]["evidence"]))

    def active(self, key, on, known):
        p = self.rows[key]["p"]
        return self.visible_need(key, known) and p["since"] <= on < p["until"]

    def witness(self, key, on, known):
        r = self.rows[key]
        return dict(key=key, user=r["roles"]["user"], input=one(r, "input"),
                    since=r["p"]["since"], until=r["p"]["until"], known=r["p"]["known"],
                    evidence=r["roles"]["evidence"], active=self.active(key, on, known))

    def path(self, owner, on, known):
        """Transitive needs as explanation only. A path does not issue inventory."""
        queue, seen, steps = [owner], set(), []
        active = [key for versions in self.versions.values() for key in versions
                  if self.active(key, on, known)]
        while queue:
            user = queue.pop(0)
            if user in seen:
                continue
            seen.add(user)
            for key in sorted(active):
                if user in self.rows[key]["roles"]["user"]:
                    steps.append(self.witness(key, on, known))
                    queue.append(one(self.rows[key], "input"))
        return steps

    def specification(self, program):
        if program in self.revised:
            key, name = self.revised[program]
            return self.rows[key]["p"]["replace"][name]
        return self.rows[program]["p"]

    def apply(self, program, values, on, known):
        """Explicit substitution only. Never turn a blocked link into an effect."""
        utc(known)
        day(on)
        r = self.rows[program]
        check(r["op"] == "bind", ("program", program))
        subject = one(r, "subject")
        check(subject.startswith(("B/", "E/")), ("blocked", subject))
        p = self.specification(program)
        validate(p)
        if known < self.snapshot or (subject.startswith("B/") and not self.active(subject, on, known)):
            return dict.fromkeys(p["out"])
        # A local claim cannot be inconsistent with its own pool on the same date.
        if p["rule"] == "slot_access/1":
            schedule = self.rows[subject]["p"]["meaning"].get("schedule")
            if not schedule:
                return dict.fromkeys(p["out"])
            for port in ("free", "requested"):
                supplied = values.get(port)
                if supplied is not None:
                    check(supplied["unit"] == schedule["unit"], ("unit", port))
                    n = scalar(supplied["n"], schedule["unit"])
                    if port == "free":
                        check(n <= schedule["value"], "free exceeds limit")
        return evaluate(p, values)


def capacity(limit, held, free):
    """Offered balance or an explicit held-back quantity, never limit by default."""
    check(held is None or free is None, "specify held or free")
    if limit is None:
        return None
    if free is not None:
        check(0 <= free <= limit, "free exceeds limit")
        return free
    if held is not None:
        check(0 <= held <= limit, "held exceeds limit")
        return limit - held
    return None
