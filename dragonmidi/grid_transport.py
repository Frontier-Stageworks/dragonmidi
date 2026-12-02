"""Compatibility re-export shim — the Grid CDC transport now lives in
`frontier_control_core.grid.transport` (Phase 3, `docs/llds/grid.md` in
`~/github/control-core`). This file contains no hardware-implementation
logic of its own; it exists only so existing internal import paths
(`from dragonmidi.grid_transport import ...`) keep working unchanged."""

from frontier_control_core.grid.transport import (
    BAUD_RATE,
    GRID_CDC_MATCH_SUBSTRING,
    GRID_VID_PID_PAIRS,
    GridConnection,
    GridTransport,
    SerialGridTransport,
    is_candidate_cdc_port,
)

__all__ = [
    "BAUD_RATE",
    "GRID_VID_PID_PAIRS",
    "GRID_CDC_MATCH_SUBSTRING",
    "GridConnection",
    "GridTransport",
    "SerialGridTransport",
    "is_candidate_cdc_port",
]
