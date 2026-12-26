"""Сверка с 4.4.1 без исполнения связей и изменения выпуска."""
import csv
import io
import zipfile
from collections import Counter
from pathlib import Path

from tools import graph

DATA = Path(__file__).parent / "data"


def r003():
    """Воспроизвести семь интервалов §3 по закреплённому архиву."""
    groups = [(11213, 11236), (11315, 11330), (15109, 15124), (14343, 14358),
              (11277, 11290), (15069, 15072), (15073, 15075)]
    ids = [f"E{i}" for start, end in groups for i in range(start, end + 1)]
    with zipfile.ZipFile(io.BytesIO(graph.archive())) as z:
        nodes = graph.unique(graph.rows(z, "nodes.csv"), "Event_ID")
        status = graph.unique(graph.rows(z, "integration_status_v0431c.csv"), "Event_ID")
        degree = Counter(edge[key] for edge in graph.rows(z, "edges.csv")
                         for key in ("From_Event_ID", "To_Event_ID"))
    result = io.StringIO()
    out = csv.writer(result, lineterminator="\n")
    out.writerow(["Event_ID", "scope", "direction", "degree", "status"])
    for key in ids:
        node = nodes[key]
        state = status[key]["Graph_status_v0431c"]
        graph.require(not degree[key] and state == "UNLINKED_REVIEW"
                      and node["Execution_Status"] == "HYPOTHESIS_ONLY", key)
        out.writerow([key, node["Scope_Label_Raw"], node["Direction"], degree[key], state])
    graph.require(len(set(ids)) == len(ids) == 93, "R-003")
    return result.getvalue()


if __name__ == "__main__":
    print(r003(), end="")
