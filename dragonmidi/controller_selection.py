"""Controller Profile dropdown choice representation (docs/llds/intech-grid.md
§ Active Grid Controller). A loaded `ControllerProfile` is available
immediately; "Intech Grid" must be offerable in the dropdown *before* a
`GridRuntimeController` exists at all (its shape isn't known until topology
settles) - a `GridChoice` is a bare selection marker, never a fabricated
static profile standing in for one.

Phase 4 (Controller Identity & Catalog) migration: `StaticChoice`/
`GridChoice`/`build_controller_choices()` are now a thin rename wrapper over
`frontier_control_core.identity.controller_list`'s generalized
`FixedChoice`/`DynamicChoice` — behavior and ordering are unchanged
(CTLID-LIST-003); this module's own types stay for every existing call
site's sake (`app.py`'s dropdown population reads `.profile`/`.name` off
these, not off the shared types directly).
"""

from __future__ import annotations

from dataclasses import dataclass

from frontier_control_core.identity.control_identity import DeviceClass
from frontier_control_core.identity.elements import ControllerElements

from .controller_profile import ControllerProfile
from .grid_controller import GRID_PROFILE_NAME as GRID_CHOICE_NAME

# A placeholder DeviceClass for every static (Korg-class) profile — Phase 1's
# ControllerProfile carries no manufacturer field, so this is not asserted
# as a verified hardware fact; see named_controller_registry.py's identical,
# already-accepted limitation.
_UNKNOWN_MANUFACTURER = "unknown"
_GRID_DEVICE_CLASS = DeviceClass(manufacturer="Intech Studio", model="Grid")


@dataclass(frozen=True)
class StaticChoice:
    profile: ControllerProfile

    @property
    def name(self) -> str:
        return self.profile.name


@dataclass(frozen=True)
class GridChoice:
    name: str = GRID_CHOICE_NAME


ControllerChoice = StaticChoice | GridChoice


def build_controller_choices(profiles: tuple[ControllerProfile, ...]) -> tuple[ControllerChoice, ...]:
    """Every discovered static profile, in their existing order, with the
    built-in Intech Grid choice appended last. Delegates its ordering
    contract to the shared, generalized `build_controller_choices()`
    (`CTLID-LIST-001`), translating between this module's own
    `ControllerProfile`-based types and the shared `ControllerElements`-
    based ones purely for the duration of this call — DragonMIDI's own
    `StaticChoice`/`GridChoice` are unchanged and still what every call
    site here receives.
    """
    from frontier_control_core.identity.controller_list import build_controller_choices as _shared_build_choices

    fixed = tuple(
        ControllerElements(device_class=DeviceClass(manufacturer=_UNKNOWN_MANUFACTURER, model=p.name)) for p in profiles
    )
    shared_choices = _shared_build_choices(fixed=fixed, dynamic=(_GRID_DEVICE_CLASS,))
    result: list[ControllerChoice] = []
    profile_by_name = {p.name: p for p in profiles}
    for choice in shared_choices:
        if choice.device_class == _GRID_DEVICE_CLASS:
            result.append(GridChoice())
        else:
            result.append(StaticChoice(profile=profile_by_name[choice.device_class.model]))
    return tuple(result)


__all__ = ["StaticChoice", "GridChoice", "ControllerChoice", "build_controller_choices"]
