"""The Active Grid Controller (docs/llds/intech-grid.md § Active Grid Controller,
§ MIDI -> Module/Element Resolution). Builds a `GridRuntimeController` from a
settled `GridTopology`, satisfying the same `ActiveController` shape
`ControllerProfile` does, without being a `ControllerProfile` instance - Grid's
shape is discovered at runtime, not declared in a YAML file.

**Phase 3 (Grid consolidation): thinned.** Every hardware fact — topology
walk order, per-role/per-module numbering, the addressing formula, the
raw-address table, collision detection — now lives in
`frontier_control_core.grid.resolution.build_grid_elements()`
(`~/github/control-core`, `docs/llds/grid.md`). This module keeps exactly
what stays DragonMIDI-local per that LLD's §Architectural Boundary: the
Mapping-Engine-coupled `GridRuntimeController` shape, its Bank-pairing into
`knob_to_fader`/`mute_to_fader` (reusing `mapping.py`'s existing
parameterized entry-builders, unchanged), `opinionated_map` population,
and the display-text (`control_names`) this LLD's own UI relies on.
Construction still fails closed: a multi-row topology, or any raw-MIDI-
address collision, aborts construction entirely rather than producing a
partial or best-guess controller.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from frontier_control_core.grid.resolution import (
    AddressCollision,
    GridElements,
    ModuleRef,
    UnsupportedTopology,
    build_grid_elements,
)
from frontier_control_core.grid.resolution import resolve_grid_event as _shared_resolve_grid_event
from frontier_control_core.grid.topology import GridTopology

from .events import MidiEvent
from .mapping import ControlsConfig, _MapEntry, _fader_entries, build_bank_membership
from .name_matching import fuzzy_contains

_Key = tuple[str, "int | None"]

# Corrected against real hardware (2026-11-04): a real Grid's CoreMIDI port
# name is simply "Grid" (the device's bare USB product string).
GRID_MIDI_MATCH_SUBSTRING = "grid"
GRID_PROFILE_NAME = "Intech Grid"

# One VSN1 module contributes exactly this many buttons - used only to
# recover a per-module local button number for display text from the
# global `grid_vsn1_button` index.
_VSN1_BUTTONS_PER_MODULE = 12

__all__ = [
    "GRID_MIDI_MATCH_SUBSTRING",
    "GRID_PROFILE_NAME",
    "UnsupportedTopology",
    "AddressCollision",
    "ModuleRef",
    "GridRuntimeController",
    "Ready",
    "build_grid_controller",
    "resolve_grid_event",
    "route_midi_event",
]


class GridRuntimeController:
    """Satisfies `active_controller.ActiveController` structurally. Not a
    frozen dataclass - its fields are derived from a topology snapshot, and
    `mark_stale()` mutates `is_stale` in place (docs/llds/intech-grid.md
    § Topology Change Policy)."""

    name: str = GRID_PROFILE_NAME
    has_native_mode: bool = False
    has_jog_wheel: bool = False
    has_scene_button: bool = False
    websocket_keys = None
    group_keys = None

    def __init__(
        self,
        *,
        default_channel: int,
        bank_count: int,
        bank_fader_keys: tuple[_Key, ...],
        fader_keys: frozenset[_Key],
        opinionated_map: Mapping[_Key, _MapEntry],
        control_names: Mapping[_Key, str],
        address_table: Mapping[_Key, _Key],
        topology: GridTopology | None = None,
        knob_to_fader: Mapping[_Key, _Key] | None = None,
        mute_to_fader: Mapping[_Key, _Key] | None = None,
        module_shape: tuple[str, ...] = (),
        control_module: Mapping[_Key, ModuleRef] | None = None,
    ) -> None:
        self.default_channel = default_channel
        self.bank_count = bank_count
        self.bank_fader_keys = bank_fader_keys
        self.fader_keys = fader_keys
        self.module_shape = module_shape
        self.control_module: dict[_Key, ModuleRef] = dict(control_module or {})
        self.module_count = len(module_shape)
        self.knob_to_fader: dict[_Key, _Key] = dict(knob_to_fader or {})
        self.mute_to_fader: dict[_Key, _Key] = dict(mute_to_fader or {})
        self.fader_to_knob: dict[_Key, _Key] = {fader_key: knob_key for knob_key, fader_key in self.knob_to_fader.items()}
        # Record/Select have no Grid equivalent - always empty, satisfying
        # the ActiveController Protocol structurally.
        self.record_to_fader: dict[_Key, _Key] = {}
        self.select_to_fader: dict[_Key, _Key] = {}
        self.opinionated_map = opinionated_map
        self.control_names = control_names
        self.address_table = address_table
        self.topology = topology
        self.is_stale = False

    def bank_fader_key(self, key: _Key) -> _Key | None:
        return self.knob_to_fader.get(key) or self.mute_to_fader.get(key)

    def matches(self, port_name: str) -> bool:
        return fuzzy_contains(GRID_MIDI_MATCH_SUBSTRING, port_name)

    def mark_stale(self) -> None:
        self.is_stale = True


@dataclass(frozen=True)
class Ready:
    controller: GridRuntimeController


def _build_control_names(elements: GridElements) -> dict[_Key, str]:
    """Reconstructs the exact same display text the pre-consolidation,
    inline version of this walk produced ("Grid Fader 3", "VSN1 #2 Button
    7", ...), now from the shared package's already-computed element
    lists rather than from a local topology walk."""
    recognized_vsn1_count = len(elements.vsn1_jog_keys)
    names: dict[_Key, str] = {}
    for key in elements.fader_keys:
        names[key] = f"Grid Fader {key[1]}"
    for key in elements.pot_keys:
        names[key] = f"Grid Pot {key[1]}"
    for key in elements.pbf4_button_keys:
        names[key] = f"Grid PBF4 Button {key[1]}"
    for key in elements.vsn1_button_keys:
        index = key[1]
        local_index = ((index - 1) % _VSN1_BUTTONS_PER_MODULE) + 1
        vsn1_ordinal = ((index - 1) // _VSN1_BUTTONS_PER_MODULE) + 1
        names[key] = f"VSN1 Button {local_index}" if recognized_vsn1_count == 1 else f"VSN1 #{vsn1_ordinal} Button {local_index}"
    for key in elements.vsn1_jog_keys:
        vsn1_ordinal = key[1]
        names[key] = "VSN1 Jog" if recognized_vsn1_count == 1 else f"VSN1 #{vsn1_ordinal} Jog"
    for key in elements.vsn1_jog_button_keys:
        vsn1_ordinal = key[1]
        names[key] = "VSN1 Jog Push" if recognized_vsn1_count == 1 else f"VSN1 #{vsn1_ordinal} Jog Push"
    return names


def build_grid_controller(topology: GridTopology) -> "Ready | UnsupportedTopology | AddressCollision":
    """@spec GRID-CTRL-001 through GRID-CTRL-005, GRID-CTRL-009, GRID-CTRL-012,
    GRID-CTRL-013, GRID-TOPO-010, GRID-TOPO-011

    Delegates every hardware fact to `frontier_control_core.grid.
    resolution.build_grid_elements()`; `_controller_from_elements()` is the
    Mapping-Engine-shaped enrichment layered on top (Bank-pairing,
    `opinionated_map`, display text). Split out so `GridLifecycle` (below)
    can reuse the enrichment step directly against the `GridElements` the
    shared `grid.lifecycle.GridLifecycle` already computed, without
    re-deriving it from the topology a second time.
    """
    outcome = build_grid_elements(topology)
    if isinstance(outcome, (UnsupportedTopology, AddressCollision)):
        return outcome
    return Ready(controller=_controller_from_elements(outcome.elements, topology))


def _controller_from_elements(elements: GridElements, topology: GridTopology | None) -> GridRuntimeController:
    fader_raw_ccs = [index for _, index in elements.fader_keys]
    membership = build_bank_membership(
        ControlsConfig(faders=tuple(fader_raw_ccs), knobs=(), mutes=(), solos=(), transport={}, jog_wheel=None),
        key_type="grid_fader",
    )
    opinionated_map = _fader_entries(fader_raw_ccs, key_type="grid_fader")

    # PBF4's pot/button per-tag counters increment in lockstep with its
    # fader's own (every PBF4 module contributes exactly one of each per
    # channel, in the same per-module order), so index i's pot/fader/button
    # always belong to the same physical channel strip across any
    # number/order of PBF4 modules mixed with VSN1 modules. `min(...,
    # bank_count)` is defensive only - it's always equal today, since no
    # other module type contributes a fader. @spec GRID-CTRL-011
    bank_count = elements.fader_count
    pot_count = min(len(elements.pot_keys), bank_count)
    button_count = min(len(elements.pbf4_button_keys), bank_count)
    knob_to_fader = {("grid_pbf4_pot", i): ("grid_fader", i) for i in range(1, pot_count + 1)}
    mute_to_fader = {("grid_pbf4_button", i): ("grid_fader", i) for i in range(1, button_count + 1)}

    return GridRuntimeController(
        default_channel=elements.default_channel,
        bank_count=bank_count,
        bank_fader_keys=membership["bank_fader_keys"],
        fader_keys=membership["fader_keys"],
        opinionated_map=opinionated_map,
        control_names=_build_control_names(elements),
        address_table=elements.address_table,
        topology=topology,
        knob_to_fader=knob_to_fader,
        mute_to_fader=mute_to_fader,
        module_shape=elements.module_shape,
        control_module=elements.control_module,
    )


def resolve_grid_event(event: MidiEvent, controller: GridRuntimeController) -> MidiEvent | None:
    """Resolves a raw Grid `MidiEvent` into one carrying a stable logical
    identity, via the shared package's generic `resolve_grid_event()`.
    Returns `None` - never guesses - if the controller is stale or the
    event matches nothing.

    @spec GRID-MIDI-003, GRID-MIDI-004, GRID-MIDI-005, GRID-MIDI-006, GRID-MIDI-007
    """
    if controller.is_stale:
        return None
    return _shared_resolve_grid_event(event, controller.address_table)


def route_midi_event(event: MidiEvent, *, grid_active: bool, controller: GridRuntimeController | None) -> MidiEvent | None:
    """The one Grid-specific branch `app.py`'s MIDI input dispatch needs,
    deliberately kept out of every output path (OSC/WebSocket/keystroke) -
    those only ever see whatever this function returns, exactly as they see a
    Korg event. When Grid isn't the active controller, `event` passes through
    completely untouched (the existing static-profile path is unaffected).
    When Grid is active but no settled `GridRuntimeController` exists yet (or
    the event doesn't resolve), returns `None` - dropped safely, never guessed.

    @spec GRID-MAP-001
    """
    if not grid_active:
        return event
    if controller is None:
        return None
    return resolve_grid_event(event, controller)
