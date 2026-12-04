"""Compatibility re-export shim (Phase 5) — Guided Capture and Guided
Verify's domain logic now live in `frontier_control_core.diagnostics.
capture`/`.verify`, generalized for reuse across applications and
extended with ambiguous-candidate resolution, observed value-range/
semantics detection, full capability comparison (not identity alone), and
the dispatch-inhibition handshake (DEC-019). This file contains no
duplicated logic of its own; it exists only so this app's own existing
internal import paths (`from .capture_session import ...`) keep working.

Guided Verify's `VerifyStep`/`build_verify_steps()` now carry a full
`identity.control_identity.ControlDescriptor` (declared capability — value
range, semantics) rather than a bare `(type, number)` key, and
`GuidedVerifySession` resolves identity through the controller's own
`address_table` (Phase 4's `identity.elements.ControllerElements`) instead
of a bespoke key comparison — see docs/llds/shared-diagnostics.md
Decision 4. `midi_monitor_widgets.py`'s own `_build_descriptors()` builds
that `ControllerElements` and is this module's one real caller of the
changed signature.
"""

from __future__ import annotations

from frontier_control_core.diagnostics.capture import (
    AmbiguousCaptureCandidates,
    CaptureResult,
    CaptureStep,
    GuidedCaptureSession,
    build_capture_steps,
    build_report,
    save_capture_session,
)
from frontier_control_core.diagnostics.session import DispatchInhibition, DispatchInhibitionRefused
from frontier_control_core.diagnostics.verify import (
    GuidedVerifySession,
    VerifyResult,
    VerifyStep,
    actual_identity,
    build_verify_report,
    build_verify_steps,
    save_verify_session,
)

__all__ = [
    "AmbiguousCaptureCandidates",
    "CaptureResult",
    "CaptureStep",
    "DispatchInhibition",
    "DispatchInhibitionRefused",
    "GuidedCaptureSession",
    "GuidedVerifySession",
    "VerifyResult",
    "VerifyStep",
    "actual_identity",
    "build_capture_steps",
    "build_report",
    "build_verify_report",
    "build_verify_steps",
    "save_capture_session",
    "save_verify_session",
]
