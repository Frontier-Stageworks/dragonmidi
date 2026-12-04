"""The Named Controller Registry (docs/llds/named-controller.md).

Three distinct concepts, kept distinct by construction: a Hardware Definition
(a module/device's physical capabilities - `grid_modules.py`'s
`GridModuleDefinition`, or a `ControllerProfile`'s `controls:` block) is not a
Named Controller (a particular physical arrangement, this module) is not a
Mapping Preset (the (Bank, Group) axis table a Named Controller's `id` keys in
`preset_store.py`, unchanged by this module).

Grid's heartbeat protocol carries no per-module serial number
(`grid_topology.py`'s own docstring) - a module's only identity within a
session is its settled `(x, y)` position, already non-persistent by design
(the existing USB-root normalization treats raw position as non-identity).
This module therefore never claims per-module identity: Grid matching keys on
the coarser, but actually stable, `module_shape` (the ordered sequence of
recognized module-type names) - accurate enough to distinguish different
*kinds* of arrangement, not to distinguish two physically distinct rigs that
happen to share one. A shape matching more than one saved Named Controller is
always surfaced as ambiguous, never resolved by a heuristic.

@spec CTLID-REG-008: this module's own existing test suite (`tests/
test_named_controller_registry.py`, `tests/test_named_controller_dialog.py`,
`tests/test_app_named_controller_wiring.py`), unchanged in assertions,
is this requirement's verification evidence — confirms this module's
pre-migration behavior is preserved exactly now that it is a thin wrapper
over ~/github/control-core's shared `NamedControllerRegistry`.

Phase 4 (Controller Identity & Catalog) migration: this module's own
`NamedController`/`Activated`/`Ambiguous` types and every public function's
signature are **unchanged** — this is now a thin adapter translating
DragonMIDI's own `kind`/`profile_name`/`module_shape` shape to and from
`frontier_control_core.persistence.named_controller`'s generalized
`DeviceClass`/`DeviceInstanceKey` shape, delegating all file I/O, schema
versioning, and directory-scan fault-tolerance to the shared
`NamedControllerRegistry`. Every save call site uses
`CollisionPolicy.OVERWRITE` explicitly, matching this module's own
pre-migration behavior (an unconditional overwrite-by-filename, with no
collision check of any kind).

**Known, accepted limitation**: `ControllerProfile` (Phase 1) carries no
manufacturer field, so a static controller's `DeviceClass.manufacturer` is
recorded as `"unknown"` rather than asserting an unverified fact (e.g.
"Korg") for a future third-party user-contributed profile this module has
no way to confirm the manufacturer of. This does not affect any resolution
behavior here — DragonMIDI's static path never exercises ambiguity
resolution across device classes with different manufacturers.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from frontier_control_core.identity.control_identity import DeviceClass, SingleInstance, StructuralFingerprint
from frontier_control_core.persistence.named_controller import CollisionPolicy
from frontier_control_core.persistence.named_controller import NamedController as _SharedNamedController
from frontier_control_core.persistence.named_controller import NamedControllerRegistry as _SharedRegistry
from frontier_control_core.persistence.schema import backup_legacy_file

_GRID_DEVICE_CLASS = DeviceClass(manufacturer="Intech Studio", model="Grid")
_LEGACY_GRID_PRESET_NAME = "Intech Grid"


@dataclass(frozen=True)
class NamedController:
    """@spec NAMEDCTRL-DATA-001, NAMEDCTRL-DATA-005"""

    id: str
    display_name: str
    kind: str  # "static" | "grid"
    profile_name: str | None = None
    module_shape: tuple[str, ...] | None = None
    created_at: str = ""
    is_builtin: bool = False


@dataclass(frozen=True)
class Activated:
    controller: NamedController


@dataclass(frozen=True)
class Ambiguous:
    candidates: tuple[NamedController, ...]


def _device_class_for_static(profile_name: str) -> DeviceClass:
    return DeviceClass(manufacturer="unknown", model=profile_name)


def _to_shared(local: NamedController) -> _SharedNamedController:
    if local.kind == "grid":
        device_class = _GRID_DEVICE_CLASS
        instance_key = (
            StructuralFingerprint(signature=local.module_shape) if local.module_shape is not None else SingleInstance()
        )
    else:
        device_class = _device_class_for_static(local.profile_name or local.id)
        instance_key = SingleInstance()
    return _SharedNamedController(
        id=local.id,
        display_name=local.display_name,
        device_class=device_class,
        instance_key=instance_key,
        created_at=local.created_at,
        is_builtin=local.is_builtin,
    )


def _from_shared(shared: _SharedNamedController) -> NamedController:
    if shared.device_class == _GRID_DEVICE_CLASS:
        kind = "grid"
        profile_name = None
        module_shape = shared.instance_key.signature if isinstance(shared.instance_key, StructuralFingerprint) else None
    else:
        kind = "static"
        profile_name = shared.device_class.model
        module_shape = None
    return NamedController(
        id=shared.id,
        display_name=shared.display_name,
        kind=kind,
        profile_name=profile_name,
        module_shape=module_shape,
        created_at=shared.created_at,
        is_builtin=shared.is_builtin,
    )


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_legacy_payload(raw: object) -> NamedController | None:
    """Parses DragonMIDI's own pre-Phase-4 on-disk shape
    (`kind`/`profile_name`/`module_shape`, no `device_class`/`instance_key`
    at all) — the exact logic this module's own pre-migration
    `_parse_named_controller()` used, kept here solely to recognize and
    upgrade an existing user's real on-disk files, not as this module's
    own current format."""
    if not isinstance(raw, dict):
        return None
    id_ = raw.get("id")
    display_name = raw.get("display_name")
    kind = raw.get("kind")
    if not isinstance(id_, str) or not isinstance(display_name, str) or kind not in ("static", "grid"):
        return None
    profile_name = raw.get("profile_name")
    if profile_name is not None and not isinstance(profile_name, str):
        return None
    raw_shape = raw.get("module_shape")
    module_shape: tuple[str, ...] | None = None
    if raw_shape is not None:
        if not isinstance(raw_shape, list) or not all(isinstance(item, str) for item in raw_shape):
            return None
        module_shape = tuple(raw_shape)
    created_at = raw.get("created_at")
    is_builtin = raw.get("is_builtin")
    return NamedController(
        id=id_,
        display_name=display_name,
        kind=kind,
        profile_name=profile_name,
        module_shape=module_shape,
        created_at=created_at if isinstance(created_at, str) else "",
        is_builtin=is_builtin is True,
    )


def _migrate_legacy_files(named_controllers_dir: Path) -> None:
    """One-time, idempotent, in-place upgrade of any pre-Phase-4 on-disk
    file (DragonMIDI's own `kind`/`profile_name`/`module_shape` shape) to
    the shared registry's `device_class`/`instance_key` shape — the same
    retroactive-upgrade-on-next-use pattern `ensure_static_named_controller`
    already used for `is_builtin` (Phase 1.4).

    **Non-destructive on validation failure**: a file already in the new
    shape, or one that is genuinely malformed either way (unreadable JSON,
    or JSON that `_parse_legacy_payload()` can't make sense of as the old
    shape either), is left alone — never backed up, never overwritten.
    The shared registry's own `load()` handles both remaining cases
    correctly on its own (reads an already-new-shape file normally;
    skips-and-logs a genuinely malformed one).

    **Idempotent**: a file already migrated carries `device_class` and is
    skipped on every subsequent call — this function only ever reaches
    its own write path once per file, for the whole lifetime of a given
    on-disk file.

    **Backup before overwrite (2026-12-04 closeout, `CTLID-SCHEMA-009`)**:
    the original file's exact bytes are preserved as `{id}.json.pre-
    phase4.bak` *before* this function's own call into
    `save_named_controller()` overwrites the original in the new shape —
    the recovery path for a downgrade to a pre-Phase-4 build, which
    cannot parse the new shape at all (see `backup_legacy_file()`'s own
    docstring). The backup write and the registry's own save are each
    independently atomic (`write_json_atomic()`); an interruption between
    the two leaves either the pre-migration file or the backup-plus-pre-
    migration-file state, never a half-written file of either.
    """
    if not named_controllers_dir.is_dir():
        return
    for path in sorted(named_controllers_dir.glob("*.json")):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(raw, dict) or "device_class" in raw:
            continue
        legacy = _parse_legacy_payload(raw)
        if legacy is None:
            continue
        backup_legacy_file(path)
        save_named_controller(named_controllers_dir, legacy)


def load_registry(named_controllers_dir: Path) -> tuple[NamedController, ...]:
    """@spec NAMEDCTRL-DATA-002, NAMEDCTRL-DATA-003"""
    _migrate_legacy_files(named_controllers_dir)
    registry = _SharedRegistry(named_controllers_dir)
    return tuple(_from_shared(c) for c in registry.load())


def save_named_controller(named_controllers_dir: Path, controller: NamedController) -> None:
    """One file per Named Controller, named after its `id`. Unconditional
    overwrite-by-filename, matching this function's pre-migration behavior
    exactly.
    """
    registry = _SharedRegistry(named_controllers_dir)
    registry.save(_to_shared(controller), on_collision=CollisionPolicy.OVERWRITE)


def ensure_static_named_controller(named_controllers_dir: Path, profile_name: str) -> NamedController:
    """Korg: a transparent 1:1 wrapper, `id == profile_name` always - the
    Preset Store key this produces is byte-identical to the bare profile name
    used before this feature existed, so existing Korg configuration files
    load unchanged.

    @spec NAMEDCTRL-STATIC-001, NAMEDCTRL-STATIC-002, NAMEDCTRL-STATIC-003, NAMEDCTRL-DATA-005
    """
    for existing in load_registry(named_controllers_dir):
        if existing.id == profile_name and existing.kind == "static":
            if not existing.is_builtin:
                existing = NamedController(
                    id=existing.id,
                    display_name=existing.display_name,
                    kind=existing.kind,
                    profile_name=existing.profile_name,
                    module_shape=existing.module_shape,
                    created_at=existing.created_at,
                    is_builtin=True,
                )
                save_named_controller(named_controllers_dir, existing)
            return existing
    controller = NamedController(
        id=profile_name,
        display_name=profile_name,
        kind="static",
        profile_name=profile_name,
        created_at=_now_iso(),
        is_builtin=True,
    )
    save_named_controller(named_controllers_dir, controller)
    return controller


_STATIC_SIBLING_ID_PATTERN = re.compile(r"^(.*) \((\d+)\)$")
_GRID_ID_PATTERN = re.compile(r"^grid-(\d+)$")


def configurations_for_profile(named_controllers_dir: Path, profile_name: str) -> tuple[NamedController, ...]:
    """@spec NAMEDCTRL-CONFIG-002"""
    matches = [c for c in load_registry(named_controllers_dir) if c.kind == "static" and c.profile_name == profile_name]
    return tuple(sorted(matches, key=lambda c: c.created_at))


def configurations_for_grid(named_controllers_dir: Path) -> tuple[NamedController, ...]:
    """@spec NAMEDCTRL-CONFIG-003"""
    return tuple(sorted((c for c in load_registry(named_controllers_dir) if c.kind == "grid"), key=lambda c: c.created_at))


def next_static_sibling_id(named_controllers_dir: Path, profile_name: str) -> str:
    """@spec NAMEDCTRL-CONFIG-005"""
    highest = 1
    for controller in load_registry(named_controllers_dir):
        if controller.kind != "static":
            continue
        match = _STATIC_SIBLING_ID_PATTERN.match(controller.id)
        if match and match.group(1) == profile_name:
            highest = max(highest, int(match.group(2)))
    return f"{profile_name} ({highest + 1})"


def create_static_named_controller(named_controllers_dir: Path, profile_name: str, display_name: str) -> NamedController:
    """@spec NAMEDCTRL-CONFIG-004"""
    created = NamedController(
        id=next_static_sibling_id(named_controllers_dir, profile_name),
        display_name=display_name,
        kind="static",
        profile_name=profile_name,
        created_at=_now_iso(),
        is_builtin=False,
    )
    save_named_controller(named_controllers_dir, created)
    return created


def shape_matches_connected_hardware(controller: NamedController, connected_shape: tuple[str, ...]) -> bool:
    """@spec NAMEDCTRL-CONFIG-006"""
    return controller.module_shape == connected_shape


def default_display_name(module_shape: tuple[str, ...]) -> str:
    return f"Intech Grid ({'+'.join(module_shape)})"


def next_grid_id(named_controllers_dir: Path) -> str:
    """@spec NAMEDCTRL-MATCH-005"""
    highest = 0
    for controller in load_registry(named_controllers_dir):
        if controller.kind != "grid":
            continue
        match = _GRID_ID_PATTERN.match(controller.id)
        if match:
            highest = max(highest, int(match.group(1)))
    return f"grid-{highest + 1}"


def create_grid_named_controller(named_controllers_dir: Path, module_shape: tuple[str, ...], display_name: str) -> NamedController:
    created = NamedController(
        id=next_grid_id(named_controllers_dir),
        display_name=display_name,
        kind="grid",
        module_shape=module_shape,
        created_at=_now_iso(),
    )
    save_named_controller(named_controllers_dir, created)
    return created


def resolve_grid_named_controller(
    named_controllers_dir: Path,
    configurations_dir: Path,
    module_shape: tuple[str, ...],
) -> Activated | Ambiguous:
    """Grid's shape-based zero/one/many matching, after the one-time legacy
    migration check. Never guesses between two or more candidates sharing
    `module_shape` - returns `Ambiguous` instead, and creates nothing.

    @spec NAMEDCTRL-MATCH-001 through NAMEDCTRL-MATCH-006
    @spec NAMEDCTRL-MIGRATE-001, NAMEDCTRL-MIGRATE-002, NAMEDCTRL-MIGRATE-003
    @spec CTLID-AMBIG-005, CTLID-AMBIG-006, CTLID-TOPO-001
    """
    registry = load_registry(named_controllers_dir)
    grid_entries = [c for c in registry if c.kind == "grid"]

    if not grid_entries and (configurations_dir / f"{_LEGACY_GRID_PRESET_NAME}.json").is_file():
        migrated = NamedController(
            id=_LEGACY_GRID_PRESET_NAME,
            display_name=_LEGACY_GRID_PRESET_NAME,
            kind="grid",
            module_shape=module_shape,
            created_at=_now_iso(),
            is_builtin=True,
        )
        save_named_controller(named_controllers_dir, migrated)
        return Activated(migrated)

    candidates = [c for c in grid_entries if c.module_shape == module_shape]
    if len(candidates) == 1:
        return Activated(candidates[0])
    if len(candidates) >= 2:
        return Ambiguous(tuple(candidates))

    created = NamedController(
        id=next_grid_id(named_controllers_dir),
        display_name=default_display_name(module_shape),
        kind="grid",
        module_shape=module_shape,
        created_at=_now_iso(),
    )
    save_named_controller(named_controllers_dir, created)
    return Activated(created)


def rename_named_controller(named_controllers_dir: Path, id_: str, new_display_name: str) -> NamedController:
    """@spec NAMEDCTRL-DATA-004"""
    for existing in load_registry(named_controllers_dir):
        if existing.id == id_:
            renamed = NamedController(
                id=existing.id,
                display_name=new_display_name,
                kind=existing.kind,
                profile_name=existing.profile_name,
                module_shape=existing.module_shape,
                created_at=existing.created_at,
            )
            save_named_controller(named_controllers_dir, renamed)
            return renamed
    raise ValueError(f"No Named Controller with id {id_!r}")


__all__ = [
    "NamedController",
    "Activated",
    "Ambiguous",
    "load_registry",
    "save_named_controller",
    "ensure_static_named_controller",
    "configurations_for_profile",
    "configurations_for_grid",
    "next_static_sibling_id",
    "create_static_named_controller",
    "shape_matches_connected_hardware",
    "default_display_name",
    "next_grid_id",
    "create_grid_named_controller",
    "resolve_grid_named_controller",
    "rename_named_controller",
]
