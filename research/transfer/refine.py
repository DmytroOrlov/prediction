"""Cumulative, separately replayable comparisons after the first full import."""
import re
from .definitions import program
from .inventory import norm
from .components import components
from .conditions import enrich_link, dependency_tests


def detector(f, r, d):
    q = f["quantities"]["measure"]
    unit, sign = q["unit"], r["Direction"]
    direction = "below" if sign == "DOWN" else "above"
    tests = f["tests"]
    # Relative change of a level is distinct from an absolute shift in its units.
    # No percent interpretation of a signed difference in points by default.
    if unit not in ("pp", "bp"):
        relative = ["percent", "now", "base"]
        mag = (["abs", relative] if sign == "CONDITIONAL" else relative)
        tests["relative"] = program("relative", {"now": unit, "base": unit, "cutoff_pct": "%"},
            {"percent_change": relative, "test": ["and", ["above", ["abs", mag], "cutoff_pct"],
            ["negative" if direction == "below" else "positive", mag]]},
            nonnegative=["cutoff_pct"], parts={"now": "measure", "base": "measure"})
    if unit == "%":
        tests["points"] = program("percentage_points", {"now": "%", "base": "%", "cutoff_pp": "pp"},
            {"points": ["points", "now", "base"], "test": ["above",
            ["points", "base", "now"] if sign == "DOWN" else ["points", "now", "base"], "cutoff_pp"]},
            nonnegative=["cutoff_pp"], parts={"now": "measure", "base": "measure"})
    if not d or f["rule"] != "anomaly/1":
        return
    f["rule"] = "anomaly/2"
    score = ["difference", "base", "now"] if sign == "DOWN" else ["difference", "now", "base"]
    temporal = ["before", "baseline_known", "release"]
    basis = q["basis"]
    inp = {"now": unit, "base": unit, "p95_magnitude": unit, "minimum": unit,
           "baseline_known": "instant", "release": "instant", "new_episode": "bool",
           "window_valid": "bool"}
    if basis == "prior_forecast_else_past_norm":
        inp.update(forecast_available="bool", uses_forecast="bool", uses_past_norm="bool")
        baseline = ["and", temporal, ["same", "forecast_available", "uses_forecast"],
                    ["same", ["not", "uses_forecast"], "uses_past_norm"]]
    elif basis in ("same_period_vintages", "previous_vintage_fixed_horizon"):
        tag = "period" if basis.startswith("same") else "horizon"
        inp.update({tag: "key", "previous_" + tag: "key", "correct_vintages": "bool"})
        baseline = ["and", temporal, ["same", tag, "previous_" + tag], "correct_vintages"]
    else:
        raise ValueError("unknown anomaly baseline")
    cross = ["above", score, "p95_magnitude"]
    if "пересечение" in norm(d["Detection_rule_candidate"]):
        inp["previous_directed_deviation"] = unit
        cross = ["and", cross, ["not", ["above", "previous_directed_deviation", "p95_magnitude"]]]
    else:
        inp["reentry_valid"] = "bool"
        cross = ["and", cross, "reentry_valid"]
    tests["anomaly"] = program("directional_tail", inp,
        {"eligible_base": baseline, "signed_magnitude": score, "tail": cross,
         "candidate": ["and", baseline, "new_episode", "window_valid", cross,
                       ["at_least", score, "minimum"]]},
        nonnegative=["p95_magnitude", "minimum"], parts={"now": "measure", "base": "measure"},
        origin="interpretation_of_draft")
    f["meaning"].update(percentile=95, historical_direction=sign, calibrated=False,
                        convention="strict directional tail, inclusive minimum")
    f["loss"] = "aggregation" if "composite" in f["flags"] else ""


def improve(f, space, row, detection, variant):
    if variant >= 2 and space == "E" and row["Node_Kind"] == "METRIC_CHANGE":
        detector(f, row, detection)
    if variant >= 4:
        if space == "L":
            enrich_link(f, row)
        elif space == "B":
            dependency_tests(f, row)
    if variant >= 5 and space == "E":
        components(f, row)
    return f
