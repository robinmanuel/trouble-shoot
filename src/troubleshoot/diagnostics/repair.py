"""Approval-based repair action execution with SQLite audit logging."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from uuid import uuid4

from troubleshoot.core.models import EventRecord, EventSeverity, EventSource, OSType
from troubleshoot.memory.sqlite_ledger import SQLiteEventLedger

Approver = Callable[["RepairAction"], bool]
CommandRunner = Callable[[list[str]], tuple[int, str, str]]


def _deny_by_default(_: RepairAction) -> bool:
    """Fail-closed default approver ensuring no action runs without explicit authorization."""
    return False


def _default_command_runner(command: list[str]) -> tuple[int, str, str]:
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    return result.returncode, result.stdout.strip(), result.stderr.strip()


@dataclass(frozen=True)
class RepairAction:
    title: str
    command: list[str]
    description: str
    risk_level: str = "medium"
    reversible: bool = True
    os_type: OSType = OSType.WINDOWS
    action_id: str = field(default_factory=lambda: uuid4().hex)


@dataclass(frozen=True)
class RepairResult:
    action: RepairAction
    approved: bool
    executed: bool
    returncode: int | None = None
    stdout: str = ""
    stderr: str = ""
    error: str | None = None


class RepairExecutor:
    """Executes repair actions only after explicit approval and records audit events."""

    def __init__(
        self,
        *,
        approver: Approver | None = None,
        runner: CommandRunner | None = None,
        ledger: SQLiteEventLedger | None = None,
    ) -> None:
        self._approver = approver or _deny_by_default
        self._runner = runner or _default_command_runner
        self._ledger = ledger

    def execute(self, action: RepairAction) -> RepairResult:
        approved = bool(self._approver(action))
        if not approved:
            result = RepairResult(action=action, approved=False, executed=False)
            self._record_outcome(result)
            return result

        try:
            code, stdout, stderr = self._runner(list(action.command))
            result = RepairResult(
                action=action,
                approved=True,
                executed=True,
                returncode=code,
                stdout=stdout,
                stderr=stderr,
            )
        except Exception as exc:  # pragma: no cover - defensive boundary
            result = RepairResult(
                action=action,
                approved=True,
                executed=True,
                error=str(exc),
            )

        self._record_outcome(result)
        return result

    def _record_outcome(self, result: RepairResult) -> None:
        if self._ledger is None:
            return

        action = result.action
        if not result.approved:
            status = "denied"
            severity = EventSeverity.INFO
        elif result.error or (result.returncode not in (None, 0)):
            status = "failed"
            severity = EventSeverity.ERROR
        else:
            status = "succeeded"
            severity = EventSeverity.INFO

        event = EventRecord(
            summary=f"Repair action {status}: {action.title}",
            category="repair_action",
            source=EventSource.REPAIR_ACTION,
            os_type=action.os_type,
            severity=severity,
            provenance=f"repair:{action.action_id}",
            details={
                "action_id": action.action_id,
                "command": action.command,
                "risk_level": action.risk_level,
                "reversible": action.reversible,
                "approved": result.approved,
                "executed": result.executed,
                "status": status,
                "returncode": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "error": result.error,
            },
        )
        self._ledger.append(event)
