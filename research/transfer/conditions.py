"""Interpret versioned annotations for L and derive review tests from M1 evidence."""
import json
from functools import lru_cache
from pathlib import Path
import re
from .algebra import check
from .definitions import program, bools
from .inventory import norm, unique


@lru_cache(maxsize=1)
def vocabulary():
    with Path(__file__).with_name("conditions.jsonl").open(encoding="utf-8") as file:
        return unique((phrase, (grade, tree)) for phrase, grade, tree in map(json.loads, file))


def inputs(tree):
    result = {}

    def visit(node, unit):
        if isinstance(node, str):
            check(result.setdefault(node, unit) == unit, node)
        elif node[0] in ("above", "at_least", "below"):
            for child in node[1:]:
                visit(child, "?" + node[1])
        else:
            u = {"same": "key", "before": "instant"}.get(node[0], "bool")
            for child in node[1:]:
                visit(child, u)
    visit(tree, "bool")
    return result


def enrich_link(f, r):
    if f["tests"] or r["Relation_Type"] == "DOWNSTREAM":
        return
    pair = vocabulary().get(norm(r["Condition"]))
    if pair is None:
        return
    grade, tree = pair
    f["meaning"].update(guard_grade=grade, components=tree)
    f["rule"] = "clauses/1"
    if grade == "explicit":
        f["tests"]["guard"] = program("clauses", inputs(tree), {"test": tree})
        f["loss"] = "" if f["loss"] != "direction" else f["loss"]
        f["flags"].remove("no_guard")
    else:
        f["loss"] = "controls" if grade == "review" else "atomic"


def downstream(facts):
    # No search by ID or by free text. Join the unique source and intermediate
    # event, confirm the literal condition, keep the candidate status.
    first = unique(((r["raw"]["Root_Event_ID"], r["raw"]["To_Event_ID"]), k)
                   for k, r in facts.items() if r["op"] == "cause" and r["p"]["subtype"] == "CAUSAL_V02")
    for key, item in facts.items():
        if item["op"] != "cause" or item["p"]["subtype"] != "DOWNSTREAM":
            continue
        r, p = item["raw"], item["p"]
        source = first[r["Root_Event_ID"], r["From_Event_ID"]]
        prior = facts[source]["p"]
        check(prior["condition"] in p["condition"], ("missing inherited condition", key))
        item["roles"]["via"] = [source]
        p["rule"] = p["meaning_rule"] = "inherited/1"
        p["has_test"] = prior["has_test"]
        p["meaning"].update(review_required=["sign", "causal_identification", "regime"],
                            proof="unique(root,intermediate) + included condition")
        p["flags"].append("downstream_review")
        if p["has_test"]:
            p["flags"].remove("no_guard")
        if not prior["loss"] and p["loss"] != "direction":
            p["loss"] = ""
        elif p["loss"] == "condition":
            p["loss"] = prior["loss"] or "condition"


