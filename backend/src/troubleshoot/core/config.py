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


_REPO_ROOT_ENV = Path(__file__).resolve().parents[4] / ".env"


def _load_dotenv(env_path: Path = Path(".env")) -> None:
    """Minimal zero-dependency .env loader (existing os.environ values take precedence)."""
    target = env_path if env_path.is_file() else _REPO_ROOT_ENV
    if not target.is_file():
        return
    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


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
    def from_env(cls, env_path: Path | None = Path(".env")) -> Settings:
        if env_path is not None:
            _load_dotenv(env_path)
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
