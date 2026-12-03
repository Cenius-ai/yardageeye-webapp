#!/usr/bin/env python3
"""YardageEye -- quilt fabric bolt stock, cut lists and restock flags.

A single-file, standard-library-only command line tool::

    python3 yardageeye.py add --colorway "Kona Sky" --yards 3
    python3 yardageeye.py cutlist --block 12x12 --grid 2x2 --count 3 --check --colorway "Kona Sky"

All state lives in one JSON document chosen by this precedence::

    --store PATH   >   $YARDAGEEYE_STORE   >   <script dir>/yardageeye-data.json

Exit codes: 0 success or OK verdict, 1 user or validation error,
2 SHORT verdict from ``cutlist --check`` and nothing else.
"""

import argparse
import json
import math
import os
import sys
import tempfile
from datetime import datetime, timezone

PROG = "yardageeye.py"
VERSION = "1.0.0"

STORE_VERSION = 1
DEFAULT_STORE_NAME = "yardageeye-data.json"
ENV_STORE = "YARDAGEEYE_STORE"

DEFAULT_CONFIG = {"wof_in": 42.0, "seam_in": 0.25, "low_yardage": 2.0}
EIGHTH_YARD = 0.125
TOLERANCE = 1e-6

EXIT_OK = 0
EXIT_USER = 1
EXIT_SHORT = 2

RULE = "\u2500"  # box-drawing horizontal, the only chrome the tables get


# --------------------------------------------------------------------------
# errors
# --------------------------------------------------------------------------
class UserError(Exception):
    """A problem the user can fix: a bad flag, an unknown colorway, short stock."""


class StoreError(UserError):
    """The JSON store cannot be read or written."""


# --------------------------------------------------------------------------
# terminal styling (terminal-dark surface, one accent: oklch(0.58 0.12 260))
# --------------------------------------------------------------------------
class Style:
    """ANSI styling that switches itself off for pipes, NO_COLOR and --no-color.

    Colour is never the only signal: every accent-coloured word also reads as
    plain text ("LOW", "SHORT", a heading).
    """

    BOLD = "1"
    DIM = "2"
    ACCENT = "1;38;2;79;122;193"  # #4f7ac1, the committed accent

    def __init__(self, enabled):
        self.enabled = bool(enabled)

    def _wrap(self, text, code):
        if not self.enabled or not text:
            return text
        return "\033[" + code + "m" + text + "\033[0m"

    def heading(self, text):
        return self._wrap(text, self.BOLD)

    def muted(self, text):
        return self._wrap(text, self.DIM)

    def accent(self, text):
        return self._wrap(text, self.ACCENT)


# --------------------------------------------------------------------------
# formatting
# --------------------------------------------------------------------------
def fmt_num(value, places=4, keep_decimal=False):
    """Trim a float for display: 6.0 -> '6', with keep_decimal -> '6.0'."""
    text = "{0:.{1}f}".format(float(value), places)
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text in ("", "-0"):
        text = "0"
    if keep_decimal and "." not in text:
        text += ".0"
    return text


def fmt_size(value):
    """Inch sizes keep one decimal so column values stay comparable."""
    return fmt_num(value, places=4, keep_decimal=True)


def fmt_yards(value):
    """Yards trim trailing zeros: 3.0 -> '3', 0.375 -> '0.375'."""
    return fmt_num(value, places=3)


def fmt_exact(value):
    """Exact yardage is displayed to two decimals (the verdict uses it unrounded)."""
    return "{0:.2f}".format(float(value))


def ceil_eighth(value):
    """Round up to the next 1/8 yard; suggestions are never short."""
    if value <= 0:
        return 0.0
    steps = math.ceil(round(value / EIGHTH_YARD, 9))
    return round(steps * EIGHTH_YARD, 3)


def now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


# --------------------------------------------------------------------------
# store: path resolution, load, atomic save
# --------------------------------------------------------------------------
def script_dir():
    return os.path.dirname(os.path.abspath(__file__))


def resolve_store_path(args):
    """--store (either position) > $YARDAGEEYE_STORE > <script dir>/yardageeye-data.json."""
    explicit = getattr(args, "store_cmd", None) or getattr(args, "store_global", None)
    if explicit:
        return os.path.abspath(os.path.expanduser(explicit))
    from_env = os.environ.get(ENV_STORE, "").strip()
    if from_env:
        return os.path.abspath(os.path.expanduser(from_env))
    return os.path.join(script_dir(), DEFAULT_STORE_NAME)


def empty_store():
    return {"version": STORE_VERSION, "config": dict(DEFAULT_CONFIG), "bolts": {}}


def _as_number(value, field, path):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise StoreError("store {0} has a non-numeric {1}".format(path, field))
    number = float(value)
    if math.isnan(number) or math.isinf(number):
        raise StoreError("store {0} has a non-finite {1}".format(path, field))
    return number


