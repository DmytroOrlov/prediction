"""Review of unresolved measurement components and event roles, comparison 4."""
import re
from .definitions import quantity, program, bools
from .inventory import norm

# Only a role or a transition is inferred. Adjectives do not supply thresholds.
TRANSITIONS = [
    (r"продажа валютных резервов", "sale", "reserve_holder"),
    (r"покупка иностранной валюты", "purchase", "buyer"),
    (r"спрос на аукционе", "auction_demand", "bidders"),
    (r"эскалация|торговая война", "escalation", "states"),
    (r"ключевой конечной точки", "endpoint", "study"),
    (r"восстанавливается", "recovery", "affected_system"),
    (r"снижается|смягчение", "decrease", "affected_system"),
    (r"margin call", "margin_call", "position_holder"),
    (r"инфляция|дефляционная", "price_regime", "economy"),
    (r"переворот", "political_transition", "state"),
    (r"разрушение", "destruction", "infrastructure"),
    (r"обесцвечивание", "bleaching", "reef"),
    (r"потеря", "loss", "affected_system"),
    (r"термоядерная энергия", "commercialization", "energy_technology"),
    (r"сдвиг потребления", "substitution", "consumers"),
    (r"добыча", "extraction", "producer"),
]
# Identity of a participant in a particular episode is deliberately unbound.
DOCUMENTS = [
    ("раскрытие эмитента или регулятора", ["or", "issuer", "regulator"]),
    ("решение регулятора или раскрытие спонсора", ["or", "regulator", "sponsor"]),
    ("публичные данные сети и подтверждение оператора", ["and", "public_network_data", "operator"]),
    ("решение цб", ["and", "official", "central_bank"]),
    ("решение с целевой доходностью", ["and", "official", "target_yield"]),
    ("приостановке договора", ["and", "official", "other_party_identified"]),
    ("многостороннее соглашение", ["and", "multilateral", "resource_list"]),
    ("территорией и сроком", ["and", "official", "territory", "term"]),
    ("продуктом и юрисдикцией", ["and", "official", "product", "jurisdiction"]),
    ("эмитента фонда", ["and", "publication", "fund_issuer"]),
    ("фитосанитарного органа", ["and", "decision", "plant_authority"]),
    ("подтверждённый эпизод", ["and", "episode_confirmed", "first_transition"]),
    ("системного оператора", ["and", "notice", "system_operator"]),
    ("официальное решение", ["and", "official", "decision"]),
    ("решение органа", ["and", "competent_authority", "decision"]),
    ("решение регулятора", ["and", "regulator", "decision"]),
    ("официальное раскрытие", ["and", "official", "disclosure"]),
    ("обмен", ["and", "official", "exchange_offer"]),
    ("официальный ввод", ["and", "official", "commissioned"]),
    ("применимого стандарта", ["and", "published", "standard_applies"]),
    ("коммерческой эксплуатации", ["and", "official", "commercial_operation"]),
]


def decompose_measure(f, r):
    name = norm(r["Metric_or_Event"])
    qs = f["quantities"]
    ratio = re.fullmatch(r"(?:мировое |низкое )?(?:со)?отношение (.+?) к (.+)", name)
    difference = re.fullmatch(r"(разница|разрыв)(?: между)? (.+?) и (.+)", name)
    if ratio:
        components = ratio.groups()
        qs["numerator"], qs["denominator"] = map(quantity, components)
        f["tests"]["ratio"] = program("ratio", {"a": "?component", "b": "?component"},
            {"ratio": ["ratio", "a", "b"], "percentage": ["share", "a", "b"]},
            parts={"a": "numerator", "b": "denominator"})
        f["meaning"].update(components=list(components), requires="common units and positive denominator")
    if difference:
        _, a, b = difference.groups()
        qs["first"], qs["second"] = quantity(a), quantity(b)
        f["tests"]["gap"] = program("gap", {"a": "?component", "b": "?component"},
            {"first_minus_second": ["difference", "a", "b"],
             "unsigned": ["abs", ["difference", "a", "b"]]},
            parts={"a": "first", "b": "second"})
        f["meaning"].update(components=[a, b], requires="sign convention")
        # No order of subtraction is imposed by the noun 'gap'.
    if name.startswith("доля "):
        # Denominator not specified by the grammatical genitive. Keep it local
        # to this fraction, not a global total with a shared name.
        qs["subset"] = quantity("часть · " + name, "?amount", "subset")
        qs["total"] = quantity("совокупность · " + name, "?amount", "total")
        f["tests"]["share"] = program("subset_share", {"part": "?amount", "total": "?amount"},
            {"within": ["at_least", "total", "part"], "percentage": ["subset", "part", "total"]},
            nonnegative=["part", "total"], parts={"part": "subset", "total": "total"})
        f["flags"].append("denominator")
    if re.search(r" или | и |/", name) and "components" not in f["meaning"]:
        f["meaning"]["candidate_spans"] = re.split(r" или | и |/", name)
    if name.startswith("forward p/e"):
        f["meaning"]["candidate_spans"] = [name]
        qs["price"], qs["eps"] = quantity("цена акции"), quantity("прогноз прибыли на акцию")
        f["tests"]["multiple"] = program("multiple", {"price": "?amount", "eps": "?amount"},
            {"multiple": ["ratio", "price", "eps"]}, parts={"price": "price", "eps": "eps"})
        f["meaning"]["requires"] = "EPS horizon and vintage, positive EPS"
        f["loss"] = "forecast_horizon"


