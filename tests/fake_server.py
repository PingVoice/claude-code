"""Tiny recording HTTP server for tests. Never touches the real network."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer


class FakeServer:
    def __init__(self, status=202, body=None, routes=None):
        self.status = status
        self.body = body if body is not None else {"message_id": "m-1"}
        # routes: {path: [(status, body) | "drop", ...]}; each path serves its
        # list in order and repeats the last item. "drop" closes the socket
        # without answering (a network error for the client).
        self.routes = {k: list(v) for k, v in (routes or {}).items()}
        self.requests = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length)
                outer.requests.append({
                    "path": self.path,
                    "headers": {k.lower(): v for k, v in self.headers.items()},
                    "body": json.loads(raw.decode("utf-8")) if raw else None,
                })
                status, body = outer.status, outer.body
                queue = outer.routes.get(self.path)
                if queue:
                    item = queue.pop(0) if len(queue) > 1 else queue[0]
                    if item == "drop":
                        self.close_connection = True
                        return
                    if item in ("truncated-200", "truncated-500"):
                        # Promises 50 bytes, sends 5: the client sees IncompleteRead.
                        code = item.split("-")[1]
                        self.wfile.write(("HTTP/1.1 %s X\r\nContent-Length: 50\r\n\r\nshort" % code).encode())
                        self.close_connection = True
                        return
                    status, body = item
                if 300 <= status < 400 and getattr(outer, "redirect_to", None):
                    self.send_response(status)
                    self.send_header("Location", outer.redirect_to)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                payload = json.dumps(body).replace("{base}", outer.url).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        self._httpd = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = "http://127.0.0.1:%d" % self._httpd.server_address[1]
        self._thread = threading.Thread(target=self._httpd.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._httpd.shutdown()
        self._httpd.server_close()