def _load_config(raw, path):
    config = dict(DEFAULT_CONFIG)
    incoming = raw.get("config") or {}
    if not isinstance(incoming, dict):
        raise StoreError("store {0} has a config that is not an object".format(path))
    for field in ("wof_in", "seam_in", "low_yardage"):
        if field in incoming and incoming[field] is not None:
            config[field] = _as_number(incoming[field], field, path)
    if config["wof_in"] <= 0:
        raise StoreError("store {0} has wof_in <= 0".format(path))
    if config["seam_in"] < 0:
        raise StoreError("store {0} has a negative seam_in".format(path))
    if config["low_yardage"] < 0:
        raise StoreError("store {0} has a negative low_yardage".format(path))
    return config


def _load_bolts(raw, path):
    incoming = raw.get("bolts") or {}
    if not isinstance(incoming, dict):
        raise StoreError("store {0} has bolts that are not an object".format(path))
    bolts = {}
    for key, record in incoming.items():
        if not isinstance(record, dict):
            raise StoreError("store {0} has a bolt that is not an object ({1})".format(path, key))
        display = record.get("colorway")
        if not isinstance(display, str) or not display.strip():
            raise StoreError("store {0} has a bolt without a colorway ({1})".format(path, key))
        yards = _as_number(record.get("yards", 0.0), "yards", path)
        if yards < 0:
            raise StoreError("store {0} has a negative yardage for {1}".format(path, display))
        override = record.get("low_yardage")
        override = None if override is None else _as_number(override, "low_yardage", path)
        if override is not None and override < 0:
            raise StoreError("store {0} has a negative low_yardage for {1}".format(path, display))
        bolts[str(key)] = {
            "colorway": display.strip(),
            "key": str(key),
            "yards": yards,
            "low_yardage": override,
            "updated_at": str(record.get("updated_at") or ""),
        }
    return bolts


def load_store(path):
    """Read the store; a missing file is an empty store and is never created."""
    if not os.path.exists(path):
        return empty_store()
    try:
        with open(path, "r", encoding="utf-8") as handle:
            raw = json.load(handle)
    except json.JSONDecodeError as exc:
        raise StoreError(
            "store {0} is not readable JSON ({1} at line {2})".format(path, exc.msg, exc.lineno)
        )
    except OSError as exc:
        raise StoreError("cannot read store {0}: {1}".format(path, exc.strerror or exc))
    if not isinstance(raw, dict):
        raise StoreError("store {0} is not a JSON object".format(path))
    version = raw.get("version", STORE_VERSION)
    if version != STORE_VERSION:
        raise StoreError(
            "store {0} is version {1}; this build reads version {2}".format(
                path, version, STORE_VERSION
            )
        )
    return {
        "version": STORE_VERSION,
        "config": _load_config(raw, path),
        "bolts": _load_bolts(raw, path),
    }


