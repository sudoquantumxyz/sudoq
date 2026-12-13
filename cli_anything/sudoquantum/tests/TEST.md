# Tests

Run them from the root of the repository. They need Python and nothing else, no key and no network: a small server on this computer stands in for the site.

```sh
python -m unittest discover -s cli_anything/sudoquantum/tests -t . -v
```

## What they cover

| test                                         | what would be wrong if it failed                               |
| -------------------------------------------- | -------------------------------------------------------------- |
| search needs no key and sends none           | a key would travel with requests that do not need it           |
| run gives each value the type the tool wants | `amount=100` would arrive as a word, or `from=100` as a number |
| run takes whole JSON and pairs on top        | scripts could not mix `--input` and `name=value`               |
| failures say why and set the exit code       | an agent could not tell a refusal from a typing mistake        |
| a missing key stops before anything is run   | the person would not learn what to do                          |
| the key never goes to another site           | a changed address could steal the key                          |
| offline is said plainly                      | a broken connection would look like a broken tool              |
| the prompt runs commands until exit          | one mistake would close the prompt                             |

## Against the real site

Checked by hand on 13 December 2026 with version 1.0.0, installed with pip on Windows: `search`, `info`, `status`, `verify`, `usage`, and `run` for `fx.convert`, `quantum.simulate` and `github.repo`.
