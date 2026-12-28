"""Application entry point."""

from troubleshoot.core.config import Settings


def main() -> int:
    settings = Settings.from_env()
    print(f"troubleshoot initialized (data_dir={settings.data_dir}, os={settings.os_type.value})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
