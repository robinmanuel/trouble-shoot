"""Base collector protocol for Windows and future Linux (CachyOS) collectors."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable

from troubleshoot.core.models import EventRecord, OSType


class EventCollector(ABC):
    """Abstract interface implemented by OS-specific and conversational collectors."""

    @property
    @abstractmethod
    def os_type(self) -> OSType:
        """Operating system targeted by this collector."""

    @abstractmethod
    def collect(self) -> Iterable[EventRecord]:
        """Collect and yield normalized event records."""
