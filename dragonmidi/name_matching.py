"""normalize_name()/fuzzy_contains() now live in
frontier_control_core.device.name_matching — re-exported here so existing
`dragonmidi.name_matching` imports keep working unchanged. See
~/github/control-core/docs/implementation-plan-phase-1.md Step 7.
"""

from __future__ import annotations

from frontier_control_core.device.name_matching import fuzzy_contains, normalize_name

__all__ = ["fuzzy_contains", "normalize_name"]
