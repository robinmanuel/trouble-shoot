"""Application CLI entry point."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from troubleshoot.core.config import Settings
from troubleshoot.diagnostics import DiagnosticEngine
from troubleshoot.ingestion import ConversationIngestionPipeline, WindowsEventCollector
from troubleshoot.memory import SQLiteEventLedger


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="troubleshoot",
        description="Local-first AI system engineer with persistent event memory.",
    )
    sub = parser.add_subparsers(dest="command")

    log_cmd = sub.add_parser("log", help="Record a conversational system event.")
    log_cmd.add_argument("message", help="Event description to parse and store.")

    tl_cmd = sub.add_parser("timeline", help="Inspect chronological event history.")
    tl_cmd.add_argument("--category", default=None, help="Filter by event category.")
    tl_cmd.add_argument("--search", default=None, help="Substring filter on summary/provenance.")
    tl_cmd.add_argument("--limit", type=int, default=25, help="Maximum rows to display.")

    diag_cmd = sub.add_parser("diagnose", help="Analyze an issue against stored history.")
    diag_cmd.add_argument("message", help="Problem description to diagnose.")
    diag_cmd.add_argument("--no-persist", action="store_true", help="Do not store the prompt event.")
    diag_cmd.add_argument(
        "--use-gemini",
        action="store_true",
        help="Add a Gemini explanation using GEMINI_API_KEY (requires .[ai]).",
    )

    solve_cmd = sub.add_parser(
        "solve",
        help="Autonomously investigate a problem with live probes and Security Engineer oversight.",
    )
    solve_cmd.add_argument("message", help="Problem description to investigate and resolve.")
    solve_cmd.add_argument(
        "--mode",
        choices=("read_only", "assisted", "auto_safe"),
        default="auto_safe",
        help="Autonomy mode for RepairExecutor (default: auto_safe).",
    )
    solve_cmd.add_argument(
        "--use-gemini",
        action="store_true",
        help="Use Gemini to analyze live probe outputs and propose fixes.",
    )
    solve_cmd.add_argument("--no-persist", action="store_true", help="Do not store the prompt event.")

    win_cmd = sub.add_parser("collect-windows", help="Collect Windows inventory and event logs.")
    win_cmd.add_argument("--hours", type=int, default=24, help="Event log lookback hours.")
    win_cmd.add_argument("--max-events", type=int, default=25, help="Max events per log.")

    sub.add_parser("ui", help="Launch the optional PySide6 desktop dashboard.")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    settings = Settings.from_env()
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command is None:
        print(f"troubleshoot initialized (data_dir={settings.data_dir}, os={settings.os_type.value})")
        return 0

    if args.command == "ui":
        import importlib.util
        from pathlib import Path

        frontend_app = Path(__file__).resolve().parents[3] / "frontend" / "app.py"
        if not frontend_app.is_file():
            raise FileNotFoundError(f"Desktop frontend not found at {frontend_app}")
        spec = importlib.util.spec_from_file_location("troubleshoot_desktop", frontend_app)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Could not load desktop frontend from {frontend_app}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.launch_desktop(settings)

    with SQLiteEventLedger(settings.sqlite_path) as ledger:
        if args.command == "log":
            result = ConversationIngestionPipeline(ledger).ingest(args.message)
            print(f"Parsed {len(result.parsed)} event(s), inserted {result.inserted_count}.")
            for ev in result.parsed:
                print(f"  - [{ev.category}/{ev.os_type.value}] {ev.summary}")
            return 0

        if args.command == "timeline":
            events = ledger.query(
                category=args.category,
                search=args.search,
                limit=args.limit,
            )
            if not events:
                print("No events recorded.")
                return 0
            for ev in events:
                ts = (ev.occurred_at or ev.recorded_at).isoformat()
                print(f"{ts} [{ev.os_type.value}/{ev.category}/{ev.severity.value}] {ev.summary}")
            return 0

        if args.command == "diagnose":
            advisor = None
            if args.use_gemini:
                from troubleshoot.intelligence import GeminiAdvisor

                advisor = GeminiAdvisor(
                    api_key=settings.gemini_api_key,
                    model=settings.gemini_model,
                )
            report = DiagnosticEngine(ledger, advisor=advisor).diagnose_text(
                args.message,
                persist=not args.no_persist,
            )
            print(report.summary_text)
            if report.recommended_actions:
                print("Suggested read-only actions (require approval before execution):")
                for action in report.recommended_actions:
                    print(f"  - {action.title}: {' '.join(action.command)}")
            return 0

        if args.command == "solve":
            from troubleshoot.diagnostics import AutonomyMode
            from troubleshoot.intelligence import GeminiAdvisor, SystemEngineerAgent

            advisor = None
            if args.use_gemini:
                advisor = GeminiAdvisor(
                    api_key=settings.gemini_api_key,
                    model=settings.gemini_model,
                )
            agent = SystemEngineerAgent(
                ledger,
                os_type=settings.os_type,
                mode=AutonomyMode(args.mode),
                advisor=advisor,
            )
            report = agent.solve(args.message, persist=not args.no_persist)
            print(report.format_text())
            return 0

        if args.command == "collect-windows":
            collector = WindowsEventCollector(
                lookback_hours=args.hours,
                max_events=args.max_events,
            )
            events = list(collector.collect())
            inserted = ledger.append_many(events)
            print(f"Collected {len(events)} Windows event(s), inserted {inserted}.")
            return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
