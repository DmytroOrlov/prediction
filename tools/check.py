"""Offline checks for a clean checkout, Python 3.9+."""
import io
import re
import subprocess
import sys
import zipfile
import tempfile
from pathlib import Path
import catalog
import graph

root = graph.ROOT
graph.require(catalog.render() == (root/"docs/INDEX.md").read_text(encoding="utf-8"),
              "Run python tools/catalog.py --write")
for f in [root/"README.md",root/"AGENTS.md",root/"graph/README.md",*catalog.DOCS.rglob("*.md")]:
    for ref in re.findall(r"\]\(([^)]+)\)", f.read_text(encoding="utf-8")):
        if "://" not in ref:
            graph.require((f.parent/ref.split("#")[0]).exists(), f"{f} -> {ref}")
with zipfile.ZipFile(io.BytesIO(graph.archive())) as z:
    print(graph.check(z))
    graph.require(graph.bridge(z), "No event bindings in pilot snapshot")
    with tempfile.TemporaryDirectory() as tmp:
        saved = graph.INDEX
        graph.INDEX = Path(tmp)
        graph.index(z)
        for p in graph.INDEX.iterdir():
            graph.require(p.read_bytes() == (saved/p.name).read_bytes(), p.name)
        graph.INDEX = saved
for folder in ("pilot","pilot/previous"):
    subprocess.run([sys.executable,"-m","unittest"],cwd=root/folder,check=True)
subprocess.run([sys.executable, "-m", "unittest", "tools.test_graph_api", "tools.test_news", "tools.test_news_claims", "tools.test_news_b1"], cwd=root, check=True)
print("OK: graph, index, pilot joins, docs, pilot, historical and explorer tests")
