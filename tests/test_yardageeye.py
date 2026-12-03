"""Black-box tests for the YardageEye single-file CLI.

Every test drives the real program through subprocess (the way a user runs it),
so exit codes, stream routing and on-disk state are all exercised for real.
"""

import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "yardageeye.py"
STORED_NAME = "yardageeye-data.json"

sys.path.insert(0, str(ROOT))
import yardageeye  # noqa: E402  (import after sys.path setup)


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def clean_env(**overrides):
    env = {key: value for key, value in os.environ.items() if key != "YARDAGEEYE_STORE"}
    env["NO_COLOR"] = "1"
    env.update(overrides)
    return env


def run(*args, store=None, env=None, cwd=None):
    """Run the CLI with a global --store placed BEFORE the subcommand."""
    argv = [sys.executable, str(SCRIPT)]
    if store is not None:
        argv += ["--store", str(store)]
    argv += [str(argument) for argument in args]
    return subprocess.run(
        argv,
        capture_output=True,
        text=True,
        cwd=str(cwd or ROOT),
        env=env if env is not None else clean_env(),
    )


@pytest.fixture()
def store(tmp_path):
    return tmp_path / "s.json"


def seed(store, *entries):
    for colorway, yards, *rest in entries:
        extra = list(rest[0]) if rest else []
        result = run("add", "--colorway", colorway, "--yards", yards, *extra, store=store)
        assert result.returncode == 0, result.stderr
    return store


# --------------------------------------------------------------------------
# T1 - skeleton, exit-code discipline, --store position
# --------------------------------------------------------------------------
def test_bare_invocation_prints_usage_and_exits_zero():
    result = run()
    assert result.returncode == 0
    assert result.stdout.startswith("usage: yardageeye.py")
    for command in ("add", "list", "use", "restock", "low", "cutlist", "config"):
        assert command in result.stdout
    assert "Examples:" in result.stdout


def test_unknown_flag_is_a_user_error_not_a_short_verdict(store):
    result = run("list", "--bogus", store=store)
    assert result.returncode == 1
    assert "--bogus" in result.stderr
    assert result.stderr.startswith("Error:")


def test_non_numeric_value_exits_one_and_names_the_flag(store):
    result = run("add", "--colorway", "Kona Sky", "--yards", "abc", store=store)
    assert result.returncode == 1
    assert "--yards" in result.stderr
    assert not store.exists()


def test_store_flag_works_before_and_after_the_subcommand(tmp_path):
    path = tmp_path / "x.json"
    first = subprocess.run(
        [sys.executable, str(SCRIPT), "--store", str(path), "add", "--colorway", "Kona", "--yards", "1"],
        capture_output=True,
        text=True,
        env=clean_env(),
    )
    assert first.returncode == 0, first.stderr
    second = subprocess.run(
        [sys.executable, str(SCRIPT), "add", "--colorway", "Kona", "--yards", "1", "--store", str(path)],
        capture_output=True,
        text=True,
        env=clean_env(),
    )
    assert second.returncode == 0, second.stderr
    listing = run("list", store=path)
    assert "2 yd" in listing.stdout
    assert listing.stdout.count("Kona") == 1


def test_json_mode_keeps_the_exit_contract(store):
    result = run(
        "cutlist", "--block", "12x12", "--grid", "2x2", "--count", "3", "--json", store=store
    )
    assert result.returncode == 0
    payload = json.loads(result.stdout)
    assert payload["total_pieces"] == 12
    assert payload["verdict"] is None


# --------------------------------------------------------------------------
# T2 - store: precedence, atomic writes, defaults, version guard
# --------------------------------------------------------------------------
def test_store_flag_beats_the_environment(tmp_path):
    flag_store = tmp_path / "flag.json"
    env_store = tmp_path / "env.json"
    result = run(
        "add",
        "--colorway",
        "Kona",
        "--yards",
        "2",
        store=flag_store,
        env=clean_env(YARDAGEEYE_STORE=str(env_store)),
    )
    assert result.returncode == 0, result.stderr
    assert flag_store.exists()
    assert not env_store.exists()


