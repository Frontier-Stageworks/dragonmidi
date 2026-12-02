"""Compatibility re-export shim — the Grid runtime topology model now
lives in `frontier_control_core.grid.topology` (Phase 3,
`docs/llds/grid.md` in `~/github/control-core`), including the
hardware-validated disconnect-timeout correction (500ms -> 2.0s) and
arrival-time byte-timestamping fix adopted during this consolidation.
This file contains no hardware-implementation logic of its own; it
exists only so existing internal import paths
(`from dragonmidi.grid_topology import ...`) keep working unchanged."""

from frontier_control_core.grid.topology import (
    DEFAULT_SETTLE_WINDOW_SECONDS,
    DISCONNECT_TIMEOUT_SECONDS,
    GridModule,
    GridTopology,
    GridTopologyBuilder,
    normalize_linear_order,
    validate_single_row,
)

__all__ = [
    "DISCONNECT_TIMEOUT_SECONDS",
    "DEFAULT_SETTLE_WINDOW_SECONDS",
    "GridModule",
    "GridTopology",
    "GridTopologyBuilder",
    "normalize_linear_order",
    "validate_single_row",
]
