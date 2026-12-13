# sudoq

Every [Sudo Quantum](https://sudoquantum.xyz) tool from a terminal, for people and for agents that have a shell: exchange rates, weather, packages, vulnerabilities, papers, web pages, quantum circuits, true quantum randomness, post-quantum keys and signed receipts. One free key, over 130 tools.

```console
$ sudoq search convert currency
fx.convert                 Convert an amount between two currencies at the official rate.

$ sudoq run fx.convert amount=100 from=USD to=IDR
{
  "amount": 100,
  "from": "USD",
  "to": "IDR",
  "rate": 18391,
  "result": 1839100,
  "date": "2026-12-11",
  "source": "ecb"
}
```

## Install

```sh
pip install https://sudoquantum.xyz/cli/cli_anything_sudoquantum-1.0.0-py3-none-any.whl
```

or from the source:

```sh
pip install git+https://github.com/sudoquantumxyz/sudoq.git
```

It needs Python 3.10 or newer and no other packages.

## Set your key

Running tools needs a free key from [sudoquantum.xyz/dashboard/keys](https://sudoquantum.xyz/dashboard/keys). `sudoq` reads it from the environment and stores nothing:

```sh
export SUDOQUANTUM_API_KEY=…          # macOS and Linux
$env:SUDOQUANTUM_API_KEY = "…"        # Windows PowerShell
```

`search`, `info`, `status` and `verify` work without a key. The key is sent to sudoquantum.xyz and nowhere else, also when an answer points to another address.

## Commands

| command                       | what it does                                                                           |
| ----------------------------- | -------------------------------------------------------------------------------------- |
| `sudoq search WORDS`          | find tools by what they do                                                             |
| `sudoq info TOOL`             | what a tool does and what it wants                                                     |
| `sudoq run TOOL name=value …` | run it; `--input '{…}'` takes the whole input as JSON, `--input -` from standard input |
| `sudoq verify RECEIPT`        | check a signed receipt by its id or link                                               |
| `sudoq usage`                 | today's limits and counts of your key                                                  |
| `sudoq status`                | what is open right now                                                                 |

Add `--json` to any command and it answers in JSON. Without a command, `sudoq` opens a prompt. It ends with 0 when it worked, 1 when the site refused, could not be reached or a receipt did not hold, and 2 when the command was wrong.

If Windows does not let `sudoq` start, `python -m sudoq` does the same.

## For agents

[SKILL.md](https://github.com/sudoquantumxyz/sudoq/blob/main/skills/cli-anything-sudoquantum/SKILL.md) holds the rules and the commands. Agents that speak MCP can connect to `https://sudoquantum.xyz/mcp` instead and get the same tools.

`sudoq` follows the conventions of [CLI-Anything](https://github.com/HKUDS/CLI-Anything), so it is also installed as `cli-anything-sudoquantum`. It is made by Sudo Quantum and is not part of that project.

## Security

Found a problem? Please write to hello@sudoquantum.xyz instead of opening an issue. [SECURITY.md](https://github.com/sudoquantumxyz/sudoq/blob/main/SECURITY.md) says more.

## Licence

MIT. The data that tools return has its own sources and licences; every answer names them.
