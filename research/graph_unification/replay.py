"""Повтор смешанного опыта из сохранённого G, без импортёра и прежних моделей."""
import json
import sys
from pathlib import Path

from . import examples as ex
from .actors import Actors
from .dynamics import Experiment
from .incidence import Compact
from .model import SNAPSHOT, View, check, utc


def run(backend, content):
    base = list(backend.load(content).records())
    g = View(base, ex.ON)
    stock = "stock/drink"
    answers = dict(
        dependencies=sorted(g.upstream("NIP-RES")),
        alternatives=sorted(g.alternatives(stock)),
        common=sorted(g.common("NIP-RES", "NIP-UK")),
        possible=sorted(g.possible("E0581")))
    with_event = base + ex.strike()
    answers["runs"] = []
    for facts, initial in ((with_event, 24), (ex.switch(with_event, "B093", "outside"), 24),
                           (with_event, 44), (with_event, 24)):
        branch = View(backend(facts).records(), ex.ON)
        outcome = Experiment(branch).run(7, {stock: initial}, starts={"reserve": 2})
        answers["runs"].append(dict(
            source=branch.rows["B093"].ports["input"],
            common=sorted(branch.common("NIP-RES", "NIP-UK")),
            opening=initial, output=outcome.total(stock),
            daily=[d.output for d in outcome.rows[stock]]))
    return answers


def isolated():
    backend = {"A": Actors, "D": Compact}[sys.argv[1]]
    content = Path(sys.argv[2]).read_text(encoding="utf-8")
    utc(SNAPSHOT)  # Стандартный модуль _strptime загружается лениво.
    check(not {"dependencies", "tools.graph"}.intersection(sys.modules), "Исходная модель загружена")

    def forbid_reads(event, args):
        if event in ("open", "socket.connect", "subprocess.Popen"):
            raise RuntimeError("После загрузки G внешнее чтение запрещено")

    sys.addaudithook(forbid_reads)
    print(json.dumps(run(backend, content), sort_keys=True))


if __name__ == "__main__":
    isolated()