def save_store(path, store):
    """Write atomically: a temp file in the same directory, then os.replace."""
    directory = os.path.dirname(path) or "."
    try:
        os.makedirs(directory, exist_ok=True)
    except OSError as exc:
        raise StoreError("cannot create {0}: {1}".format(directory, exc.strerror or exc))
    handle = None
    try:
        handle = tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=directory,
            prefix=".yardageeye-",
            suffix=".tmp",
            delete=False,
        )
        temp_path = handle.name
        with handle:
            json.dump(store, handle, indent=2, sort_keys=True, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
    except OSError as exc:
        if handle is not None:
            _remove_quietly(getattr(handle, "name", ""))
        raise StoreError("cannot write store {0}: {1}".format(path, exc.strerror or exc))
    except BaseException:
        if handle is not None:
            _remove_quietly(getattr(handle, "name", ""))
        raise


def _remove_quietly(path):
    if not path:
        return
    try:
        os.unlink(path)
    except OSError:
        pass


# --------------------------------------------------------------------------
# bolts
# --------------------------------------------------------------------------
def clean_colorway(name):
    return " ".join(name.split())


def colorway_key(name):
    return clean_colorway(name).casefold()


def sorted_bolts(store):
    return sorted(store["bolts"].values(), key=lambda bolt: bolt["key"])


def effective_low(bolt, config, override=None):
    """Per-bolt override wins, then a listing override, then the configured default."""
    if bolt.get("low_yardage") is not None:
        return float(bolt["low_yardage"])
    if override is not None:
        return float(override)
    return float(config["low_yardage"])


def is_low(bolt, config, override=None):
    return bolt["yards"] <= effective_low(bolt, config, override) + TOLERANCE


def new_bolt(display, key):
    return {
        "colorway": display,
        "key": key,
        "yards": 0.0,
        "low_yardage": None,
        "updated_at": now_iso(),
    }


def require_bolt(store, name):
    """Look a colorway up case-insensitively; an unknown one points at `add`."""
    key = colorway_key(name)
    bolt = store["bolts"].get(key)
    if bolt is None:
        raise UserError(
            "--colorway {0} is not stocked - add it first with: "
            "{1} add --colorway {2} --yards 2".format(
                quoted(name), PROG, quoted(clean_colorway(name))
            )
        )
    return bolt


def quoted(name):
    text = clean_colorway(name)
    return '"' + text + '"' if any(ch.isspace() for ch in text) else text


# --------------------------------------------------------------------------
# validation helpers, all called before any store mutation
# --------------------------------------------------------------------------
def require_positive(value, flag):
    if value is None:
        return None
    if value <= 0:
        raise UserError("{0} must be greater than 0 (got {1})".format(flag, fmt_num(value)))
    return float(value)


def require_non_negative(value, flag):
    if value is None:
        return None
    if value < 0:
        raise UserError("{0} must be 0 or greater (got {1})".format(flag, fmt_num(value)))
    return float(value)


def parse_block(text):
    """'12x12' -> (12.0, 12.0); every failure names --block and its range."""
    cleaned = text.lower().replace(" ", "").replace("*", "x").replace("\u00d7", "x")
    parts = cleaned.split("x")
    if len(parts) != 2 or not all(parts):
        raise UserError(
            '--block expects WIDTHxHEIGHT joined by "x" (got {0!r}); try --block 12x12'.format(text)
        )
    try:
        width, height = float(parts[0]), float(parts[1])
    except ValueError:
        raise UserError(
            '--block expects two numbers joined by "x" (got {0!r}); try --block 12x12'.format(text)
        )
    if width <= 0 or height <= 0:
        raise UserError(
            "--block needs both sides greater than 0 (got {0!r})".format(text)
        )
    return width, height


def parse_grid(text):
    """'2x2' -> (2, 2) with integer axes."""
    cleaned = text.lower().replace(" ", "").replace("*", "x").replace("\u00d7", "x")
    parts = cleaned.split("x")
    if len(parts) != 2 or not all(parts):
        raise UserError(
            '--grid expects COLSxROWS joined by "x" (got {0!r}); try --grid 2x2'.format(text)
        )
    try:
        cols, rows = int(parts[0]), int(parts[1])
    except ValueError:
        raise UserError(
            '--grid expects whole numbers joined by "x" (got {0!r}); try --grid 2x2'.format(text)
        )
    if cols < 1 or rows < 1:
        raise UserError(
            "--grid needs both axes 1 or greater (got {0!r})".format(text)
        )
    return cols, rows


# --------------------------------------------------------------------------
# rendering helpers (aligned terminal columns)
# --------------------------------------------------------------------------
def render_table(headers, rows, aligns, color_last=None):
    widths = [len(header) for header in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))

    def render_line(cells):
        parts = []
        last = len(cells) - 1
        for index, cell in enumerate(cells):
            padded = (
                cell.rjust(widths[index]) if aligns[index] == "r" else cell.ljust(widths[index])
            )
            if index == last:
                padded = padded.rstrip()
                if color_last is not None and cell.strip() in color_last:
                    padded = color_last[cell.strip()](padded)
            parts.append(padded)
        return "  ".join(parts)

    rule = RULE * (sum(widths) + 2 * (len(widths) - 1))
    lines = [render_line(headers), rule]
    lines.extend(render_line(row) for row in rows)
    lines.append(rule)
    return "\n".join(lines)


def render_pairs(pairs, label_width):
    return "\n".join(
        "{0}  {1}".format(label.ljust(label_width), value) for label, value in pairs
    )


def emit(payload, as_json):
    if as_json:
        print(json.dumps(payload, indent=2, sort_keys=True))


# --------------------------------------------------------------------------
# commands
# --------------------------------------------------------------------------
def cmd_add(args, style):
    yards = require_positive(args.yards, "--yards")
    override = require_non_negative(args.low, "--low")
    display = clean_colorway(args.colorway)
    if not display:
        raise UserError("--colorway must not be empty; try --colorway \"Kona Sky\"")
    key = colorway_key(display)
    path = resolve_store_path(args)
    store = load_store(path)

    bolt = store["bolts"].get(key)
    created = bolt is None
    if created:
        bolt = new_bolt(display, key)
        store["bolts"][key] = bolt
    bolt["yards"] = round(bolt["yards"] + yards, 4)
    if override is not None:
        bolt["low_yardage"] = override
    bolt["updated_at"] = now_iso()
    save_store(path, store)

    if args.json:
        emit(
            {
                "action": "add",
                "colorway": bolt["colorway"],
                "key": bolt["key"],
                "added_yards": yards,
                "yards": bolt["yards"],
                "low_yardage": bolt["low_yardage"],
                "effective_low_yardage": effective_low(bolt, store["config"]),
                "low": is_low(bolt, store["config"]),
                "created": created,
                "store": path,
            },
            True,
        )
        return EXIT_OK

    print(
        "Added {0} yd to {1} - {2} yd on hand".format(
            fmt_yards(yards), bolt["colorway"], fmt_yards(bolt["yards"])
        )
    )
    print(style.muted("New bolt in the store." if created else "Topped up the existing bolt."))
    if is_low(bolt, store["config"]):
        print(
            style.muted(
                "At or below {0} yd - see: {1} low".format(
                    fmt_yards(effective_low(bolt, store["config"])), PROG
                )
            )
        )
    print(style.muted("Store: " + path))
    return EXIT_OK


