"""Controller Profile Loader. Discovery, merging, and schema validation of
Controller Profile config files are now delegated to
frontier_control_core's shared `load_controller_profiles()`; each
resulting minimal profile is then enriched through this module's own
`mapping.build_profile()` call, producing DragonMIDI's own richer,
locally-defined `ControllerProfile` (`dragonmidi/controller_profile.py`,
unchanged). First-run user-directory seeding moved to the explicit
`seed_user_profile_directory()`, called here with this module's own
README text and example profile, unchanged from this module's previous
inline seeding. See
~/github/control-core/docs/implementation-plan-phase-1.md Step 7.

**Known, accepted limitation**: if `build_profile()`'s own cross-field
validation (e.g. `has_jog_wheel=True` with no `jog_wheel` CC declared —
a check the shared loader's generic schema validation does not perform)
rejects an otherwise well-formed file, the resulting `LoadFailure.path`
cannot name that file exactly — the shared loader's `LoadResult` does not
carry a profile's originating path forward once parsing succeeds. The
invariant this still preserves, matching the original implementation's
behavior, is the one that matters: one such file is recorded as a
failure and excluded, not a crash that blocks every other profile from
loading.

@spec PROFILE-LOAD-001 through PROFILE-LOAD-011
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from frontier_control_core.identity.controller_profile import ControlsConfigError
from frontier_control_core.identity.profile_loader import (
    load_controller_profiles as _shared_load_controller_profiles,
    seed_user_profile_directory,
)

from .controller_profile import ControllerProfile
from .mapping import build_profile

_README_TEXT = """# DragonMIDI Controller Profiles

Drop a `.yaml` (or `.yml`) file in this folder to add a new MIDI control surface to
DragonMIDI's Controller Profile dropdown - no code changes, no rebuild. Relaunch
DragonMIDI after adding, editing, or removing a file here for the change to take
effect.

A file here with the same `name` as one of DragonMIDI's bundled profiles overrides
it entirely.

See the Controller Profile authoring guide for the full config file schema.
`nanokontrol2.yaml.example` in this folder is a working example - rename it (drop
the trailing `.example`) to try it.
"""

_EXAMPLE_FILENAME = "nanokontrol2.yaml.example"

_EXAMPLE_PROFILE = {
    "name": "nanoKONTROL2",
    "match_substring": "nanokontrol2",
    "has_native_mode": False,
    "default_channel": 1,
    "has_jog_wheel": False,
    "has_scene_button": False,
    "setup_hint": "Hold SET MARKER + CYCLE while powering on for CC mode",
    "controls": {
        "faders": list(range(8)),
        "knobs": list(range(16, 24)),
        "mutes": list(range(48, 56)),
        "solos": list(range(32, 40)),
        "transport": {
            "record": 45,
            "play": 41,
            "stop": 42,
            "rewind": 43,
            "fast_forward": 44,
            "cycle": 46,
            "previous_marker": 61,
            "next_marker": 62,
            "previous_track": 58,
            "next_track": 59,
        },
    },
}


@dataclass(frozen=True)
class LoadFailure:
    path: Path
    reason: str


@dataclass(frozen=True)
class LoadResult:
    profiles: tuple[ControllerProfile, ...]
    failures: tuple[LoadFailure, ...]


def load_controller_profiles(bundled_dir: Path, user_dir: Path) -> LoadResult:
    """Discovers Controller Profiles from the bundled folder (shipped inside the app
    build) and the user-local folder (read directly off disk, no rebuild needed),
    via frontier_control_core's shared loader, then enriches each one through
    this module's own `mapping.build_profile()` to produce DragonMIDI's own
    richer `ControllerProfile`, including its Mapping-Engine-derived fields.

    @spec PROFILE-LOAD-001, PROFILE-LOAD-002, PROFILE-LOAD-003, PROFILE-LOAD-004
    @spec PROFILE-LOAD-005, PROFILE-LOAD-006, PROFILE-LOAD-007, PROFILE-LOAD-008
    @spec PROFILE-LOAD-009, PROFILE-LOAD-010, PROFILE-LOAD-011
    """
    seed_user_profile_directory(user_dir, _README_TEXT, _EXAMPLE_FILENAME, _EXAMPLE_PROFILE)

    shared_result = _shared_load_controller_profiles(bundled_dir, user_dir)

    profiles: list[ControllerProfile] = []
    failures: list[LoadFailure] = [LoadFailure(path=f.path, reason=f.reason) for f in shared_result.failures]

    for p in shared_result.profiles:
        try:
            profiles.append(
                build_profile(
                    name=p.name,
                    match_substring=p.match_substring,
                    has_native_mode=p.has_native_mode,
                    default_channel=p.default_channel,
                    has_jog_wheel=p.has_jog_wheel,
                    has_scene_button=p.has_scene_button,
                    controls=p.controls,
                    setup_hint=p.setup_hint,
                    unconfirmed_channel_controls=p.unconfirmed_channel_controls,
                    unconfirmed_global_controls=p.unconfirmed_global_controls,
                )
            )
        except (ControlsConfigError, TypeError, ValueError) as exc:
            # See module docstring's "Known, accepted limitation": the shared
            # loader's LoadResult does not carry a profile's originating path
            # forward once generic parsing succeeds, so this failure can only
            # name the profile, not the file - what matters is that it is
            # recorded and excluded, not that it crashes every other profile.
            failures.append(LoadFailure(path=Path(p.name), reason=str(exc)))

    return LoadResult(profiles=tuple(profiles), failures=tuple(failures))
