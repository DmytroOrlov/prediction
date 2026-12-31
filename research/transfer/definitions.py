"""Family rules for catalogue definitions. No dispatch by old ID."""
import re
from .inventory import norm
from .algebra import infer


def program(rule, inputs, outputs, *, nonnegative=(), parts=None, origin="interpretation"):
    return {"rule": rule + "/1", "in": inputs, "out": outputs,
            "types": {k: infer(v, inputs) for k, v in outputs.items()},
            "nonnegative": list(nonnegative), "parts": parts or {}, "origin": origin}


def bools(rule, labels, tree, **kwargs):
    return program(rule, dict.fromkeys(labels, "bool"), {"test": tree}, **kwargs)


def quantity(measure, unit="?u", basis="?base", window="?window", **kwargs):
    return dict(measure=norm(measure), unit=unit, owner="?owner", basis=basis,
                time="?time", window=window, series="?series", **kwargs)


def describe_unit(hint):
    label = hint.split(";")[0].strip()
    if "п.п." in label:
        return "pp"
    if "б.п." in label:
        return "bp"
    if label.startswith("%"):
        return "%"
    if " или " in label or "," in label or not label:
        return "?u"
    return {"дни": "day", "часы": "hour", "тонн": "t", "тонны": "t",
            "МВт": "MW", "МВт·ч": "MWh"}.get(label, label)


def basis_rule(d):
    if not d:
        return "?base"
    b = d["Baseline"]
    if b.startswith("Предыдущий доступный"):
        return "previous_vintage_fixed_horizon"
    if b.startswith("Первый и следующий"):
        return "same_period_vintages"
    if b.startswith("Прогноз"):
        return "prior_forecast_else_past_norm"
    return "last_confirmed_state"


def form(rule, variables, tests, loss, *flags, **meaning):
    return dict(rule=rule + "/1", quantities=variables, tests=tests,
                loss=loss, flags=list(filter(None, flags)), meaning=meaning)


# Only these conjunctions decompose into separately variable resources.
STOCK_PARTS = {
    "доступные запасы и альтернативные маршруты": ("доступные запасы", "альтернативные маршруты"),
    "запас готовой продукции и альтернативные подрядчики": ("запас готовой продукции", "альтернативные подрядчики"),
    "доступная управляемая нагрузка и накопители": ("доступная управляемая нагрузка", "накопители"),
    "наличие лицензий-исключений и альтернативных поставщиков": ("лицензии-исключения", "альтернативные поставщики"),
    "неиспользованные лимиты репо и кредитных линий": ("неиспользованные лимиты репо", "неиспользованные лимиты кредитных линий"),
}


def state(r):
    m = r["Metric_or_Event"]
    parts = STOCK_PARTS.get(norm(m), (m,))
    tests, qs = {}, {}
    for j, label in enumerate(parts, 1):
        role = "level" if len(parts) == 1 else "component" + str(j)
        qs[role] = quantity(label, basis="threshold")
        tests[role] = program("high", {"level": "?u", "threshold": "?u"},
                              {"test": ["above", "level", "threshold"]}, parts={"level": role})
    if norm(m).startswith(("запас ", "запасы ", "доступные запасы")):
        qs["daily_use"] = quantity("расход за сутки · " + parts[0], "?u/day", "consumption", "day")
        tests["days"] = program("days", {"stock": "?u", "use": "?u/day"},
                                {"days": ["coverage", "stock", "use"]},
                                nonnegative=["stock", "use"],
                                parts={"stock": next(iter(qs)), "use": "daily_use"})
    compound = re.search(r" и | или |/", m)
    return form("state", qs, tests, "aggregation" if compound else "",
                "threshold", "window", "composite" if compound else "", "unit", "owner",
                measurement=m, criterion="high", alternatives=list(parts),
                convention="strict threshold is an interpretation")


def change(r, d):
    m, sign = r["Metric_or_Event"], r["Direction"]
    anomaly = r["Событие / триггер"].startswith("Аномаль")
    hint = d["Единица / критерий"] if d else ""
    unit = describe_unit(hint)
    window = next((x for x in ("г/г", "кв/кв", "м/м", "за неделю", "за месяц", "за сутки")
                   if x in hint), "?window")
    q = quantity(m, unit, basis_rule(d), window, unit_hint=hint)
    inp = {"now": unit, "base": unit, "threshold": unit}
    delta = ["difference", "now", "base"]
    directed = delta if sign == "UP" else ["difference", "base", "now"]
    if sign == "CONDITIONAL":
        directed = ["abs", delta]
    out = {"delta": delta, "direction": ["positive", directed],
           "test": ["above", directed, "threshold"]}
    tests = {"change": program("deviation" if anomaly else "change", inp, out,
                                nonnegative=["threshold"], parts={"now": "measure", "base": "measure"})}
    loss = "direction" if sign == "CONDITIONAL" else "detector" if anomaly else ""
    if re.search(r" или | и |/", m):
        loss = loss or "aggregation"
    return form("anomaly" if anomaly else "change", {"measure": q}, tests, loss,
                "threshold", "owner", "unit" if unit.startswith("?") else "",
                "window" if window.startswith("?") else "", "base" if not d else "",
                "composite" if re.search(r" или | и |/", m) else "",
                measurement=m, direction=sign, phenomenon="deviation" if anomaly else "change",
                threshold_policy=d["Threshold_status"] if d else "unspecified",
                detection_basis=q["basis"], observation_required=True)