def cmd_list(args, style):
    path = resolve_store_path(args)
    store = load_store(path)
    config = store["config"]
    bolts = sorted_bolts(store)

    if args.json:
        emit(
            {
                "action": "list",
                "store": path,
                "count": len(bolts),
                "low_count": sum(1 for bolt in bolts if is_low(bolt, config)),
                "bolts": [
                    {
                        "colorway": bolt["colorway"],
                        "key": bolt["key"],
                        "yards": bolt["yards"],
                        "low_yardage": bolt["low_yardage"],
                        "effective_low_yardage": effective_low(bolt, config),
                        "low": is_low(bolt, config),
                        "updated_at": bolt["updated_at"],
                    }
                    for bolt in bolts
                ],
            },
            True,
        )
        return EXIT_OK

    if not bolts:
        print(
            "No bolts yet - add one with: {0} add --colorway Kona Sky --yards 3".format(PROG)
        )
        return EXIT_OK

    rows = []
    low_count = 0
    for bolt in bolts:
        low = is_low(bolt, config)
        low_count += 1 if low else 0
        rows.append(
            [
                bolt["colorway"],
                fmt_yards(bolt["yards"]) + " yd",
                fmt_yards(effective_low(bolt, config)) + " yd",
                "LOW" if low else "ok",
            ]
        )
    print(style.heading("Bolts on hand"))
    print(
        render_table(
            ["Colorway", "On hand", "Low at", "Status"],
            rows,
            ["l", "r", "r", "l"],
            color_last={"LOW": style.accent},
        )
    )
    print(
        style.muted(
            "{0} bolt{1} - {2} low - low threshold {3} yd - store: {4}".format(
                len(bolts),
                "" if len(bolts) == 1 else "s",
                low_count,
                fmt_yards(config["low_yardage"]),
                path,
            )
        )
    )
    return EXIT_OK


def cmd_use(args, style):
    yards = require_positive(args.yards, "--yards")
    path = resolve_store_path(args)
    store = load_store(path)
    config = store["config"]
    bolt = require_bolt(store, args.colorway)

    if yards > bolt["yards"] + TOLERANCE:
        raise UserError(
            "cannot use {0} yd of {1} - only {2} yd is on hand".format(
                fmt_yards(yards), bolt["colorway"], fmt_yards(bolt["yards"])
            )
        )
    bolt["yards"] = round(max(0.0, bolt["yards"] - yards), 4)
    bolt["updated_at"] = now_iso()
    save_store(path, store)
    low = is_low(bolt, config)

    if args.json:
        emit(
            {
                "action": "use",
                "colorway": bolt["colorway"],
                "used_yards": yards,
                "remaining_yards": bolt["yards"],
                "low": low,
                "effective_low_yardage": effective_low(bolt, config),
                "store": path,
            },
            True,
        )
        return EXIT_OK

    line = "Used {0} yd of {1} - {2} yd left".format(
        fmt_yards(yards), bolt["colorway"], fmt_yards(bolt["yards"])
    )
    print(line + (" (LOW)" if low else ""))
    if low:
        print(
            style.muted(
                "At or below {0} yd - restock with: {1} restock --colorway {2} --yards 4".format(
                    fmt_yards(effective_low(bolt, config)), PROG, quoted(bolt["colorway"])
                )
            )
        )
    return EXIT_OK


def cmd_restock(args, style):
    yards = require_positive(args.yards, "--yards")
    path = resolve_store_path(args)
    store = load_store(path)
    config = store["config"]
    bolt = require_bolt(store, args.colorway)

    bolt["yards"] = round(bolt["yards"] + yards, 4)
    bolt["updated_at"] = now_iso()
    save_store(path, store)
    low = is_low(bolt, config)

    if args.json:
        emit(
            {
                "action": "restock",
                "colorway": bolt["colorway"],
                "added_yards": yards,
                "yards": bolt["yards"],
                "low": low,
                "effective_low_yardage": effective_low(bolt, config),
                "store": path,
            },
            True,
        )
        return EXIT_OK

    line = "Restocked {0} yd of {1} - {2} yd on hand".format(
        fmt_yards(yards), bolt["colorway"], fmt_yards(bolt["yards"])
    )
    print(line + (" (LOW)" if low else ""))
    return EXIT_OK


