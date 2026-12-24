"""Offline local explorer. Standalone HTML snapshots use the exact same API result."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from urllib.parse import urlparse, parse_qs

TEMPLATE = Path(__file__).with_name("graph_viewer.html")


def standalone(result):
    return TEMPLATE.read_text(encoding="utf-8").replace(
        "/* INITIAL */null", json.dumps(result, ensure_ascii=False).replace("<", "\\u003c"))


def serve(graph, port=8765):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlparse(self.path)
            params = parse_qs(url.query)
            def value(key, default=""):
                return params.get(key, [default])[0]
            try:
                if url.path == "/":
                    data = TEMPLATE.read_text(encoding="utf-8")
                    mime = "text/html"
                elif url.path == "/search":
                    data = json.dumps(graph.search(value("q"), limit=50), ensure_ascii=False)
                    mime = "application/json"
                elif url.path == "/explore":
                    data = json.dumps(graph.explore(value("id"), int(value("depth", "3")),
                                                    value("geo") or None), ensure_ascii=False)
                    mime = "application/json"
                else:
                    self.send_error(404)
                    return
            except (KeyError, ValueError) as exc:
                self.send_error(400, str(exc))
                return
            payload = data.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(payload)
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"Offline Graph Explorer: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
