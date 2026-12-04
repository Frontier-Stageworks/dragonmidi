"""Compatibility re-export shim (Phase 5) — the MIDI Input Monitor's
domain logic now lives in `frontier_control_core.diagnostics.monitor`,
generalized for reuse across applications (Guided Capture/Verify, Grid
status composition) and extended with explicit drop-counting, a
cross-stage correlation id, and observer-exception isolation. This file
contains no duplicated logic of its own; it exists only so this app's own
existing internal import paths (`from .midi_monitor import ...`) and its
existing test suite keep working unchanged. See
docs/llds/shared-diagnostics.md.
"""

from __future__ import annotations

from frontier_control_core.diagnostics.monitor import (
    DiagnosticMonitor as MidiMonitor,
)
from frontier_control_core.diagnostics.monitor import (
    MonitorEvent,
    format_channel,
    format_event_type,
    format_module,
    format_number,
    format_resolved,
)

__all__ = [
    "MidiMonitor",
    "MonitorEvent",
    "format_channel",
    "format_event_type",
    "format_module",
    "format_number",
    "format_resolved",
]