def decompose_event(f, r):
    s = norm(r["Metric_or_Event"])
    info = f["meaning"]
    if info["action"] == "unclassified":
        for regex, action, participant in TRANSITIONS:
            if re.search(regex, s):
                info.update(action=action, participants=[participant])
                if f["loss"] == "action":
                    f["loss"] = "component_criteria"
                break
    if "criterion" in info:
        for text, clause in DOCUMENTS:
            if text in norm(info["criterion"]):
                f["tests"]["document_kind"] = bools("document_kind", clause[1:], clause)
                info["evidence_roles"] = clause[1:]
                break
    if f["rule"] == "unresolved/1":
        f["tests"]["readings"] = program("readings", {"left": "bool", "right": "bool"},
            {"both": ["and", "left", "right"], "either": ["or", "left", "right"]})
        info["choice"] = "unresolved"
    if " без " in s:
        info["excluded"] = s.split(" без ", 1)[1]
    if " для " in s:
        info["purpose_or_scope"] = s.split(" для ", 1)[1]
    if "ранее" in s or "после " in s:
        info["prior_required"] = True
    if "уровень воды" in s and "критически снижается" in s:
        f["quantities"]["water"] = quantity("уровень воды", basis="previous")
        f["tests"]["level"] = program("critical_drop",
            dict.fromkeys(["now", "previous", "critical"], "?level"),
            {"decline": ["below", "now", "previous"], "low": ["below", "now", "critical"],
             "joint": ["and", ["below", "now", "previous"], ["below", "now", "critical"]]},
            parts={"now": "water", "previous": "water"})
        f["loss"] = "critical_level_or_change"
    if "спрос на аукционе" in s:
        f["quantities"]["demand"] = quantity("спрос на аукционе гособлигаций", basis="threshold")
        f["tests"]["demand"] = program("auction", {"demand": "?u", "threshold": "?u"},
            {"test": ["above" if "сильный" in s else "below", "demand", "threshold"]},
            parts={"demand": "demand"})
    if "прогноз" in s and re.search(r"усиливается|ослабевает", s):
        f["quantities"]["strength"] = quantity(re.split(" усиливается| ослабевает", s)[0],
                                               basis="previous_vintage")
        f["tests"]["revision"] = program("forecast_revision",
            {"now": "?u", "prior": "?u", "period": "key", "prior_period": "key",
             "issued": "instant", "prior_issued": "instant"},
            {"test": ["and", ["before", "prior_issued", "issued"], ["same", "period", "prior_period"],
                      ["above" if "усиливается" in s else "below", "now", "prior"]]},
            parts={"now": "strength", "prior": "strength"})
    if "длительное разрушение" in s and "нескольких регионов" in s:
        f["tests"]["regions"] = bools("multi_region", ["multiple_regions", "critical", "prolonged"],
                                       ["and", "multiple_regions", "critical", "prolonged"])
    if "существенный дефицит/сокращение" in s:
        f["meaning"]["requires"] = "same horizon and delivered units, ambiguity remains"
    if info.get("action") != "unclassified" and f["rule"] == "classification/1":
        f["rule"] = "participant/2"


def components(f, r):
    if r["Node_Kind"] in ("METRIC_CHANGE", "STATE"):
        decompose_measure(f, r)
    else:
        decompose_event(f, r)
    # Surface claims are descriptive hypotheses, separate from the L signs.
    text = r["Механизм / интерпретация"]
    claims = [{"term": term.strip(), "marker": marker} for term, marker in
              re.findall(r"([^↑↓±,;]+?)\s*([↑↓±])", text) if term.strip()]
    if claims:
        f["meaning"]["mechanism_mentions"] = claims
