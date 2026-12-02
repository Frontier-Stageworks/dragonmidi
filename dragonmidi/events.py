from __future__ import annotations

from dataclasses import dataclass

# MidiEvent now lives in frontier_control_core.device.events — re-exported
# here so existing `dragonmidi.events` imports keep working unchanged.
# OscMessage/KeyCombo/WebSocketCommand below are Dragonframe-specific
# output shapes, out of Control Core's scope, and stay local.
from frontier_control_core.device.events import MidiEvent

__all__ = ["MidiEvent", "OscMessage", "KeyCombo", "WebSocketCommand"]


@dataclass(frozen=True)
class OscMessage:
    address: str
    args: tuple


@dataclass(frozen=True)
class KeyCombo:
    """A synthesized OS-level keystroke: modifiers held down, then `key` tapped.

    @spec KEY-SEND-001
    """

    modifiers: frozenset[str]
    key: str


@dataclass(frozen=True)
class WebSocketCommand:
    """A Dragonframe WebSocket input command.

    @spec WS-SEND-001, WS-SEND-002
    """

    input: str
    operation: str = ""
    params: tuple = ()
