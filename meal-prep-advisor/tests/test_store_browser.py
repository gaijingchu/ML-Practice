"""Exercise the configured MCP server and Chromium when installed (Docker)."""

import json
import re
import shutil
import subprocess
import threading
import tomllib
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.agent import ROOT
from app.prices import observed_pages


@pytest.mark.skipif(
    not shutil.which("playwright-mcp"), reason="needs the Docker browser"
)
def test_browser_reads_store_specific_rendered_price(tmp_path):
    class Store(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"""<button onclick="choose()">Select Oakland store</button>
                <p id="offer">Choose your pickup store</p><script>function choose() {
                document.getElementById('offer').textContent =
                'Oakland 15213 | Rolled oats 42 oz | $3.19'; }</script>""")

    config = tomllib.loads((ROOT / "harness/codex.toml").read_text())
    browser = config["mcp_servers"]["store_browser"]
    with (
        HTTPServer(("127.0.0.1", 0), Store) as site,
        subprocess.Popen(
            [browser["command"], *browser["args"]],
            cwd=tmp_path,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        ) as proc,
    ):
        threading.Thread(target=site.serve_forever, daemon=True).start()
        seq = 0

        def rpc(method, params):
            nonlocal seq
            seq += 1
            proc.stdin.write(
                json.dumps(
                    {"jsonrpc": "2.0", "id": seq, "method": method, "params": params}
                )
                + "\n"
            )
            proc.stdin.flush()
            for line in proc.stdout:
                reply = json.loads(line)
                if reply.get("id") == seq:
                    return reply["result"]
            pytest.fail("Browser server exited before answering")

        try:
            rpc(
                "initialize",
                {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "meal-price-test", "version": "1"},
                },
            )
            proc.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
            proc.stdin.flush()
            url = f"http://127.0.0.1:{site.server_port}/product/rolled-oats"

            def call(name, args):
                result = rpc("tools/call", {"name": name, "arguments": args})
                assert not result.get("isError"), result
                return "\n".join(part["text"] for part in result["content"])

            page = call("browser_navigate", {"url": url})
            assert url in page and "$3.19" not in page
            snapshot = call("browser_snapshot", {})
            match = re.search(
                r'button "Select Oakland store".*?\[ref=([\w-]+)\]', snapshot
            )
            assert match, snapshot
            ref = match[1]
            call("browser_click", {"target": ref, "element": "Select Oakland store"})
            page = call("browser_snapshot", {})
            assert url in page and "Oakland 15213 | Rolled oats 42 oz | $3.19" in page
        finally:
            proc.stdin.close()
            site.shutdown()
    assert any(
        "Oakland 15213 | Rolled oats 42 oz | $3.19" in snapshot
        for snapshot in observed_pages(tmp_path, "webpage")[url]
    )
