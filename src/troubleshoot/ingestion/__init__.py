"""Event ingestion modules: OS collectors, conversation parser, and normalization."""

from troubleshoot.ingestion.base import EventCollector
from troubleshoot.ingestion.conversation import (
    ConversationEventParser,
    ConversationIngestionPipeline,
    IngestionResult,
)

__all__ = [
    "ConversationEventParser",
    "ConversationIngestionPipeline",
    "EventCollector",
    "IngestionResult",
]