def dependency_tests(f, r):
    """Extract only named limits. Keep every source quote and never infer free stock."""
    use, limit = r["use"], r["limit"]
    p = f["meaning"]
    s = norm(" ".join((r["stage"], use, limit)))
    p["evidence_terms"] = [k for k, pattern in [
        ("absence", r"не( |т ).*(доказ|подтвержд|установ|извест)"),
        ("exception", r"исключени|только|кроме"), ("alternative", r"альтернатив|замен|обход|резерв"),
        ("joint", r"одноврем|совместн|и наличии|требую[тщ]ся"),
        ("rights", r"прав[оа]|разрешен|допуск|услови[яю]|уведомлен"),
        ("limit", r"дол[яюи]|[лк]имит|квот|огранич"), ("delay", r"срок|задержк|очеред") ] if re.search(pattern, s)]
    # Quantified phrases are observations/drafts to inspect. They are not inputs to a job.
    p["numbers"] = [dict(field=key, quote=m.group()) for key in ("use", "limit", "check")
                    for m in re.finditer(r"(?<![\w.])(?:до |от |около |более |минимум )?\d+(?:[.,–]\d+)*\s*(?:тыс\. |млн |млрд )?(?:%|МВА|МВт|ок[но]\w*|км|сут\w*|час\w*|Гбит/с|т\b|дн\w*|год\w*|недел\w*|месяц\w*|м³|ГБ)", r[key], re.I)]
    f["rule"] = f["rule"].split("/")[0] + "/2"
    if r["status"] != "confirmed":
        # Even explicit counterevidence does not create a consumer or source.
        p["scope_of_doubt"] = [k for k, pattern in [
            ("universal_loss", "полн.*потер|всей площадки|общенациональн"),
            ("single_origin", "единствен|не назван|именно|нескольк.*поставщик"),
            ("availability", "наличи|достаточн|дефицит"), ("alternative", "альтернатив|замен|резерв"),
            ("timing", "срок|дат[аеу]|недел|период")] if re.search(pattern, s)]
        return
    tests = f["tests"]
    schedule = re.search(r"(\d+) обычных окон (\w+) в сутки суммарно", limit)
    if schedule:
        p["schedule"] = dict(value=int(schedule[1]), unit="slots/day", category=schedule[2],
                             pool="ordinary", field="limit", quote=schedule.group())
        p["excluded"] = ["container_auction"] if "аукцион для контейнеровозов газовозу недоступен" in limit else []
        tests["slot"] = program("slot_access", {"ordinary": "bool", "booking": "bool", "compatible": "bool",
                                "free": "slots/day", "requested": "slots/day"},
                                {"eligible": ["and", "ordinary", "booking", "compatible",
                                ["at_least", "free", "requested"]]}, nonnegative=["free", "requested"])
    if "включение в план" in s and "инспекц" in s:
        if "после рассмотрения" in use:
            tests["inspection"] = program("inspection_then_permit", {"scheduled": "bool", "inspected": "instant",
                "reviewed": "instant", "granted": "instant", "jcc": "bool", "turkish_waters": "bool"},
                {"test": ["and", "scheduled", "turkish_waters", "jcc", ["before", "inspected", "reviewed"],
                          ["before", "reviewed", "granted"]]})
        else:
            tests["inspection"] = bools("scheduled_inspection", ["scheduled", "positive"],
                                    ["and", "scheduled", "positive"])
    if "накопител" in s and "после поправок" in s:
        terms = ["generation", "storage", "local"]
        clauses = [["or", "generation", "storage"], "local", ["at_least", "adjusted", "request"]]
        if "оптовом рынке" in s:
            terms += ["new", "separate_connection", "metering", "wholesale"]
            clauses.extend(terms[3:])
        if "отношений с владельцем" in s:
            terms += ["owner_agreement"]
            clauses.append("owner_agreement")
        tests["availability"] = program("alternative_capacity", {**dict.fromkeys(terms, "bool"),
            "adjusted": "MVA", "request": "MVA"}, {"test": ["and", *clauses]},
            nonnegative=["adjusted", "request"])
    minimum = re.search(r"(?:Не менее|Минимум) (\d+)% годового спроса", limit)
    if minimum:
        p["minimum_share"] = dict(value=int(minimum[1]), unit="%", field="limit", quote=minimum.group())
        tests["annual"] = program("annual_share", {"eligible": "%", "minimum": "%", "after_six_years": "bool",
                  "additional": "bool", "auditable": "bool"}, {"test": ["and", "after_six_years",
                  "additional", "auditable", ["at_least", "eligible", "minimum"]]},
                  nonnegative=["eligible", "minimum"])
        tests["annual"]["constants"] = {"minimum": {"n": int(minimum[1]), "unit": "%"}}
        tests["annual"]["maximum"] = {"eligible": 100}
    if "заявка не продвигается" in limit:
        tests["site"] = bools("site_screen", ["operator_constrained"], ["not", "operator_constrained"])
    if "одновременного контакта" in use:
        tests["contact"] = bools("contact", ["matching_layout", "working_pins", "tester_available"],
                                 ["and", "matching_layout", "working_pins", "tester_available"])
    if "согласованным режимом" in limit and "интеграц" in limit:
        tests["equipment"] = bools("equipment", ["integrated", "timing_matched", "specialized"],
                                   ["and", "integrated", "timing_matched", "specialized"])
    if "предварительного отбора изготовителя" in use:
        tests["factory"] = bools("qualification", ["prequalified", "designed", "tested"],
                                 ["and", "prequalified", "designed", "tested"])
    if "по коду и каналу" in use and "исторического объёма" in use:
        tests["allocation"] = program("channel_quota", {"code": "key", "reference_code": "key",
            "channel": "key", "reference_channel": "key", "share": "%", "historical": "?u",
            "order": "?u", "exception": "bool"}, {"comparable": ["and", ["same", "code", "reference_code"],
            ["same", "channel", "reference_channel"], ["not", "exception"]],
            "within": ["at_least", "share", ["share", "order", "historical"]]},
            nonnegative=["share", "order", "historical"])
    if "перезапуск" in s and "основного процесса" in s:
        tests["restart"] = bools("joint_restart", ["main_resumed", "byproduct_available"],
                                 ["and", "main_resumed", "byproduct_available"])
    if "генерац" in s and "накопител" in s:
        p["choice"] = "inclusive_or"
    if "приоритет до" in s:
        match = re.search(r"приоритет до (\d+)(%| т в год)", s)
        if match:
            p["priority_cap"] = dict(value=int(match[1]), unit=match[2].strip(), quote=match.group(),
                                     delivery_established=False)