def test_environment_variable_selects_the_store(tmp_path):
    env_store = tmp_path / "env.json"
    result = run(
        "add",
        "--colorway",
        "Kona",
        "--yards",
        "2",
        env=clean_env(YARDAGEEYE_STORE=str(env_store)),
    )
    assert result.returncode == 0, result.stderr
    assert env_store.exists()


def test_default_store_sits_next_to_the_script(tmp_path):
    copied = tmp_path / "yardageeye.py"
    shutil.copyfile(SCRIPT, copied)
    result = subprocess.run(
        [sys.executable, str(copied), "add", "--colorway", "Kona", "--yards", "2"],
        capture_output=True,
        text=True,
        cwd=str(tmp_path),
        env=clean_env(),
    )
    assert result.returncode == 0, result.stderr
    assert (tmp_path / STORED_NAME).exists()


def test_reads_never_create_the_store(tmp_path):
    path = tmp_path / "never.json"
    for command in (("list",), ("low",)):
        result = run(*command, store=path)
        assert result.returncode == 0
    assert not path.exists()
    assert "No bolts yet" in run("list", store=path).stdout


def test_missing_parent_directories_are_created(tmp_path):
    deep = tmp_path / "new-dir" / "deep" / "s.json"
    result = run("add", "--colorway", "Kona", "--yards", "1", store=deep)
    assert result.returncode == 0, result.stderr
    assert deep.exists()
    assert "Kona" in run("list", store=deep).stdout


def test_interrupted_save_leaves_the_previous_store_intact(tmp_path, monkeypatch):
    path = tmp_path / "s.json"
    original = yardageeye.load_store(str(path))
    original["bolts"]["kona"] = {
        "colorway": "Kona",
        "key": "kona",
        "yards": 2.0,
        "low_yardage": None,
        "updated_at": "2024-01-01T00:00:00Z",
    }
    yardageeye.save_store(str(path), original)
    before = path.read_bytes()

    replacement = yardageeye.load_store(str(path))
    replacement["bolts"]["kona"]["yards"] = 99.0

    def boom(source, destination):
        raise OSError("simulated crash before replace")

    monkeypatch.setattr(yardageeye.os, "replace", boom)
    with pytest.raises(yardageeye.StoreError):
        yardageeye.save_store(str(path), replacement)
    monkeypatch.undo()

    assert path.read_bytes() == before
    assert yardageeye.load_store(str(path))["bolts"]["kona"]["yards"] == 2.0
    assert list(tmp_path.glob(".yardageeye-*.tmp")) == []


def test_wrong_version_store_names_path_and_readable_version(tmp_path):
    path = tmp_path / "v2.json"
    path.write_text(json.dumps({"version": 2, "config": {}, "bolts": {}}), encoding="utf-8")
    result = run("list", store=path)
    assert result.returncode == 1
    assert str(path) in result.stderr
    assert "version 2" in result.stderr
    assert "version 1" in result.stderr