def cmd_low(args, style):
    override = require_non_negative(args.low, "--low")
    path = resolve_store_path(args)
    store = load_store(path)
    config = store["config"]
    bolts = sorted_bolts(store)
    flagged = []
    for bolt in bolts:
        if is_low(bolt, config, override):
            threshold = effective_low(bolt, config, override)
            shortfall = max(0.0, threshold - bolt["yards"])
            flagged.append(
                {
                    "colorway": bolt["colorway"],
                    "key": bolt["key"],
                    "yards": bolt["yards"],
                    "threshold": threshold,
                    "shortfall_yards": shortfall,
                    "suggested_restock_yards": ceil_eighth(shortfall),
                }
            )
    flagged.sort(key=lambda item: (-item["shortfall_yards"], item["key"]))
    listing_threshold = override if override is not None else config["low_yardage"]

    if args.json:
        emit(
            {
                "action": "low",
                "store": path,
                "threshold_yardage": listing_threshold,
                "bolt_count": len(bolts),
                "low_count": len(flagged),
                "bolts": flagged,
            },
            True,
        )
        return EXIT_OK

    if not flagged:
        if not bolts:
            print(
                "Nothing at or below {0} yd - no bolts in the store yet".format(
                    fmt_yards(listing_threshold)
                )
            )
        else:
            print(
                "Nothing at or below {0} yd - {1} {2} stocked".format(
                    fmt_yards(listing_threshold),
                    len(bolts),
                    "bolt is" if len(bolts) == 1 else "bolts are",
                )
            )
        print(style.muted("Stock up any time with: {0} add --colorway Kona Sky --yards 3".format(PROG)))
        return EXIT_OK

    rows = []
    for item in flagged:
        rows.append(
            [
                item["colorway"],
                fmt_yards(item["yards"]) + " yd",
                fmt_yards(item["threshold"]) + " yd",
                fmt_yards(item["shortfall_yards"]) + " yd",
                fmt_yards(item["suggested_restock_yards"]) + " yd",
            ]
        )
    print(style.heading("Restock flags"))
    print(
        render_table(
            ["Colorway", "On hand", "Low at", "Short", "Restock"],
            rows,
            ["l", "r", "r", "r", "r"],
        )
    )
    print(
        style.muted(
            "{0} low bolt{1} - threshold {2} yd - restock suggestions rounded up to 1/8 yd "
            "- store: {3}".format(
                len(flagged),
                "" if len(flagged) == 1 else "s",
                fmt_yards(listing_threshold),
                path,
            )
        )
    )
    print(
        style.muted(
            "Restock with: {0} restock --colorway {1} --yards {2}".format(
                PROG,
                quoted(flagged[0]["colorway"]),
                fmt_yards(flagged[0]["suggested_restock_yards"] or EIGHTH_YARD),
            )
        )
    )
    return EXIT_OK


def build_cutlist(args, store):
    """Geometry + yardage; raises UserError for anything the user can fix."""
    block_w, block_h = parse_block(args.block)
    cols, rows = parse_grid(args.grid)
    count = args.count
    if count is None or count < 1:
        raise UserError("--count must be 1 or greater (got {0})".format(count))

    finished_w = block_w / cols
    finished_h = block_h / rows
    for side, pieces, axis in ((block_w, cols, "columns"), (block_h, rows, "rows")):
        quotient = side / pieces
        if abs(round(quotient) - quotient) > TOLERANCE:
            raise UserError(
                "{0} in is not evenly divisible by {1} {2} - pick a grid that splits the "
                "block evenly (for example --grid {1}x{3})".format(
                    fmt_num(side), pieces, axis, rows
                )
            )

    config = store["config"]
    seam = config["seam_in"]
    wof = config["wof_in"]
    pieces_per_block = cols * rows
    total_pieces = pieces_per_block * count
    cut_w = finished_w + 2 * seam
    cut_h = finished_h + 2 * seam
    exact_yards = (total_pieces * cut_w * cut_h) / (wof * 36.0)

    return {
        "block_w": block_w,
        "block_h": block_h,
        "grid_cols": cols,
        "grid_rows": rows,
        "block_count": count,
        "finished_piece_w": finished_w,
        "finished_piece_h": finished_h,
        "pieces_per_block": pieces_per_block,
        "total_pieces": total_pieces,
        "cut_piece_w": cut_w,
        "cut_piece_h": cut_h,
        "seam_in": seam,
        "wof_in": wof,
        "exact_yards": exact_yards,
        "display_yards": ceil_eighth(exact_yards),
        "colorway": None,
        "on_hand_yards": None,
        "verdict": None,
        "shortfall_yards": 0.0,
        "suggested_restock_yards": 0.0,
    }


