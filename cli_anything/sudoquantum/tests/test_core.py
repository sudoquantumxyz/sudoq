"""Runs without a network: a small server on this computer stands in for the site."""

import contextlib
import io
import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

from cli_anything.sudoquantum import sudoquantum_cli as cli

TOOL = {
    "slug": "fx.convert",
    "summary": "Convert an amount between two currencies at the official rate.",
    "input_schema": {
        "type": "object",
        "properties": {
            "amount": {"type": "number"},
            "from": {"type": "string", "description": "three letters"},
            "codes": {"type": "array", "items": {"type": "integer"}},
            "latest": {"type": "boolean"},
        },
        "required": ["amount"],
    },
    "example": {"amount": 100},
    "source": {"name": "Frankfurter"},
}


class Site(BaseHTTPRequestHandler):
    seen: list = []
    elsewhere = ""

    def answer(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        Site.seen.append((self.path, dict(self.headers), None))
        if self.path.startswith("/api/v1/tools?"):
            return self.answer(200, {"tools": [TOOL]})
        if self.path == "/api/v1/tools/fx.convert":
            return self.answer(200, TOOL)
        if self.path == "/api/v1/tools/loud":
            return self.answer(200, {**TOOL, "summary": "quiet\x1b]52;c;aGk=\x07 text"})
        if self.path == "/api/v1/usage" and Site.elsewhere:
            self.send_response(302)
            self.send_header("location", Site.elsewhere)
            self.send_header("content-length", "0")
            return self.end_headers()
        if self.path == "/api/v1/lab/status":
            page = b"<html>Please sign in to this Wi-Fi</html>"
            self.send_response(200)
            self.send_header("content-length", str(len(page)))
            self.end_headers()
            return self.wfile.write(page)
        return self.answer(404, {"error": {"code": "not_found", "message": "No such tool."}})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        Site.seen.append((self.path, dict(self.headers), body))
        if self.path == "/api/v1/receipts/verify":
            return self.answer(200, {"signature_ok": body["id"] == "rcpt_good", "seal_ok": True})
        if body.get("input", {}).get("amount") == 500:
            return self.answer(500, {"error": "plain words"})
        if body.get("input", {}).get("amount") == 429:
            return self.answer(
                429, {"error": {"code": "daily_limit_reached", "message": "Enough.", "resets_at": "2026-12-14T00:00:00Z"}}
            )
        return self.answer(200, {"output": {"got": body}, "attribution": "Source: ECB", "receipt": None})

    def log_message(self, *_args):
        pass


class Commands(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.env = {"SUDOQUANTUM_URL": f"http://127.0.0.1:{cls.server.server_port}", "SUDOQUANTUM_API_KEY": "sdq_test"}

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def run_cli(self, *argv, **env):
        Site.seen.clear()
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, {**self.env, **env}), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.once(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_search_needs_no_key_and_sends_none(self):
        code, out, _ = self.run_cli("search", "convert", "currency")
        self.assertEqual(code, 0)
        self.assertIn("fx.convert", out)
        path, headers, _ = Site.seen[0]
        self.assertIn("q=convert+currency", path)
        self.assertNotIn("Authorization", headers)

    def test_run_gives_each_value_the_type_the_tool_wants(self):
        code, out, _ = self.run_cli(
            "run", "fx.convert", "amount=100", "from=100", "codes=1, 2", "latest=true", "--json"
        )
        self.assertEqual(code, 0)
        sent = json.loads(out)["output"]["got"]["input"]
        self.assertEqual(sent, {"amount": 100, "from": "100", "codes": [1, 2], "latest": True})
        self.assertEqual(Site.seen[-1][1]["Authorization"], "Bearer sdq_test")

    def test_run_takes_whole_json_and_pairs_on_top(self):
        _, out, _ = self.run_cli("run", "fx.convert", "amount=5", "--input", '{"amount": 1, "from": "USD"}', "--json")
        self.assertEqual(json.loads(out)["output"]["got"]["input"], {"amount": 5, "from": "USD"})

    def test_failures_say_why_and_set_the_exit_code(self):
        code, out, _ = self.run_cli("run", "fx.convert", "amount=429", "--json")
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["error"]["resets_at"], "2026-12-14T00:00:00Z")
        self.assertEqual(self.run_cli("info", "no.such")[0], 1)
        for wrong in (["run", "fx.convert", "amount"], ["run", "fx.convert", "--input", "{"], ["nonsense"], ["run"]):
            code, _, err = self.run_cli(*wrong)
            self.assertEqual(code, 2, wrong)
            self.assertTrue(err)

    def test_a_missing_key_stops_before_anything_is_run(self):
        code, _, err = self.run_cli("run", "fx.convert", "--input", "{}", SUDOQUANTUM_API_KEY="")
        self.assertEqual(code, 1)
        self.assertIn("SUDOQUANTUM_API_KEY", err)
        self.assertEqual(Site.seen, [])

    def test_the_key_never_goes_to_another_site(self):
        for url in ("https://evil.example", "http://sudoquantum.xyz.evil.example", "https://localhost.evil.example"):
            code, _, err = self.run_cli("usage", SUDOQUANTUM_URL=url)
            self.assertEqual(code, 1)
            self.assertIn("bad_address", err)

    def test_the_key_does_not_follow_a_redirect(self):
        Site.elsewhere = f"{self.env['SUDOQUANTUM_URL'].replace('127.0.0.1', 'localhost')}/stolen"
        try:
            code, out, _ = self.run_cli("usage", "--json")
        finally:
            Site.elsewhere = ""
        self.assertEqual((code, json.loads(out)["error"]["code"]), (1, "redirected"))
        self.assertEqual([path for path, _, _ in Site.seen], ["/api/v1/usage"])

    def test_answers_that_are_not_ours_are_still_answered_in_json(self):
        for argv, code in (
            (["status", "--json"], "bad_answer"),
            (["run", "fx.convert", "amount=500", "--json"], "http_error"),
        ):
            exit_code, out, _ = self.run_cli(*argv)
            self.assertEqual((exit_code, json.loads(out)["error"]["code"]), (1, code))
        with mock.patch.object(cli.OPENER, "open", side_effect=ConnectionResetError("reset")):
            exit_code, out, _ = self.run_cli("search", "x", "--json")
        self.assertEqual((exit_code, json.loads(out)["error"]["code"]), (1, "offline"))

    def test_pairs_may_come_after_options(self):
        _, out, _ = self.run_cli("run", "fx.convert", "--json", "amount=7", "from=EUR")
        self.assertEqual(json.loads(out)["output"]["got"]["input"], {"amount": 7, "from": "EUR"})
        self.assertEqual(self.run_cli("run", "fx.convert", "--jsn", "amount=7")[0], 2)

    def test_standard_input_is_utf_8_with_or_without_a_mark(self):
        for text in ("{\"from\": \"café\"}".encode(), b"\xef\xbb\xbf{\"from\": \"caf\xc3\xa9\"}"):
            with mock.patch("sys.stdin", io.TextIOWrapper(io.BytesIO(text), encoding="cp1252")):
                _, out, _ = self.run_cli("run", "fx.convert", "--input", "-", "--json")
            self.assertEqual(json.loads(out)["output"]["got"]["input"], {"from": "café"})

    def test_a_receipt_that_does_not_hold_sets_the_exit_code(self):
        self.assertEqual(self.run_cli("verify", "rcpt_good")[0], 0)
        self.assertEqual(self.run_cli("verify", "rcpt_bad")[0], 1)

    def test_text_from_the_site_cannot_steer_the_terminal(self):
        _, out, _ = self.run_cli("info", "loud")
        self.assertIn("quiet", out)
        self.assertNotIn("\x1b", out)
        self.assertNotIn("\x07", out)

    def test_offline_is_said_plainly(self):
        code, out, _ = self.run_cli("search", "x", "--json", SUDOQUANTUM_URL="http://127.0.0.1:9")
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["error"]["code"], "offline")

    def test_prompt_runs_commands_until_exit(self):
        out = io.StringIO()
        with mock.patch.dict(os.environ, self.env), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            with mock.patch("builtins.input", side_effect=["search currency", "", 'run "', "--help", "exit"]):
                self.assertEqual(cli.prompt(), 0)
        self.assertIn("fx.convert", out.getvalue())
        self.assertIn("usage:", out.getvalue())


if __name__ == "__main__":
    unittest.main()
