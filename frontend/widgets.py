"""Reusable PySide6 widgets for the troubleshoot desktop interface."""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Qt  # type: ignore[import-not-found]
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen  # type: ignore[import-not-found]
from PySide6.QtWidgets import (  # type: ignore[import-not-found]
    QFrame,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from theme import PALETTE


def _transparent_label(text: str, *, object_name: str | None = None, wrap: bool = False) -> QLabel:
    label = QLabel(text)
    if object_name:
        label.setObjectName(object_name)
    label.setWordWrap(wrap)
    label.setStyleSheet("background: transparent;")
    return label


def create_chat_bubble(role: str, text: str) -> QFrame:
    """Create a styled chat bubble for either 'user' or 'assistant'."""
    frame = QFrame()
    frame.setObjectName("userBubble" if role == "user" else "assistantBubble")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(14, 10, 14, 10)
    layout.setSpacing(4)

    header = _transparent_label("YOU" if role == "user" else "SYSTEM ENGINEER")
    header.setStyleSheet(
        f"background: transparent; font-size: 10px; font-weight: 700; "
        f"letter-spacing: 0.6px; color: {PALETTE['accent_hover'] if role == 'assistant' else PALETTE['muted']};"
    )
    body = _transparent_label(text, wrap=True)
    body.setTextInteractionFlags(Qt.TextSelectableByMouse)
    layout.addWidget(header)
    layout.addWidget(body)
    return frame


def create_hypothesis_card(hypothesis: Any) -> QFrame:
    """Render an evidence-linked causal hypothesis card."""
    card = QFrame()
    card.setObjectName("hypothesisCard")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(14, 12, 14, 12)
    layout.setSpacing(6)

    top = QHBoxLayout()
    conf = float(hypothesis.confidence)
    badge = QLabel(f"{int(round(conf * 100))}% match")
    badge.setObjectName(
        "badgeSuccess" if conf >= 0.7 else "badgeWarning" if conf >= 0.45 else "badgeAccent"
    )
    cat = _transparent_label(hypothesis.cause_event.category.replace("_", " ").upper())
    cat.setStyleSheet(f"background: transparent; font-size: 10px; color: {PALETTE['muted']}; font-weight: 600;")
    top.addWidget(badge)
    top.addWidget(cat)
    top.addStretch()
    layout.addLayout(top)

    title = _transparent_label(hypothesis.cause_event.summary, wrap=True)
    title.setStyleSheet("background: transparent; font-weight: 600; font-size: 13px; color: #f3f4f8;")
    layout.addWidget(title)

    if hypothesis.shared_evidence:
        chips_row = QHBoxLayout()
        chips_row.setSpacing(6)
        for ev in hypothesis.shared_evidence[:5]:
            chip = QLabel(str(ev))
            chip.setObjectName("chip")
            chips_row.addWidget(chip)
        chips_row.addStretch()
        layout.addLayout(chips_row)

    rationale = _transparent_label(hypothesis.rationale, wrap=True)
    rationale.setStyleSheet(f"background: transparent; font-size: 12px; color: {PALETTE['muted']};")
    layout.addWidget(rationale)

    return card


def create_action_approval_card(
    action: Any,
    *,
    on_approve: Callable[[Any, QLabel, QPushButton, QPushButton], None],
    on_dismiss: Callable[[QFrame], None],
) -> QFrame:
    """Render an explicit approval card for a suggested read-only diagnostic action."""
    card = QFrame()
    card.setObjectName("actionCard")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(14, 12, 14, 12)
    layout.setSpacing(8)

    top = QHBoxLayout()
    risk = str(action.risk_level).lower()
    risk_badge = QLabel(f"{risk.upper()} RISK")
    risk_badge.setObjectName(
        "badgeSuccess" if risk == "low" else "badgeDanger" if risk == "high" else "badgeWarning"
    )
    title = _transparent_label(action.title, wrap=True)
    title.setStyleSheet("background: transparent; font-weight: 600; color: #f3f4f8;")
    top.addWidget(title, 1)
    top.addWidget(risk_badge)
    layout.addLayout(top)

    desc = _transparent_label(action.description, wrap=True)
    desc.setStyleSheet(f"background: transparent; font-size: 12px; color: {PALETTE['muted']};")
    layout.addWidget(desc)

    cmd_label = QLabel(" ".join(action.command))
    cmd_label.setObjectName("commandBox")
    cmd_label.setWordWrap(True)
    cmd_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
    layout.addWidget(cmd_label)

    output_label = _transparent_label("", wrap=True)
    output_label.setVisible(False)
    output_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
    layout.addWidget(output_label)

    btn_row = QHBoxLayout()
    approve_btn = QPushButton("Approve & Run")
    approve_btn.setObjectName("approveBtn")
    dismiss_btn = QPushButton("Dismiss")
    approve_btn.clicked.connect(lambda: on_approve(action, output_label, approve_btn, dismiss_btn))
    dismiss_btn.clicked.connect(lambda: on_dismiss(card))
    btn_row.addWidget(approve_btn)
    btn_row.addWidget(dismiss_btn)
    btn_row.addStretch()
    layout.addLayout(btn_row)

    return card


class CausalGraphCanvas(QGraphicsView):
    """Lightweight 2D graph view rendering cause -> incident links without requiring Neo4j."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self.setRenderHint(QPainter.Antialiasing)
        self.setDragMode(QGraphicsView.ScrollHandDrag)
        self.setStyleSheet(
            "background-color: #12151f; border: 1px solid #262b3d; border-radius: 12px;"
        )

    def render_links(
        self,
        nodes: dict[str, tuple[str, str]],
        edges: list[tuple[str, str, float]],
    ) -> None:
        """Render nodes {id: (label, category)} and directed edges [(src, dst, confidence)]."""
        self._scene.clear()
        if not nodes:
            empty = self._scene.addText("No causal links yet. Log a change and diagnose an incident to populate the graph.")
            empty.setDefaultTextColor(QColor(PALETTE["muted"]))
            return

        ids = list(nodes.keys())
        count = len(ids)
        radius = max(140.0, min(260.0, count * 34.0))
        positions: dict[str, tuple[float, float]] = {}

        for idx, node_id in enumerate(ids):
            angle = (2.0 * math.pi * idx) / max(count, 1) - (math.pi / 2.0)
            positions[node_id] = (math.cos(angle) * radius, math.sin(angle) * radius)

        # Draw edges first so nodes sit cleanly on top.
        for src, dst, conf in edges:
            if src not in positions or dst not in positions:
                continue
            x1, y1 = positions[src]
            x2, y2 = positions[dst]
            pen = QPen(QColor(PALETTE["accent"]))
            pen.setWidthF(1.4 + conf * 2.0)
            self._scene.addLine(x1, y1, x2, y2, pen)

            mid_x, mid_y = (x1 + x2) / 2.0, (y1 + y2) / 2.0
            label = self._scene.addText(f"{int(round(conf * 100))}%")
            label.setDefaultTextColor(QColor("#c7d2fe"))
            label.setFont(QFont("Segoe UI", 8, QFont.Bold))
            label.setPos(mid_x - 14, mid_y - 10)

        # Draw nodes.
        node_colors = {
            "crash": PALETTE["danger"],
            "error": PALETTE["danger"],
            "windows_event": PALETTE["warning"],
            "config_change": PALETTE["accent"],
            "installation": PALETTE["info"],
            "repair_action": PALETTE["success"],
        }
        w, h = 156.0, 52.0
        for node_id, (summary, category) in nodes.items():
            x, y = positions[node_id]
            color = QColor(node_colors.get(category, "#475569"))
            rect = self._scene.addRect(
                x - w / 2,
                y - h / 2,
                w,
                h,
                QPen(color, 1.8),
                QBrush(QColor("#1a1e2b")),
            )
            rect.setZValue(1)

            short = summary if len(summary) <= 28 else summary[:25] + "..."
            cat_text = self._scene.addText(category.replace("_", " ").upper())
            cat_text.setDefaultTextColor(color)
            cat_text.setFont(QFont("Segoe UI", 7, QFont.Bold))
            cat_text.setPos(x - w / 2 + 8, y - h / 2 + 4)
            cat_text.setZValue(2)

            title_text = self._scene.addText(short)
            title_text.setDefaultTextColor(QColor(PALETTE["text"]))
            title_text.setFont(QFont("Segoe UI", 8))
            title_text.setPos(x - w / 2 + 8, y - h / 2 + 20)
            title_text.setZValue(2)

        self.fitInView(self._scene.itemsBoundingRect().adjusted(-30, -30, 30, 30), Qt.KeepAspectRatio)
