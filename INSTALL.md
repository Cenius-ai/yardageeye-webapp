# Installing YardageEye

YardageEye is one Python file. You can run it with zero installation; the steps below also
install the pinned test runner.

## Prerequisites

| Requirement | Notes |
| --- | --- |
| Python 3.9+ | `python3 --version`. System Python is fine, no virtualenv required. |
| pip | Only for the test suite (`pytest`). The CLI itself imports nothing outside the standard library. |

No system packages, compilers, services or databases are needed. Nothing is downloaded at
runtime and no network access is used by any command.

## Step 1 -- install dependencies

```bash
bash install.sh
```

`install.sh` upgrades `pip`/`setuptools`/`wheel`, installs `requirements.txt` (pytest),
installs the optional console entry point (`pip install -e . --no-build-isolation`, which
puts `yardageeye` on PATH), runs an import self-check, prints `--version`, and **exits**. It
never starts a server, never touches a system package manager and never needs `sudo`.
Re-running it is safe. If the optional editable install fails the script warns and carries
on -- `python3 yardageeye.py` always works.

Prefer to do it by hand:

```bash
python3 -m pip install --upgrade pip setuptools wheel
python3 -m pip install -r requirements.txt
python3 -c "import yardageeye"
```

## Step 2 -- (nothing to migrate or seed)

There is no database and no seed step. The store file is created by the first *write*
(`add`, `use`, `restock`, `config --…`); read commands treat a missing file as an empty
shelf. To start from a clean shelf, delete the store file:

```bash
rm -f yardageeye-data.json
```

## Step 3 -- run it

```bash
python3 yardageeye.py --help
python3 yardageeye.py add --colorway "Kona Sky" --yards 3
python3 yardageeye.py list
```

If `install.sh` put the console entry point on PATH, the same commands are available as
`yardageeye add --colorway "Kona Sky" --yards 3` and so on (identical flags and exit codes).

The store defaults to `yardageeye-data.json` next to `yardageeye.py`. Put it elsewhere with
`--store PATH` or by exporting `YARDAGEEYE_STORE`:

```bash
export YARDAGEEYE_STORE="$HOME/quilting/yardageeye-data.json"
python3 yardageeye.py list
```

Precedence is `--store` > `$YARDAGEEYE_STORE` > `yardageeye-data.json` in the script
directory. YardageEye reads the variable from the process environment; there is no `.env`
loader, so export it (or pass `--store`) rather than relying on a dotenv file.

## Step 4 -- run the tests

```bash
python3 -m pytest
```

Expected: `58 passed`.

## Step 5 -- see the whole product in action

```bash
bash demo.sh
```

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| `Error: store /path/s.json is not readable JSON (...)` | The file was edited by hand and is malformed. Fix the JSON or point `--store` at a new path. |
| `Error: store /path/s.json is version 2; this build reads version 1` | The store was written by a different version. Move it aside; the tool writes version 1. |
| `Error: --check needs --colorway NAME ...` | Add the bolt to compare against: `--check --colorway "Kona Sky"`. |
| `Error: --colorway Mystery is not stocked - add it first with: ...` | The colorway has never been added. Run the suggested `add` command. |
| `Error: 10 in is not evenly divisible by 3 columns` | The grid does not split the block evenly. Pick a grid that divides (for example `--grid 5x5` for a 10 in block). |
| Exit code `1` where you expected a verdict | The invocation itself is wrong (bad flag, unknown bolt). Exit `2` is reserved for a `SHORT` verdict only. |
| No colour in the output | ANSI is off for non-TTY output, when `NO_COLOR` is set, when `TERM=dumb`, or with `--no-color`. |
