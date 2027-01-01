"""Policy-gated repair execution with Security Engineer review and SQLite audit logging."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from uuid import uuid4

from troubleshoot.core.models import EventRecord, EventSeverity, EventSource, OSType
from troubleshoot.memory.sqlite_ledger import SQLiteEventLedger
from troubleshoot.security.engineer import (
    ActionReviewResult,
    SecurityEngineer,
    SecurityVerdict,
)

Approver = Callable[["RepairAction"], bool]
CommandRunner = Callable[[list[str]], tuple[int, str, str]]


class AutonomyMode(str, Enum):
    READ_ONLY = "read_only"   # Block all execution.
    ASSISTED = "assisted"     # Always require user approval for non-blocked actions.
    AUTO_SAFE = "auto_safe"   # System Engineer may run ALLOW_AUTO actions directly.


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
    rollback_command: list[str] | None = None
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
    security_review: ActionReviewResult | None = None
    blocked: bool = False
    auto_approved: bool = False


class RepairExecutor:
    """Runs proposed actions through SecurityEngineer and the active AutonomyMode."""

    def __init__(
        self,
        *,
        approver: Approver | None = None,
        runner: CommandRunner | None = None,
        ledger: SQLiteEventLedger | None = None,
        security_engineer: SecurityEngineer | None = None,
        mode: AutonomyMode = AutonomyMode.ASSISTED,
    ) -> None:
        self._approver = approver or _deny_by_default
        self._runner = runner or _default_command_runner
        self._ledger = ledger
        self._security = security_engineer or SecurityEngineer()
        self.mode = AutonomyMode(mode)

    def execute(self, action: RepairAction) -> RepairResult:
        # Step 1: Mandatory independent Security Engineer decision gate.
        review = self._security.review_action(
            action.command,
            reversible=action.reversible,
            description=action.description,
        )
        if review.verdict == SecurityVerdict.BLOCK:
            result = RepairResult(
                action=action,
                approved=False,
                executed=False,
                security_review=review,
                blocked=True,
            )
            self._record_outcome(result)
            return result

        # Step 2: Autonomy mode check.
        if self.mode == AutonomyMode.READ_ONLY:
            result = RepairResult(
                action=action,
                approved=False,
                executed=False,
                security_review=review,
            )
            self._record_outcome(result)
            return result

        auto_approved = False
        if self.mode == AutonomyMode.AUTO_SAFE and review.verdict == SecurityVerdict.ALLOW_AUTO:
            approved = True
            auto_approved = True
        else:
            approved = bool(self._approver(action))

        if not approved:
            result = RepairResult(
                action=action,
                approved=False,
                executed=False,
                security_review=review,
            )
            self._record_outcome(result)
            return result

        # Step 3: Execute approved command.
        try:
            code, stdout, stderr = self._runner(list(action.command))
            result = RepairResult(
                action=action,
                approved=True,
                executed=True,
                returncode=code,
                stdout=stdout,
                stderr=stderr,
                security_review=review,
                auto_approved=auto_approved,
            )
        except Exception as exc:  # pragma: no cover - defensive boundary
            result = RepairResult(
                action=action,
                approved=True,
                executed=True,
                error=str(exc),
                security_review=review,
                auto_approved=auto_approved,
            )

        self._record_outcome(result)
        return result

    def _record_outcome(self, result: RepairResult) -> None:
        if self._ledger is None:
            return

        action = result.action
        if result.blocked:
            status = "blocked"
            severity = EventSeverity.WARNING
        elif not result.approved:
            status = "denied"
            severity = EventSeverity.INFO
        elif result.error or (result.returncode not in (None, 0)):
            status = "failed"
            severity = EventSeverity.ERROR
        else:
            status = "succeeded"
            severity = EventSeverity.INFO

        review = result.security_review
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
                "rollback_command": action.rollback_command,
                "risk_level": action.risk_level,
                "reversible": action.reversible,
                "autonomy_mode": self.mode.value,
                "approved": result.approved,
                "auto_approved": result.auto_approved,
                "blocked": result.blocked,
                "executed": result.executed,
                "status": status,
                "security_verdict": review.verdict.value if review else None,
                "security_reasons": list(review.reasons) if review else [],
                "returncode": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "error": result.error,
            },
        )
        self._ledger.append(event)