ACTIONS = [
    ("acceleration", r"\bускор"),
    ("comparison_to_expectation", r"(выше|ниже) (?:сезонных )?(?:ожиданий|консенсуса|прогноза)"),
    ("termination", r"^(?:отзыв|отмена|снятие|срыв|разрыв|утрата)"),
    ("easing", r"^(?:неожиданное )?смягчение"),
    ("tightening", r"^ужесточение"),
    ("spread", r"\bраспространени"),
    ("forecast", r"^прогноз |прогноза |оценк[аи] |оценк[аи]$"),
    ("announcement", r"объявлен|признание|сообщени"),
    ("effective", r"вступление в силу"),
    ("restoration", r"восстанов|нормализац|сдерживан|урегулирован"),
    ("approval", r"выдач|одобрени|утверждени|разрешает|продлени"),
    ("restriction", r"запрет|санкци|ограничени|эмбарго|карантин|ужесточен"),
    ("interruption", r"сбой|останов|прекращ|нарушени|срыв|заморозк|отказ|закрыти"),
    ("introduction", r"ввод |введени|активаци|переход"),
    ("termination", r"отмен|отзыв|сняти|утрат|расторж|разрыв|распад"),
    ("shock", r"катастроф|буря|землетрясен|циклон|эпидеми|эпидемическ|засух|пандем|ущерб"),
    ("increase", r"\bрост|повыш|усил|расшир|увелич|накоп|приток|скачок|наращива"),
    ("decrease", r"падени|снижен|сокращ|уменьш|понижен|ослаб|сужен|отток"),
    ("decision", r"решени|вынесени|отклонени|договор|закон|судом"),
    ("distress", r"паник|неплатёж|дефолт|кризис|дефицит"),
    ("innovation", r"прорыв|масштабируем|коммерчески|внедрени"),
]
ACTORS = [
    ("central_bank", "ключевой ставки|ставки цб|центральн.+банк"),
    ("regulator", "регулятор"), ("parliament", "парламент"),
    ("court", "судебн|судом"), ("government", "правительств"),
    ("bank", "банковск|банка"), ("insurer", "страховщик"),
    ("exporter", "экспортёр|экспортер"), ("issuer", "эмитент"),
    ("supplier", "поставщик"), ("carrier", "перевозчик"),
]


