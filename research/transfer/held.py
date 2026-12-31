"""Regressions only, after disclosure. Expectations in Git predate the first answer read."""
from collections import Counter
from .algebra import check
from .dynamics import qty
from .inventory import ROOT
from .ledger import csv_file
from .reader import stable
from .storage import load
from .witness import T0, T1, T2

EXPECTED = ROOT / "docs/simulation/transfer/EXPECTATIONS.md"


def verify(g, folder):
    selected = load(ROOT / "research/transfer/register.json")["selection"]
    held = selected["held"]
    pairs = [row.split("|")[1:3] for row in EXPECTED.read_text(encoding="utf-8").splitlines()
             if row.startswith("| ") and row[2] in "ELBN"]
    expected = {key.strip(): text.strip() for key, text in pairs}
    check(set(expected) == {k for record in held.values() for k in record["examples"].values()},
          "split changed")
    view, results = g.slice(), {}
    all_selected = {stable(k) for k in g.core if g.rows[k]["p"]["cluster"] in held}
    check(len(all_selected) == selected["excluded_ids"], "held families")

    def record(uid, passed, value, difference="", first=""):
        check(passed, ("regression", uid, value))
        key, = view.lookup(uid)
        check(stable(key) in all_selected and uid not in results, uid)
        results[uid] = (uid, key, g.rows[key]["p"]["cluster"], expected[uid], first or value, value,
                        difference or "Нет", "partial" if difference else "agrees")

    p = g.rows["E/E0361"]["p"]
    record("E0361", p["opposite"] == "E0362" and p["meaning"]["action"] == "decrease" and
           p["raw_scope"] == "Экспорт СПГ США" and not g.guards["E/E0361"],
           "Снижение, экспорт СПГ США, E0362. Нет теста внезапности.",
           "Нет различия быстрого и медленного снижения, критерий неизвестен.")
    p = g.rows["E/E0976"]["p"]["meaning"]
    record("E0976", p["mode"] == "scenario" and p["action"] == "acceleration" and
           "коллапс" in p["underlying_process"] and not p["episode"],
           "Ускорение, процесс — " + p["underlying_process"] + ". Нет частоты и эпизода.",
           "Ошибка первого чтения исправлена общим правилом. Масштаб и скорость остались текстом.",
           "Метка increase для ускоренного коллапса. Ложное направление.")
    ratio = g.test("test/E/E4023/share", dict(part=qty(6, "cash"), total=qty(10, "cash")))["percentage"]
    level = qty(ratio, "%")
    key = "test/E/E4023/level"
    answers = [g.test(key, dict(level=level, threshold=t))["test"] for t in (None, qty(50, "%"))]
    record("E4023", ratio == 60 and answers == [None, True] and
           g.rows["E/E4023"]["p"]["raw_scope"] == "Облачные сервисы",
           "Доля 60%. Без порога неизвестно, при 50% истина. Учебно.")
    result = g.test("test/E/E4771/change", dict(base=qty(100, "km"), now=qty(110, "km")))
    p = g.rows["E/E4771"]["p"]
    record("E4771", p["opposite"] == "E4777" and result == dict(direction=True, delta=10, test=None)
           and p["raw_scope"] == "Экспорт СПГ США", "Рост +10 км, значимость неизвестна, E4777. Учебно.")
    for code, a, b, op in (
            ("L07047", "E6124", "E2230", "modify"), ("L07601", "E6469", "E0701", "cause"),
            ("L07842", "E6620", "E0731", "signal"), ("L10784", "E1616", "E1618", "conflict"),
            ("L13390", "E7022", "E0812", "feedback")):
        row = g.relation("L/" + code)
        check(row["op"] == op and row["endpoints"] == ["E/" + a, "E/" + b] and not row["automatic"], code)
        name, = row["guard"]
        prefix = a + (" ↔ " if op == "conflict" else " → ") + b + ". "
        if op == "modify":
            late = g.test(name, dict(high=True, observed=T2, shock=T1, applicable=True,
                                   valid_at_shock=True, already_counted=False))
            record(code, row["target"] == ["L/L01261"] and not late["eligible_for_review"] and
                   row["activation"] == "DECREASE_ABS_EFFECT", prefix + "Ослабление L01261. После шока ложь.")
        if op == "cause":
            paid = g.test(name, dict(pressure_change=T0, event=T1, priced_in=True))
            record(code, not paid["test"] and g.window("L/" + code, T0) == [T0, "2024-01-31T00:00:00Z"],
                   prefix + "0–30 дней, полностью учтённое изменение не проходит.")
        if op == "signal":
            late = g.test(name, dict(received=T1, physical_start=T0, decision=T2))
            record(code, late["nowcast_only"] and not late["leading"] and
                   g.window("L/" + code, T0) == ["2023-12-02T00:00:00Z", T0],
                   prefix + "Сигнал до 30 дней, после начала только nowcast.")
        if op == "conflict":
            same = dict.fromkeys(g.rows[name]["p"]["in"], "X")
            record(code, row["direction"] == "UNDIRECTED" and g.test(name, same)["comparable"] and
                   not g.test(name, dict(same, a_period="other"))["comparable"],
                   prefix + "Разные периоды несопоставимы.")
        if op == "feedback":
            simultaneous = g.test(name, dict(initial=T1, reaction=T1, new_timestamp=True))
            record(code, row["timing"] == "NEXT_EPISODE" and not simultaneous["test"] and
                   g.window("L/" + code, T0) == ["2024-01-08T00:00:00Z", "2024-12-31T00:00:00Z"],
                   prefix + "Реакция 7–365 дней. Одновременность не подходит.")
    for uid, user, source, start, end, loss in [
            ("B023", "KR-HF", "JP-PERMIT", "2019-07-04", "2021-06-01",
             "Предел переноса оценки между классами чистоты в тексте."),
            ("B035", "CA-GASOLINE", "CA-BLEND", "2019-05-15", "2025-05-06",
             "Рецептура и отсутствие трубопровода в тексте. Даты партии нет.")]:
        key = view.latest["B/" + uid]
        p = g.rows[key]["p"]
        record(uid, (p["since"], p["until"]) == (start, end) and
               ("object/" + source, key) in g.slice(on=start).up["object/" + user] and
               "B/" + uid not in g.slice(on=end).active and not p["meaning"]["common_volume_established"],
               user + " → " + source + " [" + start + ", " + end + "). " + p["meaning"]["mode"], loss)
    for uid, status, loss in [("N003", "narrowed", "Конкретные исключённые материалы только в тексте."),
                              ("B117", "candidate", "Срок словами и граница регионального сравнения в тексте.")]:
        k = view.latest["B/" + uid]
        r = g.rows[k]
        record(uid, r["p"]["status"] == status and r["op"] == "open" and
               not ({"input", "user"} & set(r["roles"])) and not g.guards[k],
               status + ", " + r["p"]["meaning"]["mode"] + ", нет пути.", loss)

    check(set(results) == set(expected), "holdout incomplete")
    csv_file(folder / "holdout.csv", [results[k] for k in expected],
             ["id", "key", "family", "source_expectation", "first_read", "regression", "difference", "result"])
    return dict(held_ids=len(all_selected), families=len(held), reviewed=len(results),
                initial_wrong_tag=["E0976"], current=Counter(r[-1] for r in results.values()))