def apply_stock_check(args, store, result):
    if not args.check:
        if args.colorway:
            raise UserError(
                "--colorway is only used with --check; add --check to compare against a bolt "
                "on hand, e.g. --check --colorway {0}".format(quoted(args.colorway))
            )
        return
    if not args.colorway:
        raise UserError(
            "--check needs --colorway NAME - name the bolt to compare against, e.g. "
            "--check --colorway Kona Sky"
        )
    bolt = require_bolt(store, args.colorway)
    result["colorway"] = bolt["colorway"]
    result["on_hand_yards"] = bolt["yards"]
    if bolt["yards"] + TOLERANCE >= result["exact_yards"]:
        result["verdict"] = "OK"
        result["shortfall_yards"] = 0.0
        result["suggested_restock_yards"] = 0.0
    else:
        shortfall = max(0.0, result["exact_yards"] - bolt["yards"])
        result["verdict"] = "SHORT"
        result["shortfall_yards"] = shortfall
        result["suggested_restock_yards"] = ceil_eighth(shortfall)


def cmd_cutlist(args, style):
    path = resolve_store_path(args)
    store = load_store(path)
    result = build_cutlist(args, store)
    apply_stock_check(args, store, result)

    if args.json:
        emit(dict(result, action="cutlist", store=path), True)
        return EXIT_SHORT if result["verdict"] == "SHORT" else EXIT_OK

    print(
        style.heading(
            "Cut list - {0} x {1} in block, {2} x {3} grid, {4} block{5}".format(
                fmt_num(result["block_w"]),
                fmt_num(result["block_h"]),
                result["grid_cols"],
                result["grid_rows"],
                result["block_count"],
                "" if result["block_count"] == 1 else "s",
            )
        )
    )
    pairs = [
        (
            "Finished piece",
            "{0} x {1} in".format(
                fmt_size(result["finished_piece_w"]), fmt_size(result["finished_piece_h"])
            ),
        ),
        (
            "Cut size",
            "{0} x {1} in  (seam {2} in per side)".format(
                fmt_size(result["cut_piece_w"]),
                fmt_size(result["cut_piece_h"]),
                fmt_num(result["seam_in"], places=4),
            ),
        ),
        ("Pieces per block", str(result["pieces_per_block"])),
        ("Total pieces", str(result["total_pieces"])),
        ("Fabric width", "{0} in  (wof)".format(fmt_size(result["wof_in"]))),
        (
            "Yardage needed",
            "{0} yd exact - {1} yd rounded up to 1/8 yd".format(
                fmt_exact(result["exact_yards"]), fmt_yards(result["display_yards"])
            ),
        ),
    ]
    print(RULE * 54)
    print(render_pairs(pairs, 17))

    if not args.check:
        print(
            style.muted(
                "Add --check --colorway NAME to compare this cut list against a bolt on hand."
            )
        )
        return EXIT_OK

    print()
    print(style.heading("Stock check"))
    print(RULE * 54)
    stock_pairs = [
        ("Colorway", result["colorway"]),
        (
            "On hand",
            "{0} yd  (low at {1} yd)".format(
                fmt_yards(result["on_hand_yards"]),
                fmt_yards(effective_low(store["bolts"][colorway_key(result["colorway"])], store["config"])),
            ),
        ),
        ("Required", "{0} yd exact".format(fmt_exact(result["exact_yards"]))),
    ]
    if result["verdict"] == "OK":
        spare = result["on_hand_yards"] - result["exact_yards"]
        stock_pairs.append(("Verdict", "OK - {0} yd to spare".format(fmt_exact(spare))))
    else:
        stock_pairs.append(
            ("Verdict", "SHORT - {0} yd short".format(fmt_exact(result["shortfall_yards"])))
        )
        stock_pairs.append(
            (
                "Suggested restock",
                "{0} yd  (rounded up to 1/8 yd)".format(
                    fmt_yards(result["suggested_restock_yards"])
                ),
            )
        )
    print(render_pairs(stock_pairs, 17))
    print(style.muted("Store: " + path))
    return EXIT_SHORT if result["verdict"] == "SHORT" else EXIT_OK


