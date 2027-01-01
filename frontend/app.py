"""Polished dark-themed PySide6 desktop frontend for troubleshoot.

Run from the repository root:
    python frontend/app.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

# Ensure both frontend/ and backend/src/ are importable when launched directly.
_FRONTEND_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _FRONTEND_DIR.parent
_BACKEND_SRC = _REPO_ROOT / "backend" / "src"
for _p in (_FRONTEND_DIR, _BACKEND_SRC):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from troubleshoot.core import EventRecord, OSType, Settings, redact_event
from troubleshoot.diagnostics import AutonomyMode, DiagnosticEngine, RepairAction, RepairExecutor
from troubleshoot.ingestion import ConversationIngestionPipeline, WindowsEventCollector
from troubleshoot.intelligence import CausalReasoner, GeminiAdvisor, SystemEngineerAgent
from troubleshoot.memory import SQLiteEventLedger


def launch_desktop(settings: Settings | None = None) -> int:
    """Launch the PySide6 desktop application."""
    try:
        from PySide6.QtCore import Qt  # type: ignore[import-not-found]
        from PySide6.QtWidgets import (  # type: ignore[import-not-found]
            QAbstractItemView,
            QApplication,
            QCheckBox,
            QComboBox,
            QFrame,
            QHBoxLayout,
            QLabel,
            QLineEdit,
            QMainWindow,
            QMessageBox,
            QPlainTextEdit,
            QPushButton,
            QScrollArea,
            QSpinBox,
            QSplitter,
            QStackedWidget,
            QTableWidget,
            QTableWidgetItem,
            QTextEdit,
            QVBoxLayout,
            QWidget,
        )
    except ImportError as exc:
        raise RuntimeError("PySide6 is not installed. Install with: pip install PySide6") from exc

    from theme import DARK_STYLESHEET, PALETTE
    from widgets import (
        CausalGraphCanvas,
        create_action_approval_card,
        create_chat_bubble,
        create_hypothesis_card,
    )

    cfg = settings or Settings.from_env()
    ledger = SQLiteEventLedger(cfg.sqlite_path)
    pipeline = ConversationIngestionPipeline(ledger)
    reasoner = CausalReasoner(ledger)
    gemini_ready = bool(cfg.gemini_api_key)

    class MainWindow(QMainWindow):
        def __init__(self) -> None:
            super().__init__()
            self.setWindowTitle("troubleshoot — Personal AI System Engineer")
            self.resize(1240, 780)
            self.setMinimumSize(960, 620)

            self._active_filter = "all"
            self._timeline_events: list[EventRecord] = []
            self._nav_buttons: list[QPushButton] = []
            self._filter_buttons: dict[str, QPushButton] = {}

            root = QWidget()
            root_layout = QHBoxLayout(root)
            root_layout.setContentsMargins(0, 0, 0, 0)
            root_layout.setSpacing(0)

            root_layout.addWidget(self._build_sidebar())

            self.pages = QStackedWidget()
            self.pages.addWidget(self._build_diagnose_page())
            self.pages.addWidget(self._build_timeline_page())
            self.pages.addWidget(self._build_graph_page())
            self.pages.addWidget(self._build_collectors_page())
            root_layout.addWidget(self.pages, 1)

            self.setCentralWidget(root)
            self._switch_page(0)
            self._update_status_pill()
            self._refresh_timeline()
            self._refresh_graph()

        # ------------------------------------------------------------------
        # Sidebar
        # ------------------------------------------------------------------
        def _build_sidebar(self) -> QFrame:
            sidebar = QFrame()
            sidebar.setObjectName("sidebar")
            sidebar.setFixedWidth(228)
            layout = QVBoxLayout(sidebar)
            layout.setContentsMargins(16, 20, 16, 16)
            layout.setSpacing(6)

            brand = QLabel("troubleshoot")
            brand.setObjectName("brandTitle")
            subtitle = QLabel("Local-first system engineer")
            subtitle.setObjectName("brandSubtitle")
            layout.addWidget(brand)
            layout.addWidget(subtitle)
            layout.addSpacing(18)

            nav_items = [
                "Diagnose",
                "Timeline",
                "Causal Graph",
                "Collectors",
            ]
            for idx, label in enumerate(nav_items):
                btn = QPushButton(label)
                btn.setObjectName("navBtn")
                btn.setCursor(Qt.PointingHandCursor)
                btn.clicked.connect(lambda _checked=False, i=idx: self._switch_page(i))
                self._nav_buttons.append(btn)
                layout.addWidget(btn)

            layout.addStretch()

            self.status_pill = QLabel("")
            self.status_pill.setObjectName("statusPill")
            self.status_pill.setWordWrap(True)
            layout.addWidget(self.status_pill)
            return sidebar

        def _switch_page(self, index: int) -> None:
            self.pages.setCurrentIndex(index)
            for idx, btn in enumerate(self._nav_buttons):
                btn.setProperty("active", idx == index)
                btn.style().unpolish(btn)
                btn.style().polish(btn)
            if index == 1:
                self._refresh_timeline()
            elif index == 2:
                self._refresh_graph()

        def _update_status_pill(self) -> None:
            count = ledger.count()
            ai_state = "Gemini Ready" if gemini_ready else "Offline Mode"
            self.status_pill.setText(
                f"OS: {cfg.os_type.value.title()}\n"
                f"Events: {count}\n"
                f"AI: {ai_state}"
            )

        # ------------------------------------------------------------------
        # Page 1: Diagnose (Chat + Evidence & Actions split)
        # ------------------------------------------------------------------
        def _build_diagnose_page(self) -> QWidget:
            page = QWidget()
            layout = QVBoxLayout(page)
            layout.setContentsMargins(24, 20, 24, 20)
            layout.setSpacing(14)

            header = QHBoxLayout()
            title_col = QVBoxLayout()
            title_col.setSpacing(2)
            t = QLabel("Diagnose & Memory")
            t.setObjectName("pageTitle")
            sub = QLabel("Log system changes or describe an issue to correlate with past events.")
            sub.setObjectName("pageSubtitle")
            title_col.addWidget(t)
            title_col.addWidget(sub)
            header.addLayout(title_col)
            header.addStretch()

            self.mode_combo = QComboBox()
            self.mode_combo.addItem("Auto-Safe (runs read-only checks)", AutonomyMode.AUTO_SAFE)
            self.mode_combo.addItem("Assisted (ask every time)", AutonomyMode.ASSISTED)
            self.mode_combo.addItem("Read-Only (never execute)", AutonomyMode.READ_ONLY)
            self.mode_combo.setCurrentIndex(0)
            header.addWidget(self.mode_combo)
            header.addSpacing(10)

            self.gemini_toggle = QCheckBox("Use Gemini")
            self.gemini_toggle.setChecked(gemini_ready)
            self.gemini_toggle.setEnabled(gemini_ready)
            if not gemini_ready:
                self.gemini_toggle.setToolTip("Set GEMINI_API_KEY in .env to enable Gemini explanations.")
            header.addWidget(self.gemini_toggle)
            layout.addLayout(header)

            splitter = QSplitter(Qt.Horizontal)

            # Left: chat stream + composer
            chat_panel = QWidget()
            chat_layout = QVBoxLayout(chat_panel)
            chat_layout.setContentsMargins(0, 0, 12, 0)
            chat_layout.setSpacing(10)

            self.chat_scroll = QScrollArea()
            self.chat_scroll.setWidgetResizable(True)
            chat_container = QWidget()
            chat_container.setStyleSheet("background: transparent;")
            self.chat_list_layout = QVBoxLayout(chat_container)
            self.chat_list_layout.setContentsMargins(2, 2, 2, 2)
            self.chat_list_layout.setSpacing(10)
            self.chat_list_layout.addStretch()
            self.chat_scroll.setWidget(chat_container)
            chat_layout.addWidget(self.chat_scroll, 1)

            # Quick prompts across general PC troubleshooting domains
            prompts_row = QHBoxLayout()
            prompts_row.setSpacing(6)
            for label, text in (
                ("No internet / DNS", "My Wi-Fi is connected but websites won't load."),
                ("Slow PC / High CPU", "My computer is suddenly very slow and lagging."),
                ("Disk full", "My C drive is running out of disk space."),
                ("Audio issue", "No sound is coming from my speakers or headset."),
            ):
                chip = QPushButton(label)
                chip.setObjectName("quickPromptBtn")
                chip.setCursor(Qt.PointingHandCursor)
                chip.clicked.connect(lambda _c=False, txt=text: self.input_box.setText(txt))
                prompts_row.addWidget(chip)
            prompts_row.addStretch()
            chat_layout.addLayout(prompts_row)

            # Input composer
            composer = QHBoxLayout()
            composer.setSpacing(8)
            self.input_box = QLineEdit()
            self.input_box.setPlaceholderText("Describe a system change, install, or crash...")
            self.input_box.returnPressed.connect(self._on_diagnose)

            log_btn = QPushButton("Log Event")
            log_btn.setCursor(Qt.PointingHandCursor)
            log_btn.clicked.connect(self._on_log)

            diag_btn = QPushButton("Auto-Solve")
            diag_btn.setObjectName("primaryBtn")
            diag_btn.setCursor(Qt.PointingHandCursor)
            diag_btn.clicked.connect(self._on_diagnose)

            composer.addWidget(self.input_box, 1)
            composer.addWidget(log_btn)
            composer.addWidget(diag_btn)
            chat_layout.addLayout(composer)

            # Right: evidence & approval actions
            evidence_panel = QWidget()
            ev_layout = QVBoxLayout(evidence_panel)
            ev_layout.setContentsMargins(12, 0, 0, 0)
            ev_layout.setSpacing(10)

            ev_header = QLabel("EVIDENCE & SUGGESTED CHECKS")
            ev_header.setObjectName("sectionHeader")
            ev_layout.addWidget(ev_header)

            self.evidence_scroll = QScrollArea()
            self.evidence_scroll.setWidgetResizable(True)
            ev_container = QWidget()
            ev_container.setStyleSheet("background: transparent;")
            self.evidence_layout = QVBoxLayout(ev_container)
            self.evidence_layout.setContentsMargins(2, 2, 2, 2)
            self.evidence_layout.setSpacing(10)
            self._show_empty_evidence()
            self.evidence_scroll.setWidget(ev_container)
            ev_layout.addWidget(self.evidence_scroll, 1)

            splitter.addWidget(chat_panel)
            splitter.addWidget(evidence_panel)
            splitter.setSizes([600, 380])
            layout.addWidget(splitter, 1)

            self._append_chat(
                "assistant",
                "Ready. Log any system change you make (drivers, pagefile, dual-boot) or describe a problem. "
                "When something breaks later, I'll surface the matching history and safe checks you can approve.",
            )
            return page

        def _append_chat(self, role: str, text: str) -> None:
            bubble = create_chat_bubble(role, text)
            idx = max(self.chat_list_layout.count() - 1, 0)
            self.chat_list_layout.insertWidget(idx, bubble)
            QApplication.processEvents()
            sb = self.chat_scroll.verticalScrollBar()
            sb.setValue(sb.maximum())

        def _clear_evidence(self) -> None:
            while self.evidence_layout.count():
                item = self.evidence_layout.takeAt(0)
                w = item.widget()
                if w is not None:
                    w.deleteLater()

        def _show_empty_evidence(self) -> None:
            self._clear_evidence()
            hint = QLabel("Run a diagnosis to see matched historical events and approval-gated diagnostic checks.")
            hint.setWordWrap(True)
            hint.setStyleSheet(f"color: {PALETTE['muted']}; background: transparent; padding: 8px;")
            self.evidence_layout.addWidget(hint)
            self.evidence_layout.addStretch()

        def _on_log(self) -> None:
            text = self.input_box.text().strip()
            if not text:
                return
            self.input_box.clear()
            self._append_chat("user", text)
            result = pipeline.ingest(text)
            cats = ", ".join(sorted({e.category for e in result.parsed})) or "observation"
            self._append_chat(
                "assistant",
                f"Saved {result.inserted_count} new event(s) to your local ledger (categories: {cats}).",
            )
            self._update_status_pill()
            self._refresh_timeline()

        def _on_diagnose(self) -> None:
            text = self.input_box.text().strip()
            if not text:
                return
            self.input_box.clear()
            self._append_chat("user", text)

            advisor = None
            if self.gemini_toggle.isChecked() and gemini_ready:
                try:
                    advisor = GeminiAdvisor(
                        api_key=cfg.gemini_api_key,
                        model=cfg.gemini_model,
                    )
                except RuntimeError as exc:
                    self._append_chat("assistant", f"Gemini unavailable ({exc}). Using offline reasoning.")

            raw_mode = self.mode_combo.currentData()
            selected_mode = AutonomyMode(raw_mode) if raw_mode else AutonomyMode.AUTO_SAFE
            agent = SystemEngineerAgent(
                ledger,
                os_type=cfg.os_type,
                mode=selected_mode,
                advisor=advisor,
            )

            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                report = agent.solve(text)
            except Exception as exc:
                QApplication.restoreOverrideCursor()
                self._append_chat("assistant", f"Investigation error: {exc}")
                return
            QApplication.restoreOverrideCursor()

            # Summarize live probe steps and root-cause diagnosis in chat.
            chat_lines = [
                f"Domains: {', '.join(report.domains)} | Probes run: {sum(1 for f in report.findings if f.status in ('ok', 'error'))}",
            ]
            if report.diagnosis:
                chat_lines.append("")
                chat_lines.append(report.diagnosis)
            if report.executed_fixes:
                chat_lines.append("")
                chat_lines.append(
                    "Auto-executed safe action(s): "
                    + ", ".join(r.action.title for r in report.executed_fixes)
                )
            if report.blocked_actions:
                chat_lines.append("")
                chat_lines.append(
                    "Blocked by Security Engineer: "
                    + ", ".join(r.action.title for r in report.blocked_actions)
                )
            self._append_chat("assistant", "\n".join(chat_lines))

            self._clear_evidence()
            if report.findings:
                lbl = QLabel("LIVE PROBE FINDINGS")
                lbl.setObjectName("sectionHeader")
                self.evidence_layout.addWidget(lbl)
                for f in report.findings:
                    badge_color = (
                        PALETTE["success"]
                        if f.status == "ok"
                        else PALETTE["danger"]
                        if f.status in ("error", "blocked")
                        else PALETTE["muted"]
                    )
                    card = QFrame()
                    card.setObjectName("card")
                    cl = QVBoxLayout(card)
                    cl.setContentsMargins(12, 10, 12, 10)
                    cl.setSpacing(4)
                    head = QLabel(f"{f.action_title}  [{f.status.upper()}]")
                    head.setStyleSheet(f"background: transparent; font-weight: 600; color: {badge_color};")
                    head.setWordWrap(True)
                    body = QLabel(f.output[:260] if f.output else "(no output)")
                    body.setStyleSheet(f"background: transparent; font-size: 11px; color: {PALETTE['muted']};")
                    body.setWordWrap(True)
                    cl.addWidget(head)
                    cl.addWidget(body)
                    self.evidence_layout.addWidget(card)

            if report.hypotheses:
                h_lbl = QLabel("HISTORICAL HYPOTHESES")
                h_lbl.setObjectName("sectionHeader")
                h_lbl.setStyleSheet("padding-top: 8px; background: transparent;")
                self.evidence_layout.addWidget(h_lbl)
                for hyp in report.hypotheses:
                    self.evidence_layout.addWidget(create_hypothesis_card(hyp))

            if report.pending_approvals:
                lbl = QLabel("FIXES NEEDING APPROVAL")
                lbl.setObjectName("sectionHeader")
                lbl.setStyleSheet("padding-top: 8px; background: transparent;")
                self.evidence_layout.addWidget(lbl)
                for action in report.pending_approvals:
                    card = create_action_approval_card(
                        action,
                        on_approve=self._run_approved_action,
                        on_dismiss=lambda c: c.setParent(None),
                    )
                    self.evidence_layout.addWidget(card)

            self.evidence_layout.addStretch()
            self._update_status_pill()
            self._refresh_timeline()

        def _run_approved_action(
            self,
            action: RepairAction,
            output_label: QLabel,
            approve_btn: QPushButton,
            dismiss_btn: QPushButton,
        ) -> None:
            executor = RepairExecutor(approver=lambda _: True, ledger=ledger)
            QApplication.setOverrideCursor(Qt.WaitCursor)
            result = executor.execute(action)
            QApplication.restoreOverrideCursor()

            approve_btn.setEnabled(False)
            dismiss_btn.setEnabled(False)
            output_label.setVisible(True)
            if result.error:
                output_label.setStyleSheet(f"background: transparent; color: {PALETTE['danger']}; font-size: 11px;")
                output_label.setText(f"Error: {result.error}")
            elif result.returncode == 0:
                approve_btn.setText("Completed")
                output_label.setStyleSheet(f"background: transparent; color: {PALETTE['success']}; font-size: 11px;")
                text = result.stdout[:400] if result.stdout else "Command completed with no output."
                output_label.setText(text)
            else:
                output_label.setStyleSheet(f"background: transparent; color: {PALETTE['warning']}; font-size: 11px;")
                output_label.setText(f"Exit {result.returncode}: {result.stderr[:300]}")
            self._update_status_pill()

        # ------------------------------------------------------------------
        # Page 2: Timeline
        # ------------------------------------------------------------------
        def _build_timeline_page(self) -> QWidget:
            page = QWidget()
            layout = QVBoxLayout(page)
            layout.setContentsMargins(24, 20, 24, 20)
            layout.setSpacing(12)

            t = QLabel("Event Timeline")
            t.setObjectName("pageTitle")
            sub = QLabel("Search, filter, inspect, or delete events stored in your local SQLite ledger.")
            sub.setObjectName("pageSubtitle")
            layout.addWidget(t)
            layout.addWidget(sub)

            top = QHBoxLayout()
            self.search_box = QLineEdit()
            self.search_box.setPlaceholderText("Search summaries or provenance...")
            self.search_box.textChanged.connect(self._refresh_timeline)

            refresh_btn = QPushButton("Refresh")
            refresh_btn.clicked.connect(self._refresh_timeline)
            delete_btn = QPushButton("Delete Selected")
            delete_btn.setObjectName("dangerBtn")
            delete_btn.clicked.connect(self._on_delete_selected)

            top.addWidget(self.search_box, 1)
            top.addWidget(refresh_btn)
            top.addWidget(delete_btn)
            layout.addLayout(top)

            # Filter chips
            chips_row = QHBoxLayout()
            chips_row.setSpacing(6)
            for key, label in (
                ("all", "All"),
                ("windows", "Windows"),
                ("linux", "Linux"),
                ("config_change", "Config Changes"),
                ("crash", "Crashes"),
                ("repair_action", "Repairs"),
            ):
                btn = QPushButton(label)
                btn.setObjectName("filterChip")
                btn.setCursor(Qt.PointingHandCursor)
                btn.clicked.connect(lambda _c=False, k=key: self._set_filter(k))
                self._filter_buttons[key] = btn
                chips_row.addWidget(btn)
            chips_row.addStretch()
            layout.addLayout(chips_row)
            self._set_filter("all", refresh=False)

            splitter = QSplitter(Qt.Vertical)
            self.table = QTableWidget(0, 5)
            self.table.setHorizontalHeaderLabels(["Timestamp", "OS", "Category", "Severity", "Summary"])
            self.table.horizontalHeader().setStretchLastSection(True)
            self.table.setAlternatingRowColors(True)
            self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
            self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
            self.table.verticalHeader().setVisible(False)
            self.table.itemSelectionChanged.connect(self._on_timeline_select)
            splitter.addWidget(self.table)

            self.detail_view = QPlainTextEdit()
            self.detail_view.setReadOnly(True)
            self.detail_view.setPlaceholderText("Select an event above to inspect provenance and details...")
            self.detail_view.setMaximumHeight(170)
            splitter.addWidget(self.detail_view)
            layout.addWidget(splitter, 1)
            return page

        def _set_filter(self, key: str, *, refresh: bool = True) -> None:
            self._active_filter = key
            for k, btn in self._filter_buttons.items():
                btn.setProperty("active", k == key)
                btn.style().unpolish(btn)
                btn.style().polish(btn)
            if refresh:
                self._refresh_timeline()

        def _refresh_timeline(self) -> None:
            query = self.search_box.text().strip() or None
            kwargs: dict[str, Any] = {"search": query, "limit": 300}
            if self._active_filter == "windows":
                kwargs["os_type"] = OSType.WINDOWS
            elif self._active_filter == "linux":
                kwargs["os_type"] = OSType.LINUX
            elif self._active_filter in ("config_change", "crash", "repair_action"):
                kwargs["category"] = self._active_filter

            self._timeline_events = ledger.query(**kwargs)
            self.table.setRowCount(len(self._timeline_events))
            for row, ev in enumerate(self._timeline_events):
                ts = (ev.occurred_at or ev.recorded_at).strftime("%Y-%m-%d %H:%M")
                self.table.setItem(row, 0, QTableWidgetItem(ts))
                self.table.setItem(row, 1, QTableWidgetItem(ev.os_type.value))
                self.table.setItem(row, 2, QTableWidgetItem(ev.category))
                self.table.setItem(row, 3, QTableWidgetItem(ev.severity.value))
                self.table.setItem(row, 4, QTableWidgetItem(ev.summary))
            self.table.resizeColumnsToContents()
            self.table.horizontalHeader().setStretchLastSection(True)

        def _on_timeline_select(self) -> None:
            row = self.table.currentRow()
            if row < 0 or row >= len(self._timeline_events):
                self.detail_view.clear()
                return
            ev = self._timeline_events[row]
            safe = redact_event(ev)
            info = {
                "event_id": safe.event_id,
                "os_type": safe.os_type.value,
                "source": safe.source.value,
                "category": safe.category,
                "severity": safe.severity.value,
                "occurred_at": safe.occurred_at.isoformat() if safe.occurred_at else "unknown",
                "recorded_at": safe.recorded_at.isoformat(),
                "provenance": safe.provenance,
                "summary": safe.summary,
                "details": safe.details,
            }
            self.detail_view.setPlainText(json.dumps(info, indent=2))

        def _on_delete_selected(self) -> None:
            row = self.table.currentRow()
            if row < 0 or row >= len(self._timeline_events):
                return
            if ledger.delete(self._timeline_events[row].event_id):
                self._refresh_timeline()
                self._update_status_pill()
                self.detail_view.clear()

        # ------------------------------------------------------------------
        # Page 3: Causal Graph
        # ------------------------------------------------------------------
        def _build_graph_page(self) -> QWidget:
            page = QWidget()
            layout = QVBoxLayout(page)
            layout.setContentsMargins(24, 20, 24, 20)
            layout.setSpacing(12)

            header = QHBoxLayout()
            col = QVBoxLayout()
            t = QLabel("Causal Graph")
            t.setObjectName("pageTitle")
            sub = QLabel("Visualizes potential cause-to-incident relationships inferred from your local ledger.")
            sub.setObjectName("pageSubtitle")
            col.addWidget(t)
            col.addWidget(sub)
            header.addLayout(col)
            header.addStretch()

            refresh_btn = QPushButton("Rebuild View")
            refresh_btn.setObjectName("primaryBtn")
            refresh_btn.clicked.connect(self._refresh_graph)
            header.addWidget(refresh_btn)
            layout.addLayout(header)

            self.graph_canvas = CausalGraphCanvas()
            layout.addWidget(self.graph_canvas, 1)
            return page

        def _refresh_graph(self) -> None:
            events = ledger.query(limit=200)
            incidents = [ev for ev in events if ev.category in ("crash", "error", "windows_event")]
            nodes: dict[str, tuple[str, str]] = {}
            edges: list[tuple[str, str, float]] = []

            for inc in incidents[:15]:
                hyps = reasoner.hypothesize(inc, limit=3)
                for h in hyps:
                    if h.confidence < 0.35:
                        continue
                    nodes[h.cause_event.event_id] = (h.cause_event.summary, h.cause_event.category)
                    nodes[inc.event_id] = (inc.summary, inc.category)
                    edges.append((h.cause_event.event_id, inc.event_id, h.confidence))

            self.graph_canvas.render_links(nodes, edges)

        # ------------------------------------------------------------------
        # Page 4: Collectors & Privacy
        # ------------------------------------------------------------------
        def _build_collectors_page(self) -> QWidget:
            page = QWidget()
            layout = QVBoxLayout(page)
            layout.setContentsMargins(24, 20, 24, 20)
            layout.setSpacing(14)

            t = QLabel("Collectors & Memory")
            t.setObjectName("pageTitle")
            sub = QLabel("Collect Windows system snapshots and Event Logs into your local encrypted-at-rest folder.")
            sub.setObjectName("pageSubtitle")
            layout.addWidget(t)
            layout.addWidget(sub)

            card = QFrame()
            card.setObjectName("card")
            c_layout = QVBoxLayout(card)
            c_layout.setContentsMargins(18, 16, 18, 16)
            c_layout.setSpacing(12)

            c_title = QLabel("Windows Inventory & Event Log Collector")
            c_title.setStyleSheet("background: transparent; font-size: 15px; font-weight: 600; color: #f3f4f8;")
            c_layout.addWidget(c_title)

            controls = QHBoxLayout()
            controls.addWidget(QLabel("Lookback (hours):"))
            self.hours_spin = QSpinBox()
            self.hours_spin.setRange(1, 720)
            self.hours_spin.setValue(24)
            controls.addWidget(self.hours_spin)

            controls.addSpacing(12)
            controls.addWidget(QLabel("Max events / log:"))
            self.max_events_spin = QSpinBox()
            self.max_events_spin.setRange(5, 200)
            self.max_events_spin.setValue(25)
            controls.addWidget(self.max_events_spin)
            controls.addStretch()

            run_btn = QPushButton("Run Collection")
            run_btn.setObjectName("primaryBtn")
            run_btn.clicked.connect(self._on_collect_windows)
            controls.addWidget(run_btn)
            c_layout.addLayout(controls)

            self.collector_log = QTextEdit()
            self.collector_log.setReadOnly(True)
            self.collector_log.setPlaceholderText("Collection status will appear here...")
            self.collector_log.setMaximumHeight(220)
            c_layout.addWidget(self.collector_log)
            layout.addWidget(card)

            layout.addStretch()
            return page

        def _on_collect_windows(self) -> None:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                collector = WindowsEventCollector(
                    lookback_hours=self.hours_spin.value(),
                    max_events=self.max_events_spin.value(),
                )
                events = list(collector.collect())
                inserted = ledger.append_many(events)
                self.collector_log.append(
                    f"Collected {len(events)} Windows event(s); inserted {inserted} new record(s)."
                )
                self._update_status_pill()
                self._refresh_timeline()
            except Exception as exc:
                QMessageBox.warning(self, "Collection Error", str(exc))
            finally:
                QApplication.restoreOverrideCursor()

        def closeEvent(self, event: object) -> None:  # type: ignore[override]
            ledger.close()
            super().closeEvent(event)  # type: ignore[arg-type]

    app = QApplication([])
    app.setStyleSheet(DARK_STYLESHEET)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(launch_desktop())
