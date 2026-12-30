"""Environment-backed configuration with local-first defaults."""

from __future__ import annotations

import os
import platform
from dataclasses import dataclass
from pathlib import Path

from troubleshoot.core.models import OSType


def detect_os_type() -> OSType:
    system = platform.system().lower()
    if system == "windows":
        return OSType.WINDOWS
    if system == "linux":
        return OSType.LINUX
    return OSType.UNKNOWN


@dataclass(frozen=True)
class Settings:
    data_dir: Path = Path("data")
    sqlite_path: Path = Path("data/events.db")
    os_type: OSType = detect_os_type()
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.5-flash"
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str | None = None

    @classmethod
    def from_env(cls) -> Settings:
        data_dir = Path(os.getenv("TROUBLESHOOT_DATA_DIR", "data"))
        sqlite_path = Path(os.getenv("TROUBLESHOOT_SQLITE_PATH", str(data_dir / "events.db")))
        return cls(
            data_dir=data_dir,
            sqlite_path=sqlite_path,
            os_type=detect_os_type(),
            gemini_api_key=os.getenv("GEMINI_API_KEY") or None,
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            neo4j_uri=os.getenv("NEO4J_URI", "bolt://localhost:7687"),
            neo4j_user=os.getenv("NEO4J_USER", "neo4j"),
            neo4j_password=os.getenv("NEO4J_PASSWORD") or None,
        )
