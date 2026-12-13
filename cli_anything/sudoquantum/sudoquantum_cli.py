"""sudoq: every Sudo Quantum tool from a terminal.

Follows the conventions of CLI-Anything: each command answers in JSON with --json, the command without arguments opens
a prompt, and skills/SKILL.md tells an agent how to use it. Needs nothing but Python, and talks to one address only.
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import shlex
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, NoReturn

from . import __version__

BASE = "https://sudoquantum.xyz"
KEY_VARIABLE = "SUDOQUANTUM_API_KEY"
TIMEOUT_S = 90


class Failure(Exception):
    """Something the person or the agent can act on."""

    def __init__(self, code: str, message: str, **more: Any) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.more = more


def base_url() -> str:
    """The site. A copy running on this computer can be used with SUDOQUANTUM_URL; a key goes nowhere else."""
    url = os.environ.get("SUDOQUANTUM_URL", BASE).rstrip("/")
    host = urllib.parse.urlsplit(url).hostname
    if url != BASE and host not in ("localhost", "127.0.0.1"):
        raise Failure("bad_address", f"SUDOQUANTUM_URL may only name {BASE} or a server on this computer.")
    return url


class StayHere(urllib.request.HTTPRedirectHandler):
    """Refuses redirects: the standard handler would send the key along to wherever one points."""

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> NoReturn:
        raise Failure("redirected", f"The site pointed to {newurl[:200]}, and the key goes to no other address.")


OPENER = urllib.request.build_opener(StayHere)


def call(method: str, path: str, body: Any = None, keyed: bool = False) -> Any:
    """One request. Every answer is JSON, and so is every refusal."""
    headers = {"accept": "application/json", "user-agent": f"sudoq/{__version__}"}
    key = os.environ.get(KEY_VARIABLE, "").strip()
    if keyed:
        if not key:
            raise Failure(
                "missing_api_key",
                f"Set {KEY_VARIABLE} first. A free key: {BASE}/dashboard/keys",
            )
        headers["authorization"] = f"Bearer {key}"
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["content-type"] = "application/json"
    request = urllib.request.Request(base_url() + path, data=data, headers=headers, method=method)
    try:
        with OPENER.open(request, timeout=TIMEOUT_S) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        try:
            refused = json.loads(error.read())["error"]
            known = {k: v for k, v in refused.items() if k not in ("code", "message")}
            raise Failure(str(refused["code"]), str(refused["message"]), **known) from None
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, AttributeError):
            raise Failure("http_error", f"The site answered with status {error.code}.") from None
    except ValueError:
        raise Failure("bad_answer", f"{base_url()} did not answer in JSON. Is there a login page in between?") from None
    except (OSError, http.client.HTTPException) as error:
        raise Failure("offline", f"Could not reach {base_url()}: {getattr(error, 'reason', error)}") from None


def plain(text: str) -> str:
    """Text from the site without control characters, which could steer the terminal."""
    return "".join(c for c in text if c in "\n\t" or unicodedata.category(c) != "Cc")


# ---------------------------------------------------------------- input


def typed(text: str, schema: dict[str, Any]) -> Any:
    """`amount=100` is a number where the tool wants one, and a word where it does not."""
    kinds = schema.get("type") or [s.get("type") for s in schema.get("anyOf", [])]
    kinds = kinds if isinstance(kinds, list) else [kinds]
    if "string" in kinds:
        return text
    if "array" in kinds and not text.lstrip().startswith("["):
        return [typed(part.strip(), schema.get("items", {})) for part in text.split(",") if part.strip()]
    try:
        return json.loads(text)
    except ValueError:
        return text


def read_input(pairs: list[str], raw: str | None, schema: dict[str, Any]) -> dict[str, Any]:
    """Input from `name=value` pairs, from --input, or from standard input with `--input -`."""
    value: dict[str, Any] = {}
    if raw is not None:
        try:
            # Standard input is read as UTF-8 whatever the terminal's code page, with or without a byte order mark.
            value = json.loads(sys.stdin.buffer.read().decode("utf-8-sig") if raw == "-" else raw)
        except ValueError as error:
            raise Failure("invalid_input", f"--input is not valid JSON: {error}") from None
        if not isinstance(value, dict):
            raise Failure("invalid_input", "--input has to be a JSON object.")
    fields = schema.get("properties", {})
    for pair in pairs:
        name, sign, text = pair.partition("=")
        if not sign:
            raise Failure("invalid_input", f'"{pair}" is not name=value.')
        value[name] = typed(text, fields.get(name, {}))
    return value


# ---------------------------------------------------------------- commands: each returns data, and how to say it


def search(args: argparse.Namespace) -> tuple[Any, str]:
    query = urllib.parse.urlencode({"q": " ".join(args.words), "limit": args.limit})
    found = call("GET", f"/api/v1/tools?{query}")
    lines = [f"{t['slug']:<26} {t['summary']}" for t in found["tools"]]
    return found, "\n".join(lines) or "No tool knows those words."


def info(args: argparse.Namespace) -> tuple[Any, str]:
    tool = call("GET", f"/api/v1/tools/{urllib.parse.quote(args.tool)}")
    fields = tool["input_schema"].get("properties", {})
    needed = tool["input_schema"].get("required", [])
    lines = [tool["slug"], tool["summary"], ""]
    for name, schema in fields.items():
        kind = schema.get("type", "value")
        kind = "/".join(kind) if isinstance(kind, list) else kind
        about = " ".join(filter(None, ["needed" if name in needed else "", schema.get("description", "")]))
        lines.append(f"  {name:<18} {kind:<9} {about}".rstrip())
    lines += ["", f"Example: {json.dumps(tool['example'], ensure_ascii=False)}", f"Source: {tool['source']['name']}"]
    return tool, "\n".join(lines)


def run(args: argparse.Namespace) -> tuple[Any, str]:
    path = f"/api/v1/tools/{urllib.parse.quote(args.tool)}"
    # The schema is only needed to tell numbers from words.
    schema = call("GET", path)["input_schema"] if args.pairs else {}
    answer = call("POST", f"{path}/run", {"input": read_input(args.pairs, args.input, schema)}, keyed=True)
    text = json.dumps(answer["output"], indent=2, ensure_ascii=False)
    if answer.get("receipt"):
        text += f"\n\nReceipt: {answer['receipt']['url']}"
    if answer.get("attribution"):
        text += f"\n\n{answer['attribution']}"
    return answer, text


def verify(args: argparse.Namespace) -> tuple[Any, str]:
    result = call("POST", "/api/v1/receipts/verify", {"id": args.receipt.rstrip("/").rsplit("/", 1)[-1]})
    return result, json.dumps(result, indent=2, ensure_ascii=False)


def failed_checks(data: Any) -> bool:
    """Whether a receipt was looked at and did not hold, so that `sudoq verify X && publish` stops."""
    return any(data.get(check) is False for check in ("signature_ok", "merkle_ok", "seal_ok", "rerun_ok"))


def usage(_args: argparse.Namespace) -> tuple[Any, str]:
    answer = call("GET", "/api/v1/usage", keyed=True)
    return answer, json.dumps(answer, indent=2, ensure_ascii=False)


def status(_args: argparse.Namespace) -> tuple[Any, str]:
    lab = call("GET", "/api/v1/lab/status")
    noise = lab["entropy"]
    return lab, (
        f"Quantum noise: {noise['pool_bytes'] // 1024} KB in stock"
        if noise["connected"]
        else "Quantum noise: not connected"
    )


# ---------------------------------------------------------------- the command line


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise Failure("usage", f"{message}. See: sudoq --help")


def build_parser() -> argparse.ArgumentParser:
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="answer in JSON")
    parser = Parser(
        prog="sudoq",
        description="Every Sudo Quantum tool from a terminal. Without a command it opens a prompt.",
        epilog=f"Running tools needs a free key in {KEY_VARIABLE}: {BASE}/dashboard/keys",
        parents=[shared],
    )
    parser.add_argument("--version", action="version", version=f"sudoq {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="command", parser_class=Parser)

    def command(name: str, action: Any, about: str) -> argparse.ArgumentParser:
        made = commands.add_parser(name, help=about, description=about, parents=[shared])
        made.set_defaults(action=action)
        return made

    p = command("search", search, "find tools by what they do")
    p.add_argument("words", nargs="+")
    p.add_argument("--limit", type=int, default=10)
    p = command("info", info, "what a tool does and what it wants")
    p.add_argument("tool")
    p = command("run", run, "run a tool: sudoq run fx.convert amount=100 from=USD to=IDR")
    p.add_argument("tool")
    p.add_argument("pairs", nargs="*", metavar="name=value")
    p.add_argument("--input", metavar="JSON", help='the whole input as JSON, or "-" to read it from standard input')
    p = command("verify", verify, "check a receipt by its id or link")
    p.add_argument("receipt")
    command("usage", usage, "today's limits and counts of your key")
    command("status", status, "what is open right now")
    return parser


def once(argv: list[str]) -> int:
    """Runs one command. 0: it worked. 1: the site refused, could not be reached, or a receipt did not hold. 2: the
    command was wrong."""
    as_json = "--json" in argv
    try:
        parser = build_parser()
        args, rest = parser.parse_known_args(argv)
        # argparse stops taking name=value at the first option, so `run TOOL --json a=1` leaves some over.
        if rest and getattr(args, "action", None) is run and not any(r.startswith("-") for r in rest):
            args.pairs += rest
        elif rest:
            parser.error(f"unrecognized arguments: {' '.join(rest)}")
        if not getattr(args, "action", None):
            parser.print_help()
            return 0
        data, text = args.action(args)
        print(json.dumps(data, ensure_ascii=False) if as_json else plain(text))
        return 1 if args.action is verify and failed_checks(data) else 0
    except Failure as failure:
        if as_json:
            print(json.dumps({"error": {"code": failure.code, "message": failure.message, **failure.more}}))
        else:
            print(plain(f"{failure.code}: {failure.message}"), file=sys.stderr)
        return 2 if failure.code in ("usage", "invalid_input") else 1


def prompt() -> int:
    """The same commands, one after the other."""
    print(f"sudoq {__version__}. Try: search weather. Leave with exit.")
    while True:
        try:
            line = input("sudoq> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if line in ("exit", "quit"):
            return 0
        if not line:
            continue
        try:
            once(shlex.split(line))
        except ValueError as error:
            print(f"usage: {error}", file=sys.stderr)
        except SystemExit:
            pass  # --help and --version end the parser, not the prompt.


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        # Windows terminals may still default to an old code page, which has no arrows or kets.
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    argv = sys.argv[1:]
    sys.exit(once(argv) if argv or not sys.stdin.isatty() else prompt())


if __name__ == "__main__":
    main()
