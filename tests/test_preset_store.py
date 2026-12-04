"""Tests for the Preset Store - file I/O and validation for the (Bank, Group)
axis-assignment table (docs/specs/static-mapping.md § Preset Store).

@spec MAP-STORE-001, MAP-STORE-002, MAP-STORE-003, MAP-STORE-004
@spec MAP-STORE-005, MAP-STORE-006, MAP-STORE-007
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from dragonmidi.grid_controller import GRID_PROFILE_NAME, Ready, build_grid_controller
from dragonmidi.grid_modules import ModuleType
from dragonmidi.grid_topology import GridModule, GridTopology
from dragonmidi.preset_store import load_bank_actions, load_group_axis_targets, save_group_axis_targets

_VALID_ENTRY = {"axis_name": "PAN", "min": 0.0, "max": 100.0}


@pytest.fixture
def configs_dir(tmp_path: Path) -> Path:
    return tmp_path / "documents" / "DragonMIDI" / "configurations"  # deliberately not pre-created


# --- MAP-STORE-001: one file per profile, named after it ---


# @spec MAP-STORE-001
def test_save_creates_the_configurations_dir_and_a_file_named_after_the_profile(configs_dir: Path) -> None:
    save_group_axis_targets(configs_dir, "nanoKONTROL Studio", {1: {1: _VALID_ENTRY}})
    assert configs_dir.is_dir()
    assert (configs_dir / "nanoKONTROL Studio.json").exists()


# @spec MAP-STORE-001
def test_save_then_load_round_trips_bank_and_group_indices(configs_dir: Path) -> None:
    table = {1: {1: {"axis_name": "PAN", "min": 0.0, "max": 100.0}}, 3: {2: {"axis_name": "TILT", "min": -50.0, "max": 50.0}}}
    save_group_axis_targets(configs_dir, "nanoKONTROL Studio", table)
    loaded = load_group_axis_targets(configs_dir, "nanoKONTROL Studio", 8)
    assert loaded == table


# @spec MAP-STORE-001
def test_two_profiles_get_independent_files(configs_dir: Path) -> None:
    save_group_axis_targets(configs_dir, "nanoKONTROL Studio", {1: {1: _VALID_ENTRY}})
    save_group_axis_targets(configs_dir, "nanoKONTROL2", {2: {1: _VALID_ENTRY}})
    assert load_group_axis_targets(configs_dir, "nanoKONTROL Studio", 8) == {1: {1: _VALID_ENTRY}}
    assert load_group_axis_targets(configs_dir, "nanoKONTROL2", 8) == {2: {1: _VALID_ENTRY}}


# --- MAP-STORE-002: missing file is not an error, not a bulk-populate loop ---


# @spec MAP-STORE-002
def test_load_with_no_file_returns_an_empty_table(configs_dir: Path) -> None:
    assert load_group_axis_targets(configs_dir, "Never Saved", 8) == {}


# @spec MAP-STORE-002
def test_load_with_no_configurations_dir_at_all_returns_an_empty_table(tmp_path: Path) -> None:
    never_created = tmp_path / "does" / "not" / "exist"
    assert load_group_axis_targets(never_created, "Anything", 8) == {}


# --- MAP-STORE-003: bounds validation, invalid entries skipped with a logged warning ---


# @spec MAP-STORE-003
def test_bank_index_zero_is_rejected_not_misassigned_via_negative_indexing(configs_dir: Path, caplog: pytest.LogCaptureFixture) -> None:
    # The specific bug this validation closes: an unvalidated bank_index of 0 would
    # previously resolve via Python's negative-indexing to the *last* fader (Bank 8)
    # instead of being rejected as out of range.
    path = configs_dir
    path.mkdir(parents=True)
    (path / "Test.json").write_text(json.dumps({"bank_axes": {"0": {"1": _VALID_ENTRY}}}))
    loaded = load_group_axis_targets(configs_dir, "Test", 8)
    assert loaded == {}
    assert "bank" in caplog.text.lower()


@pytest.mark.parametrize("bad_bank_index", ["0", "9", "-1", "not_a_number"])
# @spec MAP-STORE-003
def test_out_of_range_or_non_numeric_bank_index_is_skipped(configs_dir: Path, bad_bank_index: str) -> None:
    configs_dir.mkdir(parents=True)
    (configs_dir / "Test.json").write_text(json.dumps({"bank_axes": {bad_bank_index: {"1": _VALID_ENTRY}}}))
    assert load_group_axis_targets(configs_dir, "Test", 8) == {}


@pytest.mark.parametrize("bad_group_index", ["0", "6", "-1", "not_a_number"])
# @spec MAP-STORE-003
def test_out_of_range_or_non_numeric_group_index_is_skipped(configs_dir: Path, bad_group_index: str) -> None:
    configs_dir.mkdir(parents=True)
    (configs_dir / "Test.json").write_text(json.dumps({"bank_axes": {"1": {bad_group_index: _VALID_ENTRY}}}))
    assert load_group_axis_targets(configs_dir, "Test", 8) == {}


# @spec MAP-STORE-003
def test_bank_index_ceiling_is_the_caller_supplied_bank_count_not_a_fixed_8(configs_dir: Path) -> None:
    # Bank index 9 is out of range for an 8-bank profile but perfectly valid for a
    # 12-bank one - the ceiling is the bank_count argument, not a module constant.
    configs_dir.mkdir(parents=True)
    (configs_dir / "Test.json").write_text(json.dumps({"bank_axes": {"9": {"1": _VALID_ENTRY}}}))
    assert load_group_axis_targets(configs_dir, "Test", 8) == {}
    assert load_group_axis_targets(configs_dir, "Test", 12) == {9: {1: _VALID_ENTRY}}


@pytest.mark.parametrize(
    "bad_entry",
    [
        {"axis_name": 123, "min": 0.0, "max": 100.0},  # axis_name not a string
        {"axis_name": "PAN", "min": "zero", "max": 100.0},  # min not numeric
        {"axis_name": "PAN", "min": 0.0},  # missing max
        {"min": 0.0, "max": 100.0},  # missing axis_name
    ],
)
# @spec MAP-STORE-003
def test_malformed_entry_shape_is_skipped(configs_dir: Path, bad_entry: dict) -> None:
    configs_dir.mkdir(parents=True)
    (configs_dir / "Test.json").write_text(json.dumps({"bank_axes": {"1": {"1": bad_entry}}}))
    assert load_group_axis_targets(configs_dir, "Test", 8) == {}


# @spec MAP-STORE-003
def test_invalid_entries_do_not_block_the_files_other_valid_entries(configs_dir: Path) -> None:
    configs_dir.mkdir(parents=True)
    (configs_dir / "Test.json").write_text(
        json.dumps(
            {
                "bank_axes": {
                    "0": {"1": _VALID_ENTRY},  # invalid bank index - skipped
                    "2": {"1": {"axis_name": "TILT", "min": 0.0, "max": 100.0}},  # valid - must still load
                }
            }
        )
    )
    loaded = load_group_axis_targets(configs_dir, "Test", 8)
    assert loaded == {2: {1: {"axis_name": "TILT", "min": 0.0, "max": 100.0}}}


# @spec MAP-STORE-003
def test_completely_malformed_json_is_treated_like_a_missing_file(configs_dir: Path, caplog: pytest.LogCaptureFixture) -> None:
    configs_dir.mkdir(parents=True)
    (configs_dir / "Test.json").write_text("{not valid json")
    assert load_group_axis_targets(configs_dir, "Test", 8) == {}


# --- MAP-STORE-004: save rewrites the whole table, not a diff/merge ---


# @spec MAP-STORE-004
def test_save_fully_replaces_the_previous_contents_not_merges(configs_dir: Path) -> None:
    save_group_axis_targets(configs_dir, "Test", {1: {1: _VALID_ENTRY}, 2: {1: _VALID_ENTRY}})
    save_group_axis_targets(configs_dir, "Test", {1: {1: _VALID_ENTRY}})  # Bank 2's entry dropped
    loaded = load_group_axis_targets(configs_dir, "Test", 8)
    assert loaded == {1: {1: _VALID_ENTRY}}


# @spec MAP-STORE-004
def test_save_with_an_empty_table_still_writes_a_valid_empty_file(configs_dir: Path) -> None:
    save_group_axis_targets(configs_dir, "Test", {1: {1: _VALID_ENTRY}})
    save_group_axis_targets(configs_dir, "Test", {})
    assert load_group_axis_targets(configs_dir, "Test", 8) == {}


# --- MAP-STORE-005: write failure fails silently, doesn't raise ---


# @spec MAP-STORE-005
def test_save_failure_does_not_raise(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    # A file sitting where the configurations directory needs to be created makes
    # directory creation fail - simulates a disk/permissions-style write failure
    # without depending on platform-specific permission bits.
    blocking_file = tmp_path / "configurations"
    blocking_file.write_text("i am a file, not a directory")
    save_group_axis_targets(blocking_file, "Test", {1: {1: _VALID_ENTRY}})  # must not raise
    assert "fail" in caplog.text.lower() or "error" in caplog.text.lower()


# --- MAP-STORE-006: active Group index is never part of this file's shape ---


# @spec MAP-STORE-006
def test_saved_file_never_contains_an_active_group_field(configs_dir: Path) -> None:
    save_group_axis_targets(configs_dir, "Test", {1: {1: _VALID_ENTRY}})
    raw = json.loads((configs_dir / "Test.json").read_text())
    assert "active_group" not in raw


# --- MAP-STORE-007: plain synchronous functions, no async/threading involved ---


# @spec MAP-STORE-007
def test_load_and_save_are_plain_synchronous_functions(configs_dir: Path) -> None:
    import inspect

    assert not inspect.iscoroutinefunction(load_group_axis_targets)
    assert not inspect.iscoroutinefunction(save_group_axis_targets)
    # A save followed immediately by a load in the same thread must see the write -
    # there is no deferred/background completion to race against.
    save_group_axis_targets(configs_dir, "Test", {1: {1: _VALID_ENTRY}})
    assert load_group_axis_targets(configs_dir, "Test", 8) == {1: {1: _VALID_ENTRY}}


# --- Phase 1.2: per-Bank Rotary/Button action overrides, stored alongside
# --- bank_axes in the same per-profile file under its own "bank_actions" key ---


# @spec MAP-BTNACT-005
def test_save_and_load_bank_actions_round_trip(configs_dir: Path) -> None:
    actions = {1: {"rotary": "none"}, 3: {"button": "solo"}}
    save_group_axis_targets(configs_dir, "Test", {}, actions)
    assert load_bank_actions(configs_dir, "Test", 8) == actions


# @spec MAP-BTNACT-005
def test_saving_bank_axes_and_bank_actions_together_does_not_clobber_either(configs_dir: Path) -> None:
    axes = {1: {1: _VALID_ENTRY}}
    actions = {1: {"button": "solo"}}
    save_group_axis_targets(configs_dir, "Test", axes, actions)
    assert load_group_axis_targets(configs_dir, "Test", 8) == axes
    assert load_bank_actions(configs_dir, "Test", 8) == actions


# @spec MAP-BTNACT-005
def test_save_group_axis_targets_without_bank_actions_still_writes_an_empty_table(configs_dir: Path) -> None:
    """Backward compatibility: a caller passing only `bank_axes` (the
    pre-Phase-1.2 call shape) must not raise, and must not leave a
    previously saved `bank_actions` table stale - it's dropped, same full-
    rewrite semantics bank_axes itself already has."""
    save_group_axis_targets(configs_dir, "Test", {}, {1: {"button": "solo"}})
    save_group_axis_targets(configs_dir, "Test", {1: {1: _VALID_ENTRY}})  # old 3-arg call shape
    assert load_bank_actions(configs_dir, "Test", 8) == {}


# @spec MAP-BTNACT-005
def test_load_bank_actions_with_no_file_returns_an_empty_table(configs_dir: Path) -> None:
    assert load_bank_actions(configs_dir, "Never Saved", 8) == {}


@pytest.mark.parametrize("bad_bank_index", ["0", "9", "-1", "not_a_number"])
# @spec MAP-BTNACT-005
def test_load_bank_actions_skips_an_out_of_range_or_non_numeric_bank_index(configs_dir: Path, bad_bank_index: str) -> None:
    configs_dir.mkdir(parents=True)
    (configs_dir / "Test.json").write_text(json.dumps({"bank_actions": {bad_bank_index: {"button": "solo"}}}))
    assert load_bank_actions(configs_dir, "Test", 8) == {}


@pytest.mark.parametrize("bad_entry", [{"button": 123}, {"rotary": ["not", "a", "string"]}, "not_a_dict"])
# @spec MAP-BTNACT-005
def test_load_bank_actions_skips_a_malformed_entry_shape(configs_dir: Path, bad_entry: object) -> None:
    configs_dir.mkdir(parents=True)
    (configs_dir / "Test.json").write_text(json.dumps({"bank_actions": {"1": bad_entry}}))
    assert load_bank_actions(configs_dir, "Test", 8) == {}


# --- Intech Grid integration: no Preset Store code change needed (docs/llds/intech-grid.md
# --- § Persistence) - a GridRuntimeController's bank_count and the fixed "Intech Grid"
# --- name already work with this module exactly as a static ControllerProfile's do ---


# @spec GRID-MAP-003
def test_preset_store_round_trips_using_grid_profile_name_and_bank_count(configs_dir: Path) -> None:
    topology = GridTopology(
        modules=(GridModule(heartbeat_type=1, hwcfg=64, module_type=ModuleType.PBF4, x=0, y=0, rotation=0),),
        current_page=0,
    )
    outcome = build_grid_controller(topology)
    assert isinstance(outcome, Ready)
    controller = outcome.controller
    assert controller.name == GRID_PROFILE_NAME

    save_group_axis_targets(configs_dir, controller.name, {1: {1: _VALID_ENTRY}, 4: {1: _VALID_ENTRY}})
    loaded = load_group_axis_targets(configs_dir, controller.name, controller.bank_count)
    assert loaded == {1: {1: _VALID_ENTRY}, 4: {1: _VALID_ENTRY}}


# @spec GRID-MAP-004
def test_preset_store_skips_a_grid_bank_index_beyond_the_currently_connected_chains_bank_count(configs_dir: Path) -> None:
    # Saved against an 8-fader chain (PBF4|VSN1|PBF4); reconnected with just one
    # PBF4 (bank_count=4) - Bank 5-8 entries must be skipped, not crash or error.
    save_group_axis_targets(configs_dir, GRID_PROFILE_NAME, {1: {1: _VALID_ENTRY}, 8: {1: _VALID_ENTRY}})
    loaded = load_group_axis_targets(configs_dir, GRID_PROFILE_NAME, 4)
    assert loaded == {1: {1: _VALID_ENTRY}}


# --- 2026-12-04 closeout: migration safety (backup, idempotency, data preservation) ---


def _write_legacy_preset(configs_dir: Path, profile_name: str = "nanoKONTROL Studio") -> dict:
    configs_dir.mkdir(parents=True, exist_ok=True)
    legacy_payload = {
        "bank_axes": {"1": {"1": _VALID_ENTRY}},
        "bank_actions": {"2": {"rotary": "pan", "button": "solo"}},
    }
    (configs_dir / f"{profile_name}.json").write_text(json.dumps(legacy_payload), encoding="utf-8")
    return legacy_payload


def test_legacy_preset_migration_backs_up_the_original_file_before_overwriting(configs_dir: Path) -> None:
    legacy_payload = _write_legacy_preset(configs_dir)

    load_group_axis_targets(configs_dir, "nanoKONTROL Studio", 8)

    backup_path = configs_dir / "nanoKONTROL Studio.json.pre-phase4.bak"
    assert backup_path.is_file()
    assert json.loads(backup_path.read_text(encoding="utf-8")) == legacy_payload
    live = json.loads((configs_dir / "nanoKONTROL Studio.json").read_text(encoding="utf-8"))
    assert "controller_id" in live


def test_legacy_preset_migration_is_idempotent_across_repeated_loads(configs_dir: Path) -> None:
    _write_legacy_preset(configs_dir)

    load_group_axis_targets(configs_dir, "nanoKONTROL Studio", 8)
    after_first = (configs_dir / "nanoKONTROL Studio.json").read_text(encoding="utf-8")
    backup_after_first = (configs_dir / "nanoKONTROL Studio.json.pre-phase4.bak").read_text(encoding="utf-8")

    load_group_axis_targets(configs_dir, "nanoKONTROL Studio", 8)
    load_bank_actions(configs_dir, "nanoKONTROL Studio", 8)

    assert (configs_dir / "nanoKONTROL Studio.json").read_text(encoding="utf-8") == after_first
    assert (configs_dir / "nanoKONTROL Studio.json.pre-phase4.bak").read_text(encoding="utf-8") == backup_after_first


def test_legacy_preset_migration_preserves_bank_axes_and_bank_actions(configs_dir: Path) -> None:
    _write_legacy_preset(configs_dir)

    axes = load_group_axis_targets(configs_dir, "nanoKONTROL Studio", 8)
    actions = load_bank_actions(configs_dir, "nanoKONTROL Studio", 8)

    assert axes == {1: {1: _VALID_ENTRY}}
    assert actions == {2: {"rotary": "pan", "button": "solo"}}


def test_legacy_preset_migration_does_not_touch_or_back_up_an_unreadable_file(configs_dir: Path) -> None:
    configs_dir.mkdir(parents=True, exist_ok=True)
    bad_path = configs_dir / "Test.json"
    bad_path.write_text("{not valid json", encoding="utf-8")

    load_group_axis_targets(configs_dir, "Test", 8)

    assert bad_path.read_text(encoding="utf-8") == "{not valid json"
    assert not (configs_dir / "Test.json.pre-phase4.bak").exists()
