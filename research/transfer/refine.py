"""Cumulative, separately replayable comparisons after the first full import."""
from .definitions import program
from .algebra import check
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
    text = norm(d["Detection_rule_candidate"])
    # This project uses the same Threshold_status for two different instructions.
    # The actual vintage rule specifies only a calibrated cutoff, no chosen percentile.
    if basis == "same_period_vintages":
        check("одного периода по двум винтажам" in text and "калибруемого порога" in text
              and "процентил" not in text, "revision detection contract")
        inp = {"now": unit, "base": unit, "threshold": unit, "period": "key", "previous_period": "key",
               "correct_vintages": "bool", "baseline_known": "instant", "release": "instant"}
        same_period = ["same", "period", "previous_period"]
        baseline = ["and", temporal, same_period, "correct_vintages"]
        exceeds = ["above", score, "threshold"]
        tests["anomaly"] = program("vintage_deviation", inp,
            {"eligible_base": baseline, "signed_magnitude": score, "above_threshold": exceeds,
             "candidate": ["and", baseline, exceeds]}, nonnegative=["threshold"],
            parts={"now": "measure", "base": "measure"}, origin="interpretation_of_draft")
        f["rule"] = "anomaly/3"
        f["meaning"].update(calibrated=False, convention="first and next vintage, strict cutoff",
                            historical_direction=sign)
        f["loss"] = "aggregation" if "composite" in f["flags"] else ""
        return
    check("95-го процентиля" in text, "unjustified percentile")
    inp = {"now": unit, "base": unit, "p95_magnitude": unit, "minimum": unit,
           "baseline_known": "instant", "release": "instant", "new_episode": "bool",
           "window_valid": "bool"}
    if basis == "prior_forecast_else_past_norm":
        inp.update(forecast_available="bool", uses_forecast="bool", uses_past_norm="bool")
        baseline = ["and", temporal, ["same", "forecast_available", "uses_forecast"],
                    ["same", ["not", "uses_forecast"], "uses_past_norm"]]
    elif basis == "previous_vintage_fixed_horizon":
        inp.update(horizon="key", previous_horizon="key", correct_vintages="bool")
        baseline = ["and", temporal, ["same", "horizon", "previous_horizon"], "correct_vintages"]
    else:
        raise ValueError("unknown anomaly baseline")
    cross = ["above", score, "p95_magnitude"]
    if "пересечение" in text:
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
