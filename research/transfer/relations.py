"""Qualitative, epistemic and temporal rules, never causal activation."""
import re
from .definitions import bools, form, program
from .inventory import norm

LINKS = {"CAUSAL_CANDIDATE": "cause", "PREDICTOR": "signal",
         "EDGE_MODIFIER": "modify", "FEEDBACK_CANDIDATE": "feedback",
         "CONSISTENCY_CONSTRAINT": "conflict"}


def equality(*keys):
    ports = {side + k: "key" for side in ("a_", "b_") for k in keys}
    tree = ["and"] + [["same", "a_" + k, "b_" + k] for k in keys]
    return program("aligned", ports, {"comparable": tree})


def gate(text):
    s = norm(text)
    if s.startswith("одинаковые пороги, baseline"):
        return equality("threshold", "baseline", "period", "definition", "object", "vintage", "scope")
    if s.startswith("состояние повышено до исходного шока"):
        return program("at_shock", {"high": "bool", "valid_at_shock": "bool", "applicable": "bool",
                       "observed": "instant", "shock": "instant", "already_counted": "bool"},
                       {"eligible_for_review": ["and", "high", "valid_at_shock", "applicable",
                         ["before", "observed", "shock"], ["not", "already_counted"]]})
    if s.startswith("сигнал доступен до момента принятия решения"):
        return program("pit", dict.fromkeys(["received", "decision", "physical_start"], "instant"),
                       {"timely": ["before", "received", "decision"],
                        "nowcast_only": ["before", "physical_start", "received"],
                        "leading": ["and", ["before", "received", "decision"],
                                    ["before", "received", "physical_start"]]})
    if s.startswith("после первичного эффекта"):
        return program("next", {"initial": "instant", "reaction": "instant", "new_timestamp": "bool"},
                       {"test": ["and", "new_timestamp", ["before", "initial", "reaction"]]})
    if s.startswith("давление на целевой показатель должно измениться"):
        return program("prior", {"pressure_change": "instant", "event": "instant", "priced_in": "bool"},
                       {"test": ["and", ["before", "pressure_change", "event"], ["not", "priced_in"]]})
    if s == "чипы являются реальным bottleneck":
        return program("binding_constraint", {"chip_ceiling": "?output", "other_ceiling": "?output",
                       "plan": "?output"}, {"strict_bottleneck": ["and",
                       ["below", "chip_ceiling", "other_ceiling"], ["below", "chip_ceiling", "plan"]]},
                       nonnegative=["chip_ceiling", "other_ceiling", "plan"])
    if s == "ограничение не компенсировано запасными маршрутами":
        return program("bypass", {"lost": "?u", "rerouted": "?u"},
                       {"test": ["below", "rerouted", "lost"]}, nonnegative=["lost", "rerouted"])
    if s == "сюрприз не компенсирован прогнозом будущих снижений":
        return bools("not_offset", ["offset_by_future_cuts"], ["not", "offset_by_future_cuts"])
    if s == "пропущенный выпуск нельзя быстро наверстать":
        return program("catch_up", {"lost": "?u", "recoverable_in_window": "?u"},
                       {"test": ["below", "recoverable_in_window", "lost"]},
                       nonnegative=["lost", "recoverable_in_window"])
    if s == "средства свободно доступны и разрешены ассигнованиями":
        return bools("funding", ["free", "authorized"], ["and", "free", "authorized"])
    if s == "только если государство финансирует просрочку процентным долгом и учитывает его в бюджете":
        return bools("debt", ["interest_bearing", "budgeted"], ["and", "interest_bearing", "budgeted"])
    if s in ("при фиксированной волатильности и размере сделки",
             "при неизменной пиковой нагрузке и доступности топлива"):
        return equality(*(("volatility", "size") if "волатильности" in s else ("peak", "fuel")))
    return None