def event(r, d):
    m = r["Metric_or_Event"]
    s = norm(m)
    rare = r["Node_Kind"] == "RARE_SCENARIO"
    action = next((k for k, pattern in ACTIONS if re.search(pattern, s)), "unclassified")
    actors = [k for k, pattern in ACTORS if re.search(pattern, s)]
    meta = dict(action=action, participants=actors or ["?participant"], subject=m,
                mode="scenario" if rare else "pattern", episode=False)
    if action == "acceleration":
        meta["underlying_process"] = re.split(r"\bускор\w*\s*", s, maxsplit=1)[1] or "?process"
    if "неожиданное" in s and "ключевой ставки" in s:
        cmp = "positive" if "повышение" in s else "negative"
        delta = ["difference", "after", "before"]
        surprise = ["difference", delta, "expected_change"]
        p = program("rate_surprise", dict.fromkeys(["after", "before", "expected_change"], "bp"),
                    {"actual": delta, "surprise": surprise, "test": ["and", [cmp, delta], [cmp, surprise]]},
                    parts={"after": "policy", "before": "policy", "expected_change": "expectation"})
        return form("rate", {"policy": quantity("ключевая ставка", "bp", "previous_decision"),
                             "expectation": quantity("ожидаемое изменение ставки", "bp", "pre_decision")},
                    {"rate": p}, "surprise_definition", "market_expectation", **meta)
    if "дефицит/сокращение доступной мощности" in s:
        qs = {k: quantity(v) for k, v in (
            ("capacity", "доступная мощность"), ("demand", "потребность"), ("supply", "доступное предложение"))}
        p = program("capacity_shortage", dict.fromkeys(["capacity", "previous", "demand", "supply"], "?u"),
                    {"shortage": ["below", "supply", "demand"], "cut": ["below", "capacity", "previous"]},
                    nonnegative=["capacity", "previous", "demand", "supply"],
                    parts={"capacity": "capacity", "previous": "capacity", "demand": "demand", "supply": "supply"})
        return form("alternatives", qs, {"contrast": p}, "slash", "threshold",
                    alternatives=["shortage", "cut"], **meta)
    expected = re.search(r"(выше|ниже) (?:сезонных )?(?:ожиданий|консенсуса|прогноза)", s)
    if expected:
        name = s[:expected.start()].strip()
        suffix = s[expected.end():].strip()
        basis = ("consensus" if "консенсус" in expected[0] else
                 "seasonal_expectation" if "сезонных" in expected[0] else
                 "availability_forecast" if suffix == "доступности" else "expectation")
        if suffix == "в реальном выражении":
            name += " " + suffix
        meta.update(benchmark=basis, measure_qualifier=suffix or None,
                    comparison="above" if expected[1] == "выше" else "below")
        delta = ["difference", "actual", "expected"]
        p = program("surprise", {"actual": "?u", "expected": "?u"},
                    {"surprise": delta, "test": ["positive" if expected[1] == "выше" else "negative", delta]},
                    parts={"actual": "actual", "expected": "forecast"})
        return form("expectation", {"actual": quantity(name), "forecast": quantity("ожидание " + name,
                    basis="before_release", benchmark=basis)}, {"surprise": p}, "slash" if "/" in name else "",
                    "market_expectation", **meta)
    if s.startswith("одновремен"):
        components = next((p for k, p in [
            ("энергосистем", ["system_1", "system_2", "lost_interchange"]),
            ("маршрут", ["route_1", "route_2", "same_cargo"]),
            ("поставщик", ["primary", "backup", "same_service"]),
            ("урожая", ["region_1", "region_2", "same_crop"]) ] if k in s), None)
        if components:
            slots = ["a_start", "a_end", "b_start", "b_end"]
            p = program("joint_failure", {**dict.fromkeys(slots, "instant"),
                        **dict.fromkeys(components + ["common_exposure", "distinct"], "bool")},
                        {"test": ["and", *components, "common_exposure", "distinct", ["overlap", *slots]]})
            return form("joint", {}, {"joint": p}, "component_criteria", "simultaneous",
                        constituents=components, **meta)
    if "перегрузка/ограничение транзита" in s:
        p = program("transit", {"congestion": "bool", "previous": "slots/day", "limit": "slots/day"},
                    {"congested": "congestion", "quota_cut": ["below", "limit", "previous"]},
                    nonnegative=["previous", "limit"], parts={"limit": "quota", "previous": "quota"})
        return form("transit", {"quota": quantity("лимит окон транзита", "slots/day", "earlier_schedule", "day")},
                    {"contrast": p}, "slash", "threshold", alternatives=["congestion", "quota_cut"], **meta)
    if d and d["Threshold_status"] in ("DOCUMENT_CRITERION_REVIEW", "DISCRETE_CRITERION_REVIEW"):
        p = program("disclosure", {"first": "bool", "scope_matches": "bool", "confirmed": "bool",
                     "published": "instant", "effective": "instant", "cutoff": "instant"},
                    {"known_publication": ["not", ["before", "cutoff", "published"]],
                     "effective": ["not", ["before", "cutoff", "effective"]],
                     "test": ["and", "first", "scope_matches", "confirmed",
                              ["not", ["before", "cutoff", "published"]]]})
        return form("disclosure", {}, {"disclosure": p}, "document", "criterion_review",
                    criterion=d["Единица / критерий"], **meta)
    if " после " in s:
        main, prior = s.split(" после ", 1)
        p = program("sequence", {"first_at": "instant", "second_at": "instant",
                    "first": "bool", "second": "bool"},
                    {"test": ["and", "first", "second", ["before", "first_at", "second_at"]]})
        return form("sequence", {}, {"order": p}, "component_criteria", "order",
                    constituents=[prior, main], **meta)
    if " или " in s:
        return form("alternative", {}, {"any": bools("choice", ["a", "b"], ["or", "a", "b"])},
                    "component_criteria", "scope_of_or", constituents=s.split(" или "), **meta)
    if "/" in s:
        return form("unresolved", {}, {}, "slash", "ambiguous_components", constituents=s.split("/"), **meta)
    if rare and " с " in s:
        return form("cofactor", {}, {"both": bools("both", ["a", "b"], ["and", "a", "b"])},
                    "component_criteria", "temporal_relation", constituents=s.split(" с ", 1), **meta)
    if "без " in s:
        return form("without", {}, {"exclude": bools("without", ["a", "b"], ["and", "a", ["not", "b"]])},
                    "component_criteria", "negative_condition", constituents=s.split("без ", 1), **meta)
    if "одновременно" in s:
        p = program("overlap", dict.fromkeys(["a0", "a1", "b0", "b1"], "instant"),
                    {"overlap": ["overlap", "a0", "a1", "b0", "b1"]})
        return form("overlap", {}, {"periods": p}, "component_criteria", "simultaneous", **meta)
    if re.search(r"неожидан|сверх ожиданий", s):
        p = bools("unexpected", ["occurs", "anticipated"], ["and", "occurs", ["not", "anticipated"]])
        return form("unexpected", {}, {"surprise": p}, "surprise_definition", "expectations", **meta)
    return form("classification", {}, {}, "action" if action == "unclassified" and not actors else
                "component_criteria", "occurrence_test", **meta)


def definition(r, d):
    if r["Node_Kind"] == "STATE":
        return state(r)
    if r["Node_Kind"] == "METRIC_CHANGE":
        return change(r, d)
    return event(r, d)
