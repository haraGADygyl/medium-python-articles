"""Localhost proxy: logs output_config/thinking of each /v1/messages request, forwards to Anthropic."""

import http.client
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOG = sys.argv[2] if len(sys.argv) > 2 else "requests.jsonl"


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("content-length", 0)))
        try:
            data = json.loads(body)
            with open(LOG, "a") as handle:
                handle.write(json.dumps({"path": self.path, "model": data.get("model"),
                                         "output_config": data.get("output_config"),
                                         "thinking": data.get("thinking"),
                                         "max_tokens": data.get("max_tokens")}) + "\n")
        except Exception as exc:  # noqa: BLE001
            print("log failed", exc, file=sys.stderr)
        upstream = http.client.HTTPSConnection("api.anthropic.com", timeout=600)
        headers = {k: v for k, v in self.headers.items()
                   if k.lower() not in ("host", "content-length", "accept-encoding")}
        upstream.request("POST", self.path, body=body, headers=headers)
        reply = upstream.getresponse()
        self.send_response(reply.status)
        for key, value in reply.getheaders():
            if key.lower() not in ("transfer-encoding", "content-length", "connection",
                                   "content-encoding"):
                self.send_header(key, value)
        self.send_header("connection", "close")
        self.end_headers()
        while chunk := reply.read1(65536):
            self.wfile.write(chunk)
            self.wfile.flush()

    do_GET = do_POST


ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), Handler).serve_forever()