def link(r):
    op = LINKS[r["Relation_Class"]]
    g = gate(r["Condition"])
    loss = "" if g else "condition"
    if "±" in r["Metric_Effect_Sign"]:
        loss = "direction"
    return form(op, {}, {"guard": g} if g else {}, loss,
                "no_calibration", "no_guard" if not g else "",
                "anchor" if r["Lag_Encoding"] == "CALENDAR_MONTHS" else "",
                "window" if not r["Lag_min"] else "", symmetric=op == "conflict",
                purpose={"cause": "possible_consequence", "feedback": "response_next_episode",
                         "signal": "information_only", "modify": "interaction_on_link",
                         "conflict": "soft_comparability"}[op])


# A label routes a question. Even an exact match does not assert a granted permit,
# an exhausted pool, mandatory exclusivity or sufficient substitutability.
STAGE = [
    ("share_right", r"передача части .+доли"),
    ("priority", r"приоритет при конкурирующих|доля доступного выпуска"),
    ("joint_production", r"совместный выпуск"),
    ("permission", r"разрешени|допуск|согласование судна|право |подтверждение резервн|документы о|готовности и соответствия|локального ограничения|условия тепловых"),
    ("substitution", r"заме[нщ]|альтернатив"),
    ("qualification", r"проверка соответствия|совместимост|подбор |квалификац"),
    ("allocation", r"лимит |план покрытия|доступ к заказу|доступ к запасам|доступ к окну|свободное место|окно грузового"),
    ("access", r"доступ|переправ|выход|транзит|оборот|перевалк|отгрузк|транспорт|доставк|перевозк|снабжени|перестрахован"),
    ("production", r"производств|изготовлен|добыч|выпуск|сжижен|подготовк|интеграц|генераци|экспонирован|разделк"),
    ("supply", r"поставк|приток|пополнени|обеспечени|наличие|питание|электроэнергия|загрузк|ёмкость")]


def dependency(r):
    stage = norm(r["stage"])
    match = next(((name, re.search(pattern, stage).group(0)) for name, pattern in STAGE
                  if re.search(pattern, stage)), ("requirement", ""))
    mode, span = match
    review = [k for k, token in [
        ("independence", "независим|общи[ехй]|происхождени"), ("access", "разреш|право|допуск|доступ"),
        ("quantity", "объ[её]м|мощност|дол[яию]|квот|количеств|предел|остат"),
        ("time", "дат[аеуы]|срок|период|момент|д[не][нейя]"), ("inventory", "запас|склад|остат"),
        ("substitution", "замен|замещ|альтернатив|обход|резерв"), ("contract", "договор|соглашен|контракт"),
        ("identity", "назван|именно|артикул|конкретн|принадлеж|владельц|спецификац|исполнен")]
        if re.search(token, norm(r["check"]))]
    confirmed = r["status"] == "confirmed"
    flags = ["no_volume", "check_" + ("specifics" if not review else review[0])]
    tests = {}
    if confirmed:
        if mode == "permission":
            tests["permit"] = bools("permission", ["granted", "valid_for_request"],
                                    ["and", "granted", "valid_for_request"])
        if mode in ("qualification", "substitution"):
            tests["qualified"] = bools("qualified", ["compatible", "approved", "ready_by_deadline"],
                                       ["and", "compatible", "approved", "ready_by_deadline"])
        if mode == "share_right":
            tests["transfer"] = program("transfer", {"released": "?u", "held": "?u", "remaining": "?u"},
                        {"within": ["and", ["at_least", "held", "released"],
                                    ["at_least", "remaining", "released"]],
                         "left": ["difference", "held", "released"]},
                        nonnegative=["held", "remaining", "released"])
        if "доступ зависел от согласованной цены и работающей мощности" in norm(r["limit"]):
            tests["access"] = bools("commercial_access", ["price_agreed", "operating"],
                                    ["and", "price_agreed", "operating"])
    return form("needs" if confirmed else "open", {}, tests,
                "evidence_limit" if confirmed else "unconfirmed", *flags,
                mode=mode, stage_evidence=span, review=review, admitted_path=confirmed,
                purpose={"confirmed": "historical_requirement", "candidate": "investigate",
                         "narrowed": "limit_inference"}[r["status"]],
                common_input=len(r.get("consumers", [])) > 1,
                common_volume_established=False, status=r["status"])