def test_unreadable_store_is_reported_with_its_path(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("{not json", encoding="utf-8")
    result = run("list", store=path)
    assert result.returncode == 1
    assert str(path) in result.stderr
    assert "not readable JSON" in result.stderr


# --------------------------------------------------------------------------
# T3 - add and list
# --------------------------------------------------------------------------
def test_add_creates_a_bolt_and_list_shows_it(store):
    result = run("add", "--colorway", "Kona Sky", "--yards", "3", store=store)
    assert result.returncode == 0
    assert "Added 3 yd to Kona Sky - 3 yd on hand" in result.stdout
    listing = run("list", store=store)
    assert "Kona Sky" in listing.stdout
    assert "3 yd" in listing.stdout
    assert "1 bolt" in listing.stdout


def test_add_tops_up_case_insensitively_and_keeps_one_row(store):
    seed(store, ("Kona Sky", "3"))
    result = run("add", "--colorway", "kona sky", "--yards", "2", store=store)
    assert result.returncode == 0
    assert "5 yd on hand" in result.stdout
    listing = run("list", store=store)
    assert listing.stdout.lower().count("kona sky") == 1
    assert "Kona Sky" in listing.stdout


def test_per_bolt_low_override_marks_the_bolt(store):
    seed(store, ("Kona Sky", "3", ["--low", "5"]))
    listing = run("list", store=store)
    assert "Kona Sky" in listing.stdout
    assert "LOW" in listing.stdout


@pytest.mark.parametrize(
    "args,flag",
    [
        (("--yards", "0"), "--yards"),
        (("--yards", "-1"), "--yards"),
        (("--low", "-0.5"), "--low"),
    ],
)
def test_add_rejects_invalid_numbers_before_writing(store, args, flag):
    result = run("add", "--colorway", "Kona Sky", *args, store=store)
    assert result.returncode == 1
    assert flag in result.stderr
    assert not store.exists()


# --------------------------------------------------------------------------
# T4 - use
# --------------------------------------------------------------------------
def test_use_deducts_yardage(store):
    seed(store, ("Kona Sky", "5"))
    result = run("use", "--colorway", "kona sky", "--yards", "1.5", store=store)
    assert result.returncode == 0
    assert "Used 1.5 yd of Kona Sky - 3.5 yd left" in result.stdout
    assert "3.5 yd" in run("list", store=store).stdout


def test_use_refuses_to_overdraw_and_writes_nothing(store):
    seed(store, ("Kona Sky", "5"))
    result = run("use", "--colorway", "Kona Sky", "--yards", "9", store=store)
    assert result.returncode == 1
    assert "only 5 yd is on hand" in result.stderr
    assert "5 yd" in run("list", store=store).stdout


def test_use_rejects_non_positive_yardage(store):
    seed(store, ("Kona Sky", "5"))
    for yards in ("-5", "0"):
        result = run("use", "--colorway", "Kona Sky", "--yards", yards, store=store)
        assert result.returncode == 1
        assert "--yards" in result.stderr
    assert "5 yd" in run("list", store=store).stdout


def test_use_unknown_colorway_points_at_add(store):
    result = run("use", "--colorway", "Mystery", "--yards", "1", store=store)
    assert result.returncode == 1
    assert "add --colorway Mystery --yards" in result.stderr


# --------------------------------------------------------------------------
# T5 - low and restock
# --------------------------------------------------------------------------
def test_low_lists_shortfall_and_suggestion(store):
    seed(store, ("Kona Sky", "1"))
    result = run("low", store=store)
    assert result.returncode == 0
    assert "Kona Sky" in result.stdout
    assert "1 yd" in result.stdout
    assert "2 yd" in result.stdout  # the active threshold


def test_low_rounds_the_suggestion_up_to_an_eighth(store):
    run("config", "--low", "1", store=store)
    seed(store, ("Grunge Matcha", "0.7"))
    result = run("low", store=store)
    assert result.returncode == 0
    assert "0.3 yd" in result.stdout  # shortfall 1 - 0.7
    assert "0.375 yd" in result.stdout  # rounded up to the next 1/8


def test_low_override_lists_more_without_touching_stored_config(store):
    seed(store, ("Kona Sky", "3"))
    plain = run("low", store=store)
    assert "Nothing at or below 2 yd" in plain.stdout
    override = run("low", "--low", "4", store=store)
    assert "Kona Sky" in override.stdout
    assert "Restock flags" in override.stdout
    config = run("config", store=store)
    assert "low_yardage  2.0 yd" in config.stdout


def test_restock_clears_the_low_flag(store):
    seed(store, ("Kona Sky", "1"))
    assert "Kona Sky" in run("low", store=store).stdout
    result = run("restock", "--colorway", "Kona Sky", "--yards", "4", store=store)
    assert result.returncode == 0
    assert "Restocked 4 yd of Kona Sky - 5 yd on hand" in result.stdout
    assert "Nothing at or below 2 yd" in run("low", store=store).stdout
    assert "LOW" not in run("list", store=store).stdout


def test_low_empty_state_names_the_next_step(store):
    seed(store, ("Kona Sky", "6"))
    result = run("low", store=store)
    assert result.returncode == 0
    assert "Nothing at or below 2 yd" in result.stdout
    assert "add --colorway" in result.stdout


def test_restock_rejects_zero_yardage(store):
    seed(store, ("Kona Sky", "1"))
    result = run("restock", "--colorway", "Kona Sky", "--yards", "0", store=store)
    assert result.returncode == 1
    assert "--yards" in result.stderr
    assert "1 yd" in run("list", store=store).stdout


# --------------------------------------------------------------------------
# T6 - cutlist geometry
# --------------------------------------------------------------------------
def test_cutlist_defaults_produce_sizes_counts_and_yardage(store):
    result = run("cutlist", "--block", "12x12", "--grid", "2x2", "--count", "3", store=store)
    assert result.returncode == 0
    assert "6.0 x 6.0 in" in result.stdout
    assert "6.5 x 6.5 in" in result.stdout
    assert "Pieces per block   4" in result.stdout
    assert "Total pieces       12" in result.stdout
    assert "0.34 yd exact" in result.stdout


def test_cutlist_grid_controls_piece_width_and_count(store):
    result = run("cutlist", "--block", "12x12", "--grid", "3x2", "--count", "1", store=store)
    assert result.returncode == 0
    assert "4.0 x 6.0 in" in result.stdout
    assert "Pieces per block   6" in result.stdout


def test_cutlist_exact_yards_is_area_over_width(store):
    result = run(
        "cutlist", "--block", "12x12", "--grid", "2x2", "--count", "3", "--json", store=store
    )
    payload = json.loads(result.stdout)
    expected = (12 * 6.5 * 6.5) / (42.0 * 36.0)
    assert payload["exact_yards"] == pytest.approx(expected)
    assert payload["display_yards"] == pytest.approx(0.375)


def test_cutlist_rejects_a_block_that_does_not_divide_evenly(store):
    result = run("cutlist", "--block", "10x10", "--grid", "3x3", "--count", "1", store=store)
    assert result.returncode == 1
    assert "10 in is not evenly divisible by 3 columns" in result.stderr
    assert "Yardage needed" not in result.stdout


@pytest.mark.parametrize(
    "args,flag",
    [
        (("--block", "12x12", "--grid", "2x2", "--count", "0"), "--count"),
        (("--block", "12x12", "--grid", "0x2", "--count", "1"), "--grid"),
        (("--block", "12x0", "--grid", "2x2", "--count", "1"), "--block"),
    ],
)
def test_cutlist_rejects_zero_geometry(store, args, flag):
    result = run("cutlist", *args, store=store)
    assert result.returncode == 1
    assert flag in result.stderr
    assert "Yardage needed" not in result.stdout


# --------------------------------------------------------------------------
# T7 - cutlist --check
# --------------------------------------------------------------------------
def test_check_reports_ok_with_exit_zero(store):
    seed(store, ("Kona Sky", "5"))
    result = run(
        "cutlist",
        "--block",
        "12x12",
        "--grid",
        "2x2",
        "--count",
        "3",
        "--check",
        "--colorway",
        "kona sky",
        store=store,
    )
    assert result.returncode == 0
    assert "OK" in result.stdout
    assert "0.34 yd exact" in result.stdout
    assert "5 yd  (low at 2 yd)" in result.stdout


def test_check_reports_short_with_exit_two_and_a_suggestion(store):
    seed(store, ("Kona Snow", "0.2"))
    result = run(
        "cutlist",
        "--block",
        "12x12",
        "--grid",
        "2x2",
        "--count",
        "3",
        "--check",
        "--colorway",
        "Kona Snow",
        store=store,
    )
    assert result.returncode == 2
    assert "SHORT" in result.stdout
    assert "0.14 yd short" in result.stdout
    assert "0.25 yd" in result.stdout


def test_check_without_colorway_is_a_user_error(store):
    result = run("cutlist", "--block", "12x12", "--grid", "2x2", "--count", "3", "--check", store=store)
    assert result.returncode == 1
    assert "--colorway" in result.stderr
    assert "Verdict" not in result.stdout


def test_check_unknown_colorway_is_a_user_error(store):
    result = run(
        "cutlist",
        "--block",
        "12x12",
        "--grid",
        "2x2",
        "--count",
        "3",
        "--check",
        "--colorway",
        "Mystery",
        store=store,
    )
    assert result.returncode == 1
    assert "add --colorway Mystery --yards" in result.stderr
    assert "Verdict" not in result.stdout


def test_colorway_without_check_is_rejected(store):
    result = run(
        "cutlist", "--block", "12x12", "--grid", "2x2", "--count", "3", "--colorway", "Kona Sky", store=store
    )
    assert result.returncode == 1
    assert "--check" in result.stderr


# --------------------------------------------------------------------------
# T8 - config
# --------------------------------------------------------------------------
def test_config_shows_defaults_and_store_path(store):
    result = run("config", store=store)
    assert result.returncode == 0
    assert "wof_in       42.0 in" in result.stdout
    assert "seam_in      0.25 in" in result.stdout
    assert "low_yardage  2.0 yd" in result.stdout
    assert str(store) in result.stdout


def test_config_persists_across_processes(store):
    run("config", "--wof", "44", "--seam", "0.125", "--low", "3", store=store)
    result = run("config", store=store)
    assert "wof_in       44.0 in" in result.stdout
    assert "seam_in      0.125 in" in result.stdout
    assert "low_yardage  3.0 yd" in result.stdout


@pytest.mark.parametrize(
    "args,flag,value",
    [
        (("--wof", "0"), "--wof", "0"),
        (("--seam", "-0.25"), "--seam", "-0.25"),
        (("--low", "-1"), "--low", "-1"),
    ],
)
def test_config_rejects_bad_values_and_writes_nothing(store, args, flag, value):
    result = run("config", *args, store=store)
    assert result.returncode == 1
    assert flag in result.stderr
    assert value in result.stderr
    assert not store.exists()


def test_config_low_threshold_drives_low(store):
    run("config", "--low", "3", store=store)
    seed(store, ("Kona Snow", "2.5"))
    assert "Kona Snow" in run("low", store=store).stdout


def test_config_seam_changes_the_cut_size(store):
    run("config", "--seam", "0.125", store=store)
    result = run("cutlist", "--block", "12x12", "--grid", "2x2", "--count", "1", store=store)
    assert "6.25 x 6.25 in" in result.stdout


# --------------------------------------------------------------------------
# T9 - help polish
# --------------------------------------------------------------------------
SUBCOMMANDS = ("add", "list", "use", "restock", "low", "cutlist", "config")


def test_top_level_help_ends_with_a_runnable_example():
    result = run("--help")
    assert result.returncode == 0
    assert "Examples:" in result.stdout
    tail = result.stdout.split("Examples:", 1)[1]
    assert "add --colorway" in tail
    assert "cutlist --block" in tail
    assert "--check" in tail


@pytest.mark.parametrize("command", SUBCOMMANDS)
def test_every_subcommand_help_carries_an_example(command):
    result = run(command, "--help")
    assert result.returncode == 0
    assert "Examples:" in result.stdout
    examples = [
        line.strip()
        for line in result.stdout.split("Examples:", 1)[1].splitlines()
        if line.strip().startswith("python3 yardageeye.py")
    ]
    assert examples, result.stdout
    assert any(command in line for line in examples)


def test_cutlist_help_example_names_every_flag():
    result = run("cutlist", "--help")
    tail = result.stdout.split("Examples:", 1)[1]
    for fragment in ("--block", "--grid", "--count", "--check", "--colorway"):
        assert fragment in tail


def test_cutlist_help_example_runs_verbatim(tmp_path):
    help_text = run("cutlist", "--help").stdout
    example_lines = [
        line.strip()
        for line in help_text.split("Examples:", 1)[1].splitlines()
        if line.strip().startswith("python3 yardageeye.py")
    ]
    assert len(example_lines) >= 2
    env = clean_env(YARDAGEEYE_STORE=str(tmp_path / "example.json"))
    last = None
    for line in example_lines:
        tokens = shlex.split(line)
        argv = [sys.executable, str(SCRIPT)] + tokens[2:]
        last = subprocess.run(argv, capture_output=True, text=True, cwd=str(ROOT), env=env)
        assert last.returncode == 0, (line, last.stdout, last.stderr)
    assert "Verdict" in last.stdout
    assert "OK" in last.stdout
