"""Apply the same per-response output budget to Codex and DeepSeek Harness."""

import json
import os
import threading
from contextlib import contextmanager
from http.client import HTTPException, HTTPSConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from secrets import compare_digest

MAX_OUTPUT_TOKENS = int(os.environ.get("MEAL_MAX_OUTPUT_TOKENS", "32768"))
if not 1 <= MAX_OUTPUT_TOKENS <= 128_000:
    raise ValueError("MEAL_MAX_OUTPUT_TOKENS must be between 1 and 128000.")


@contextmanager
def codex_responses_url(model: str):
    # Codex 0.170 has no max_output_tokens setting. Without an explicit cap,
    # OpenRouter reserves up to 65,536 output tokens even for a short tool call.
    bearer = "Bearer " + os.environ["OPENROUTER_KEY"]

    class Responses(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path != "/responses":
                return self.send_error(404)
            if not compare_digest(self.headers.get("Authorization", ""), bearer):
                return self.send_error(403)
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if body["model"] != model:
                return self.send_error(400, "Unexpected model")
            body["max_output_tokens"] = MAX_OUTPUT_TOKENS
            upstream = HTTPSConnection("openrouter.ai", timeout=180)
            try:
                try:
                    upstream.request(
                        "POST",
                        "/api/v1/responses",
                        json.dumps(body),
                        {"Authorization": bearer, "Content-Type": "application/json"},
                    )
                    response = upstream.getresponse()
                except (OSError, HTTPException):
                    return self.send_error(502, "Could not reach OpenRouter")
                self.send_response(response.status)
                for name in ["Content-Type", "Retry-After"]:
                    if value := response.getheader(name):
                        self.send_header(name, value)
                self.end_headers()
                while chunk := response.read1(65536):
                    self.wfile.write(chunk)
            finally:
                upstream.close()

        def log_message(self, fmt, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Responses) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            worker.join()
