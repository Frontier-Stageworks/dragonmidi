"""Compatibility re-export shim — the Grid BRC frame/heartbeat parser now
lives in `frontier_control_core.grid.protocol` (Phase 3,
`docs/llds/grid.md` in `~/github/control-core`). This file contains no
hardware-implementation logic of its own; it exists only so existing
internal import paths (`from dragonmidi.grid_protocol import ...`) keep
working unchanged."""

from frontier_control_core.grid.protocol import (
    EOB,
    EOT,
    LF,
    SOH,
    STX,
    GridFrameAccumulator,
    GridHeartbeat,
    encode_heartbeat_frame,
)

__all__ = [
    "SOH",
    "STX",
    "EOB",
    "EOT",
    "LF",
    "GridHeartbeat",
    "GridFrameAccumulator",
    "encode_heartbeat_frame",
]