def cmd_config(args, style):
    path = resolve_store_path(args)
    store = load_store(path)
    config = store["config"]

    wof = require_positive(args.wof, "--wof")
    seam = require_non_negative(args.seam, "--seam")
    low = require_non_negative(args.low_yardage, "--low")
    changed = False
    if wof is not None:
        config["wof_in"] = wof
        changed = True
    if seam is not None:
        config["seam_in"] = seam
        changed = True
    if low is not None:
        config["low_yardage"] = low
        changed = True
    if changed:
        store["config"] = config
        save_store(path, store)

    if args.json:
        emit(
            {
                "action": "config",
                "store": path,
                "changed": changed,
                "config": dict(config),
            },
            True,
        )
        return EXIT_OK

    print(style.heading("Config - store: " + path))
    print(RULE * 54)
    pairs = [
        ("wof_in", "{0} in  (usable fabric width)".format(fmt_size(config["wof_in"]))),
        ("seam_in", "{0} in  (per side)".format(fmt_num(config["seam_in"], places=4))),
        ("low_yardage", "{0} yd  (restock threshold)".format(fmt_size(config["low_yardage"]))),
    ]
    print(render_pairs(pairs, 11))
    if changed:
        print(style.muted("Saved."))
    elif all(abs(config[field] - DEFAULT_CONFIG[field]) <= TOLERANCE for field in DEFAULT_CONFIG):
        print(style.muted("Set one with: {0} config --wof 44".format(PROG)))
    return EXIT_OK


# --------------------------------------------------------------------------
# argument parsing
# --------------------------------------------------------------------------
TOP_EPILOG = """Examples:
  Add a colorway, price a cut list, then check the shelf covers it:
    python3 yardageeye.py add --colorway "Kona Sky" --yards 3
    python3 yardageeye.py cutlist --block 12x12 --grid 2x2 --count 3 --check --colorway "Kona Sky"
"""

ADD_EPILOG = """Examples:
  python3 yardageeye.py add --colorway "Kona Sky" --yards 3
"""

LIST_EPILOG = """Examples:
  python3 yardageeye.py list
"""

USE_EPILOG = """Examples:
  python3 yardageeye.py use --colorway "Kona Sky" --yards 1.5
"""

RESTOCK_EPILOG = """Examples:
  python3 yardageeye.py restock --colorway "Kona Snow" --yards 4
"""

LOW_EPILOG = """Examples:
  python3 yardageeye.py low --low 3
"""

CUTLIST_EPILOG = """Examples:
  Add the colorway first, then check the shelf against the cut list:
    python3 yardageeye.py add --colorway "Kona Sky" --yards 3
    python3 yardageeye.py cutlist --block 12x12 --grid 2x2 --count 3 --check --colorway "Kona Sky"
"""

CONFIG_EPILOG = """Examples:
  python3 yardageeye.py config --wof 44 --seam 0.125 --low 3
"""


class YardageEyeParser(argparse.ArgumentParser):
    """argparse error() normally exits 2, which is reserved here for SHORT only."""

    def error(self, message):
        usage = self.format_usage().rstrip()
        raise UserError("{0}\n{1}".format(message, usage))

    def exit(self, status=0, message=None):
        if message:
            sys.stderr.write(message)
        raise SystemExit(status)


def add_store_flag(parser, dest, in_subcommand=False):
    parser.add_argument(
        "--store",
        dest=dest,
        metavar="PATH",
        default=None,
        help=(
            "JSON store to read and write (default: {0} in the script directory, "
            "or ${1})".format(DEFAULT_STORE_NAME, ENV_STORE)
            if not in_subcommand
            else argparse.SUPPRESS
        ),
    )


