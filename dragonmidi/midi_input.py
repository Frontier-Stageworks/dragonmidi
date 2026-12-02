"""MidiBackend, MidoBackend, MidiInputAdapter, normalize_raw,
native_mode_message now live in frontier_control_core.device — re-exported
here so existing `dragonmidi.midi_input` imports keep working unchanged.
`profile` is typed against frontier_control_core's own, deliberately
minimal `ActiveController`; `dragonmidi.active_controller.ActiveController`
(14-member... see ~/github/control-core/docs/extraction-provenance-matrix.md
for the corrected 19-member count) stays local, unchanged, and satisfies
the shared, narrower Protocol structurally with zero code change. See
~/github/control-core/docs/implementation-plan-phase-1.md Step 7.
"""

from __future__ import annotations

from frontier_control_core.device.adapter import MidiInputAdapter
from frontier_control_core.device.backend import (
    MidiBackend,
    MidoBackend,
    native_mode_message,
    normalize_raw,
)

__all__ = [
    "MidiBackend",
    "MidiInputAdapter",
    "MidoBackend",
    "native_mode_message",
    "normalize_raw",
]
