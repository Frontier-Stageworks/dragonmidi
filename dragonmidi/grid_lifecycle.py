"""Grid lifecycle orchestrator (docs/llds/intech-grid.md § Initialization
Lifecycle, § Topology Change Policy, § Grid CDC Transport's ambiguous-chains
rule).

**Phase 3 (Grid consolidation): thinned.** The hardware-fact state machine
— transport discovery, frame parsing, settle/structural-change/staleness
tracking, including the arrival-time-byte-timestamping and 2.0s-disconnect-
timeout fixes adopted during this consolidation — now lives in
`frontier_control_core.grid.lifecycle.GridLifecycle`
(`~/github/control-core`, `docs/llds/grid.md`). This module wraps it,
translating the shared, generic `GridStatus` vocabulary into DragonMIDI's
own existing status names (unchanged, so `app.py` and this module's own
callers need no changes), and layering DragonMIDI's own Mapping-Engine-
shaped `GridRuntimeController` enrichment on top of the shared
`GridElements` the wrapped lifecycle produces — without re-deriving it
from the topology a second time (`grid_controller._controller_from_
elements()`).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from enum import Enum

from frontier_control_core.grid.lifecycle import GridLifecycle as _SharedGridLifecycle
from frontier_control_core.grid.lifecycle import GridStatus as _SharedGridStatus
from frontier_control_core.grid.resolution import GridElements
from frontier_control_core.grid.topology import DEFAULT_SETTLE_WINDOW_SECONDS
from frontier_control_core.grid.transport import GridTransport

from .events import MidiEvent
from .grid_controller import GRID_PROFILE_NAME, GridRuntimeController, _controller_from_elements, route_midi_event


class GridStatus(Enum):
    WAITING = "waiting"  # no candidate port yet, or not yet settled
    AMBIGUOUS = "ambiguous"  # more than one candidate Grid CDC port found
    INITIALIZING = "initializing"  # a port is open, topology hasn't settled yet
    ACTIVE = "active"
    UNSUPPORTED = "unsupported"  # settled, but the topology fails validation (multi-row, multi-VSN1)
    COLLISION = "collision"  # settled, but address-table construction found a collision
    STALE = "stale"  # was ACTIVE; a structural change invalidated it - requires reinitialize()


_SHARED_STATUS_MAP: dict[_SharedGridStatus, GridStatus] = {
    _SharedGridStatus.WAITING: GridStatus.WAITING,
    _SharedGridStatus.AMBIGUOUS_TRANSPORT: GridStatus.AMBIGUOUS,
    _SharedGridStatus.INITIALIZING: GridStatus.INITIALIZING,
    _SharedGridStatus.ACTIVE: GridStatus.ACTIVE,
    _SharedGridStatus.STALE: GridStatus.STALE,
    _SharedGridStatus.UNSUPPORTED_TOPOLOGY: GridStatus.UNSUPPORTED,
    _SharedGridStatus.ADDRESS_COLLISION: GridStatus.COLLISION,
}


class GridLifecycle:
    """@spec GRID-DISCOVER-003, GRID-DISCOVER-004, GRID-DISCOVER-005, GRID-TOPO-007
    @spec GRID-TOPO-012, GRID-MIDI-005
    """

    def __init__(
        self,
        transport: GridTransport,
        *,
        clock: Callable[[], float] = time.monotonic,
        settle_window: float = DEFAULT_SETTLE_WINDOW_SECONDS,
    ) -> None:
        self._shared = _SharedGridLifecycle(transport, clock=clock, settle_window=settle_window)
        self._controller: GridRuntimeController | None = None
        # Cached, not a pure pass-through property, so a test double can
        # still force a status directly (`lifecycle._status = ...`) the
        # same way it could against the pre-consolidation implementation -
        # kept in sync with the wrapped shared lifecycle on every poll().
        self._status = GridStatus.WAITING

    @property
    def status(self) -> GridStatus:
        return self._status

    @property
    def controller(self) -> GridRuntimeController | None:
        return self._controller

    @property
    def unsupported_reason(self) -> str | None:
        return self._shared.unsupported_reason

    def poll(self) -> None:
        elements: GridElements | None = self._shared.poll()
        self._status = _SHARED_STATUS_MAP[self._shared.status]
        if elements is not None:
            self._controller = _controller_from_elements(elements, topology=None)
        elif self._status is GridStatus.STALE and self._controller is not None and not self._controller.is_stale:
            # The shared lifecycle has already transitioned to STALE
            # internally; mirror that onto the GridRuntimeController wrapper
            # this app's own MappingEngine/MidiInputAdapter hold a reference
            # to, so resolve_grid_event() (which checks controller.is_stale,
            # not this class's own status) stops resolving immediately too.
            self._controller.mark_stale()

    def reinitialize(self) -> None:
        """Reselecting "Intech Grid" from the Controller Profile dropdown
        calls this: closes the current connection (if any) and resets to a
        fresh discovery/settle cycle - the only supported way to pick up a
        structural change (docs/llds/intech-grid.md § Topology Change Policy)."""
        self._shared.select()
        self._status = GridStatus.WAITING
        self._controller = None


class GridAppCoordinator:
    """The Qt-independent decisions `app.py`'s composition root needs to make
    Intech Grid a real selectable controller, wrapping a `GridLifecycle`
    without owning any widget. Every method here is a direct question the
    app's Controller Profile dropdown and MIDI dispatch path ask once per
    event or tick - deliberately small enough to unit test without Qt, a real
    serial port, or a `QMainWindow` (docs/llds/intech-grid.md § Application
    Integration).

    `app.py` still owns installing a newly-ready controller into the
    MappingEngine/MidiInputAdapter and rebuilding the Mapping View/
    Configuration dialog - this class only decides *when* that must happen
    (`poll()`'s return value) and *whether* an incoming MIDI event should
    reach the Mapping Engine at all (`route_event()`).
    """

    def __init__(self, grid_lifecycle: GridLifecycle) -> None:
        self._grid_lifecycle = grid_lifecycle
        self.grid_active = False

    @property
    def lifecycle(self) -> GridLifecycle:
        return self._grid_lifecycle

    @property
    def status(self) -> GridStatus:
        return self._grid_lifecycle.status

    @property
    def unsupported_reason(self) -> str | None:
        return self._grid_lifecycle.unsupported_reason

    def select_static(self) -> None:
        """The user picked a static (YAML) Controller Profile from the
        dropdown. If Grid was active, cleanly releases its CDC connection;
        otherwise a no-op."""
        if self.grid_active:
            self._grid_lifecycle.reinitialize()
        self.grid_active = False

    def select_grid(self) -> None:
        """The user picked "Intech Grid" from the dropdown - including
        reselecting it after STALE/UNSUPPORTED/COLLISION, which always
        performs a fresh discovery/settle cycle (there is no other supported
        way to pick up a structural change)."""
        self.grid_active = True
        self._grid_lifecycle.reinitialize()

    def poll(self) -> GridRuntimeController | None:
        """Call once per UI tick. A no-op unless Grid is the active
        selection. Returns the `GridRuntimeController` exactly once, on the
        tick it first becomes ready - the signal `app.py` uses to install it
        as the active MappingEngine/MIDI controller and rebuild the Mapping
        View for its `bank_count`. Returns `None` on every other tick,
        including all later ticks against the same ready controller."""
        if not self.grid_active:
            return None
        previous = self._grid_lifecycle.controller
        self._grid_lifecycle.poll()
        current = self._grid_lifecycle.controller
        if current is not None and current is not previous:
            return current
        return None

    def should_poll_midi_discovery(self) -> bool:
        """False only while Grid is selected but not yet settled
        (WAITING/AMBIGUOUS/INITIALIZING) - there is no profile pattern to
        match a MIDI port against yet, and polling would otherwise try to
        reconnect against whichever static profile was previously active.
        True once Grid is ACTIVE or STALE (its MIDI port pattern is known,
        matching should continue normally) and whenever Grid isn't selected
        at all."""
        return not (self.grid_active and self._grid_lifecycle.controller is None)

    def route_event(self, event: MidiEvent) -> MidiEvent | None:
        """The one Grid-specific branch the MIDI input dispatch path needs,
        before the event reaches the Mapping Engine. Passes `event` through
        untouched when Grid isn't active (the static-profile path is
        unaffected); drops it (`None`) when Grid is active but not yet ready,
        or once stale/unresolvable."""
        return route_midi_event(event, grid_active=self.grid_active, controller=self._grid_lifecycle.controller)

    def status_override(self) -> str | None:
        """What `status_presenter.midi_indicator()`'s `status_override`
        parameter should receive this tick - `None` whenever Grid isn't the
        active selection (the ordinary connected/waiting-text logic applies
        unchanged), otherwise Grid's own current-state text (`None` for
        ACTIVE too, letting the ordinary logic take back over once settled).
        """
        if not self.grid_active:
            return None
        return grid_status_text(self.status, self.unsupported_reason)

    def is_error(self) -> bool:
        """Whether the Status UI's existing error-dot flag should be set this
        tick on Grid's account - always `False` when Grid isn't active."""
        return self.grid_active and grid_status_is_error(self.status)


_STATUS_TEXT: dict[GridStatus, str] = {
    GridStatus.WAITING: f"Waiting for {GRID_PROFILE_NAME}…",
    GridStatus.AMBIGUOUS: f"{GRID_PROFILE_NAME}: multiple devices found — disconnect one",
    GridStatus.INITIALIZING: f"{GRID_PROFILE_NAME}: initializing topology…",
    GridStatus.COLLISION: f"{GRID_PROFILE_NAME}: address collision — reselect to retry",
    GridStatus.STALE: f"{GRID_PROFILE_NAME}: topology changed — reselect to apply",
}

_ERROR_STATUSES = frozenset({GridStatus.UNSUPPORTED, GridStatus.COLLISION, GridStatus.STALE, GridStatus.AMBIGUOUS})


def grid_status_text(status: GridStatus, reason: str | None) -> str | None:
    """The Status UI's existing free-text connection-status line can show any
    of these verbatim (docs/llds/intech-grid.md § UI Implications's five-state
    table) - no new widget. `None` for `ACTIVE` specifically: once active, the
    normal "connected device name, or waiting for {profile}" logic
    (`status_presenter.midi_indicator()`) already says the right thing."""
    if status is GridStatus.ACTIVE:
        return None
    if status is GridStatus.UNSUPPORTED:
        return f"{GRID_PROFILE_NAME}: unsupported topology ({reason})" if reason else f"{GRID_PROFILE_NAME}: unsupported topology"
    return _STATUS_TEXT[status]


def grid_status_is_error(status: GridStatus) -> bool:
    """Whether this status should light the Status UI's existing *error* dot -
    repurposed for Grid the same way it already carries a different concrete
    meaning per profile (Native Mode failure for the Studio, OSC listener-bind
    failure elsewhere)."""
    return status in _ERROR_STATUSES
