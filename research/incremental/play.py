"""Isolated entry point. No access to experiments, expectations or converter."""
from pathlib import Path

from research.transfer.storage import load, write
from .network import Network
from .runtime import execute


def play(net, request):
    try:
        return execute(net, request)
    except ValueError as exc:
        return dict(request=request, error=str(exc))


def main():
    graph = Network(load(Path("G.json.gz")))
    requests = load(Path("requests.json"))
    write(Path("traces.json.gz"), [play(graph, req) for req in requests])