def build_parser():
    parser = YardageEyeParser(
        prog=PROG,
        description=(
            "YardageEye - quilt fabric bolt stock by colorway, cut-list yardage from block\n"
            "dimensions, and low-yardage restock flags.\n"
            "One local JSON store, no network, no accounts; every command is scriptable."
        ),
        epilog=TOP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    add_store_flag(parser, "store_global")
    parser.add_argument(
        "--no-color",
        dest="no_color",
        action="store_true",
        help="never emit ANSI colour (also honours NO_COLOR)",
    )
    parser.add_argument(
        "--version", action="version", version="YardageEye {0}".format(VERSION)
    )
    subparsers = parser.add_subparsers(dest="command", metavar="<command>")

    def new_subparser(name, help_text, description, epilog):
        sub = subparsers.add_parser(
            name,
            help=help_text,
            description=description,
            epilog=epilog,
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )
        add_store_flag(sub, "store_cmd", in_subcommand=True)
        sub.add_argument(
            "--json",
            dest="json",
            action="store_true",
            help="print a stable JSON document instead of human text",
        )
        return sub

    add = new_subparser(
        "add",
        "create a bolt for a colorway, or top up the existing bolt",
        "Add yardage to a colorway. A colorway is created on first use and topped up\n"
        "afterwards; colorway matching ignores case and keeps the first spelling.",
        ADD_EPILOG,
    )
    add.add_argument("--colorway", required=True, metavar="NAME", help="colorway name, e.g. \"Kona Sky\"")
    add.add_argument("--yards", required=True, type=float, metavar="N", help="yards to add, greater than 0")
    add.add_argument(
        "--low",
        dest="low",
        type=float,
        default=None,
        metavar="N",
        help="per-bolt low-yardage override, 0 or greater (default: the configured threshold)",
    )

    lst = new_subparser(
        "list",
        "list every bolt with on-hand yardage and its LOW marker",
        "List all bolts sorted by colorway with on-hand yardage, the threshold in force\n"
        "and a LOW marker. Reads never create the store file.",
        LIST_EPILOG,
    )
    lst.set_defaults(handler=cmd_list)

    use = new_subparser(
        "use",
        "deduct cut yardage from a bolt",
        "Deduct cut fabric from a bolt and report what is left. Refuses to overdraw\n"
        "and refuses zero or negative yardage.",
        USE_EPILOG,
    )
    use.add_argument("--colorway", required=True, metavar="NAME", help="colorway to cut from")
    use.add_argument("--yards", required=True, type=float, metavar="N", help="yards to cut, greater than 0")

    restock = new_subparser(
        "restock",
        "add purchased yardage back onto an existing bolt",
        "Increase on-hand stock for a bolt that already exists and echo the new yardage.",
        RESTOCK_EPILOG,
    )
    restock.add_argument("--colorway", required=True, metavar="NAME", help="colorway to restock")
    restock.add_argument("--yards", required=True, type=float, metavar="N", help="yards to add, greater than 0")

    low = new_subparser(
        "low",
        "list bolts at or below threshold with a restock suggestion",
        "List every bolt at or below its threshold, most urgent first, with the shortfall\n"
        "to threshold and a restock suggestion rounded up to the nearest 1/8 yard.",
        LOW_EPILOG,
    )
    low.add_argument(
        "--low",
        dest="low",
        type=float,
        default=None,
        metavar="N",
        help="threshold to use for this listing only, 0 or greater (stored config untouched)",
    )

    cutlist = new_subparser(
        "cutlist",
        "turn block dimensions into finished sizes, piece counts and yardage",
        "Subdivide a block into pieces, add seam allowance, and total the yardage; with\n"
        "--check, compare the exact requirement against one bolt on hand.",
        CUTLIST_EPILOG,
    )
    cutlist.add_argument("--block", required=True, metavar="WxH", help="finished block size in inches, e.g. 12x12")
    cutlist.add_argument("--grid", required=True, metavar="CxR", help="pieces across x down, e.g. 2x2")
    cutlist.add_argument("--count", required=True, type=int, metavar="N", help="how many blocks, 1 or greater")
    cutlist.add_argument(
        "--check",
        dest="check",
        action="store_true",
        help="compare the required yardage against on-hand stock (needs --colorway)",
    )
    cutlist.add_argument("--colorway", default=None, metavar="NAME", help="colorway to check, used with --check")

    config = new_subparser(
        "config",
        "show or set the wof, seam and low-yardage defaults",
        "Show the default usable fabric width, seam allowance and low-yardage threshold,\n"
        "or persist any subset of them. The next cutlist and low run pick them up.",
        CONFIG_EPILOG,
    )
    config.add_argument("--wof", type=float, default=None, metavar="N", help="usable fabric width in inches, greater than 0")
    config.add_argument("--seam", type=float, default=None, metavar="N", help="seam allowance per side in inches, 0 or greater")
    config.add_argument(
        "--low",
        dest="low_yardage",
        type=float,
        default=None,
        metavar="N",
        help="low-yardage threshold in yards, 0 or greater",
    )

    add.set_defaults(handler=cmd_add)
    use.set_defaults(handler=cmd_use)
    restock.set_defaults(handler=cmd_restock)
    low.set_defaults(handler=cmd_low)
    cutlist.set_defaults(handler=cmd_cutlist)
    config.set_defaults(handler=cmd_config)
    return parser


def make_style(args):
    if getattr(args, "no_color", False):
        return Style(False)
    if os.environ.get("NO_COLOR"):
        return Style(False)
    if os.environ.get("TERM") == "dumb":
        return Style(False)
    try:
        return Style(sys.stdout.isatty())
    except (AttributeError, ValueError):
        return Style(False)


def main(argv=None):
    parser = build_parser()
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        parser.print_help()
        return EXIT_OK
    try:
        args = parser.parse_args(argv)
        if not getattr(args, "command", None):
            parser.print_help()
            return EXIT_OK
        style = make_style(args)
        return args.handler(args, style)
    except UserError as exc:
        sys.stderr.write("Error: {0}\n".format(exc))
        return EXIT_USER
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except OSError:
            pass
        return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
