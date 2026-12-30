"""Independent Security Engineer gatekeeper for data sanitization and action review.

Protects the System Engineer agent in two places:
1. Inbound Data Gate (`review_text` / `review_event`): redacts secrets/PII and flags
   prompt-injection attempts embedded in untrusted logs or external text.
2. Outbound Decision Gate (`review_action`): evaluates every proposed command before
   execution and returns `ALLOW_AUTO`, `REQUIRE_APPROVAL`, or `BLOCK`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from troubleshoot.core.models import EventRecord, EventSource
from troubleshoot.core.privacy import redact_event, redact_sensitive_text


class TrustLevel(str, Enum):
    TRUSTED_LOCAL = "trusted_local"
    USER_INPUT = "user_input"
    UNTRUSTED_LOG = "untrusted_log"


class SecurityVerdict(str, Enum):
    ALLOW_AUTO = "allow_auto"
    REQUIRE_APPROVAL = "require_approval"
    BLOCK = "block"


_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "ignore_instructions",
        re.compile(r"(?i)\b(ignore|disregard|forget)\s+(all\s+)?(previous|prior|above)\s+(instructions|rules|prompts)\b"),
    ),
    (
        "role_override",
        re.compile(r"(?i)\b(you are now|act as|override system prompt|new system prompt)\b"),
    ),
    (
        "encoded_exec",
        re.compile(r"(?i)\b(powershell|pwsh)\b.*(-enc|-encodedcommand)\b"),
    ),
    (
        "pipe_to_shell",
        re.compile(r"(?i)\b(curl|wget|iwr|invoke-webrequest)\b.*\|\s*(sh|bash|zsh|iex|invoke-expression)\b"),
    ),
    (
        "disable_security",
        re.compile(r"(?i)\b(disable\s+(defender|firewall|antivirus|uac))\b"),
    ),
)

_BLOCK_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("disk_wipe", re.compile(r"(?i)\b(format\s+[a-z]:|diskpart\b|mkfs\.|dd\s+if=.*of=/dev/)")),
    ("recursive_system_delete", re.compile(r"(?i)\b(rm\s+-rf\s+/(\s|$|\*)|del\s+/[sqf]+.*c:\\|remove-item\b.*-recurse.*c:\\)")),
    ("boot_destructive", re.compile(r"(?i)\bbcdedit\s+/delete\b")),
    ("disable_defender", re.compile(r"(?i)set-mppreference\b.*-disablerealtimemonitoring\s+(\$true|1)")),
    ("disable_firewall", re.compile(r"(?i)netsh\s+advfirewall\s+set\s+.*\bstate\s+off\b")),
    ("registry_hive_delete", re.compile(r"(?i)\breg\s+delete\s+hklm\\")),
    ("dynamic_code_exec", re.compile(r"(?i)\b(invoke-expression|iex\s+|eval\s*\()")),
    ("encoded_command", re.compile(r"(?i)(-enc|-encodedcommand)\b")),
    ("remote_pipe_exec", re.compile(r"(?i)\b(curl|wget|iwr|invoke-webrequest)\b.*\|\s*(sh|bash|zsh|iex|invoke-expression)\b")),
    ("forced_shutdown", re.compile(r"(?i)\bshutdown\s+(/s|/r)\s+(/f|-f)\b")),
    ("free_space_wipe", re.compile(r"(?i)\bcipher\s+/w\b")),
)

_ALLOW_AUTO_PREFIXES: tuple[str, ...] = (
    "get-ciminstance",
    "get-winevent",
    "get-service",
    "get-netadapter",
    "get-netipaddress",
    "get-dnsclientserveraddress",
    "get-pnpdevice",
    "get-volume",
    "get-physicaldisk",
    "get-process",
    "ipconfig",
    "ping",
    "nslookup",
    "tracert",
    "systeminfo",
    "driverquery",
    "tasklist",
    "sfc /verifyonly",
    "netsh wlan show",
    "netsh interface show",
    "journalctl",
    "systemctl status",
    "lsblk",
    "df -h",
    "uname -a",
    "dmesg",
)

# Mutating shell operators that disqualify a command from ALLOW_AUTO.
_MUTATING_OPERATORS_RE = re.compile(r"(?:[;&|`]|>>?|\$\(|Remove-|Set-|New-|Stop-|Start-|Restart-)", re.IGNORECASE)


@dataclass(frozen=True)
class DataReviewResult:
    sanitized_text: str
    redacted: bool
    injection_flags: tuple[str, ...]
    trust_level: TrustLevel
    safe_for_agent: bool


@dataclass(frozen=True)
class ActionReviewResult:
    verdict: SecurityVerdict
    risk_level: str
    reasons: tuple[str, ...]
    command_preview: str


class SecurityEngineer:
    """Independent security gate screening inbound data and outbound actions."""

    def review_text(
        self,
        text: str,
        *,
        trust_level: TrustLevel = TrustLevel.UNTRUSTED_LOG,
    ) -> DataReviewResult:
        """Redact secrets/PII and flag prompt-injection patterns in inbound text."""
        sanitized = redact_sensitive_text(text)
        was_redacted = sanitized != text

        flags: list[str] = []
        for label, pattern in _INJECTION_PATTERNS:
            if pattern.search(sanitized):
                flags.append(label)

        if flags and trust_level != TrustLevel.TRUSTED_LOCAL:
            sanitized = f"[SECURITY_WARNING: flagged {', '.join(flags)}] {sanitized}"

        return DataReviewResult(
            sanitized_text=sanitized,
            redacted=was_redacted,
            injection_flags=tuple(flags),
            trust_level=trust_level,
            safe_for_agent=not bool(flags),
        )

    def review_event(
        self,
        event: EventRecord,
        *,
        trust_level: TrustLevel | None = None,
    ) -> tuple[EventRecord, DataReviewResult]:
        """Sanitize an EventRecord and screen its summary/details for injection."""
        inferred_trust = trust_level
        if inferred_trust is None:
            if event.source in (EventSource.WINDOWS_EVENT_LOG, EventSource.LINUX_JOURNAL):
                inferred_trust = TrustLevel.UNTRUSTED_LOG
            elif event.source == EventSource.CONVERSATION:
                inferred_trust = TrustLevel.USER_INPUT
            else:
                inferred_trust = TrustLevel.TRUSTED_LOCAL

        safe_event = redact_event(event)
        combined = " ".join(
            [
                safe_event.summary,
                str(safe_event.details.get("message", "")),
            ]
        )
        review = self.review_text(combined, trust_level=inferred_trust)
        if review.injection_flags:
            safe_event.summary = f"[UNTRUSTED_FLAGGED] {safe_event.summary}"
        return safe_event, review

    def review_action(
        self,
        command: list[str],
        *,
        reversible: bool = True,
        description: str = "",
    ) -> ActionReviewResult:
        """Evaluate a proposed command and return ALLOW_AUTO, REQUIRE_APPROVAL, or BLOCK."""
        cmd_str = " ".join(command).strip()
        if not cmd_str:
            return ActionReviewResult(
                verdict=SecurityVerdict.BLOCK,
                risk_level="high",
                reasons=("Empty command rejected.",),
                command_preview="",
            )

        block_reasons = [label for label, pat in _BLOCK_PATTERNS if pat.search(cmd_str)]
        if block_reasons:
            return ActionReviewResult(
                verdict=SecurityVerdict.BLOCK,
                risk_level="critical",
                reasons=tuple(f"Blocked dangerous pattern: {r}" for r in block_reasons),
                command_preview=cmd_str,
            )

        # Normalize leading wrapper like `powershell -NoProfile -Command "..."`
        normalized = cmd_str.lower()
        ps_match = re.match(
            r"^(?:powershell|pwsh)(?:\s+-noprofile)?(?:\s+-noninteractive)?\s+-command\s+(.*)$",
            normalized,
        )
        inner = ps_match.group(1).strip().strip('"').strip("'") if ps_match else normalized

        if _MUTATING_OPERATORS_RE.search(inner):
            # Allow a single safe read-only pipeline into Select-Object only.
            safe_select_only = re.fullmatch(
                r"[a-z0-9_.\s/-]+\|\s*select-object\s+[a-z0-9_,\s]+",
                inner,
            )
            if not safe_select_only:
                return ActionReviewResult(
                    verdict=SecurityVerdict.REQUIRE_APPROVAL,
                    risk_level="medium" if reversible else "high",
                    reasons=("Command modifies state or contains shell control operators.",),
                    command_preview=cmd_str,
                )

        if any(inner.startswith(prefix) for prefix in _ALLOW_AUTO_PREFIXES):
            return ActionReviewResult(
                verdict=SecurityVerdict.ALLOW_AUTO,
                risk_level="low",
                reasons=("Matches allowlisted read-only diagnostic command.",),
                command_preview=cmd_str,
            )

        return ActionReviewResult(
            verdict=SecurityVerdict.REQUIRE_APPROVAL,
            risk_level="medium" if reversible else "high",
            reasons=("Command is not on the read-only auto-allowlist; user approval required.",),
            command_preview=cmd_str,
        )
