"""Event ingestion modules: OS collectors, conversation parser, and normalization."""

from troubleshoot.ingestion.base import EventCollector
from troubleshoot.ingestion.conversation import (
    ConversationEventParser,
    ConversationIngestionPipeline,
    IngestionResult,
)
from troubleshoot.ingestion.linux import LinuxEventCollector
from troubleshoot.ingestion.windows import WindowsEventCollector

__all__ = [
    "ConversationEventParser",
    "ConversationIngestionPipeline",
    "EventCollector",
    "IngestionResult",
    "LinuxEventCollector",
    "WindowsEventCollector",
]
