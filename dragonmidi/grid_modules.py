"""Compatibility re-export shim — Grid module definitions now live in
`frontier_control_core.grid.modules` (Phase 3, `docs/llds/grid.md` in
`~/github/control-core`). This file contains no hardware-implementation
logic of its own; it exists only so existing internal import paths
(`from dragonmidi.grid_modules import ...`) keep working unchanged."""

from frontier_control_core.grid.modules import (
    MODULE_DEFINITIONS,
    PBF4_DEFINITION,
    VSN1_DEFINITION,
    GridElement,
    GridModuleDefinition,
    ModuleType,
    definition_for_type,
    module_type_from_hwcfg,
)

__all__ = [
    "ModuleType",
    "GridElement",
    "GridModuleDefinition",
    "PBF4_DEFINITION",
    "VSN1_DEFINITION",
    "MODULE_DEFINITIONS",
    "module_type_from_hwcfg",
    "definition_for_type",
]
