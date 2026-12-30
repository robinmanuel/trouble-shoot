"""Modern dark-slate QSS theme for the troubleshoot desktop application."""

PALETTE = {
    "bg": "#0f1117",
    "surface": "#161922",
    "surface_alt": "#1d212e",
    "border": "#2a2f42",
    "text": "#e6e8f0",
    "muted": "#8b92a8",
    "accent": "#6366f1",
    "accent_hover": "#818cf8",
    "success": "#22c55e",
    "warning": "#f59e0b",
    "danger": "#ef4444",
    "info": "#38bdf8",
}

DARK_STYLESHEET = """
QWidget {
    background-color: #0f1117;
    color: #e6e8f0;
    font-family: "Segoe UI", "Inter", system-ui, sans-serif;
    font-size: 13px;
}

QMainWindow {
    background-color: #0f1117;
}

/* Sidebar */
#sidebar {
    background-color: #13161f;
    border-right: 1px solid #242938;
}

#brandTitle {
    color: #f3f4f8;
    font-size: 17px;
    font-weight: 700;
    background: transparent;
}

#brandSubtitle {
    color: #8b92a8;
    font-size: 11px;
    background: transparent;
}

#statusPill {
    background-color: #1b2030;
    border: 1px solid #2a2f42;
    border-radius: 10px;
    padding: 6px 10px;
    color: #b4bcd0;
    font-size: 11px;
}

QPushButton#navBtn {
    text-align: left;
    padding: 10px 14px;
    border-radius: 8px;
    border: 1px solid transparent;
    background-color: transparent;
    color: #a4abc0;
    font-size: 13px;
    font-weight: 500;
}

QPushButton#navBtn:hover {
    background-color: #1b2030;
    color: #e6e8f0;
}

QPushButton#navBtn[active="true"] {
    background-color: rgba(99, 102, 241, 0.16);
    border: 1px solid rgba(99, 102, 241, 0.45);
    color: #c7d2fe;
    font-weight: 600;
}

/* Headings */
#pageTitle {
    font-size: 20px;
    font-weight: 700;
    color: #f3f4f8;
    background: transparent;
}

#pageSubtitle {
    font-size: 12px;
    color: #8b92a8;
    background: transparent;
}

#sectionHeader {
    font-size: 12px;
    font-weight: 700;
    color: #9ba3b8;
    letter-spacing: 0.5px;
    background: transparent;
}

/* Cards */
#card, #hypothesisCard, #actionCard {
    background-color: #161922;
    border: 1px solid #262b3d;
    border-radius: 12px;
}

#userBubble {
    background-color: #252b45;
    border: 1px solid #394169;
    border-radius: 12px;
}

#assistantBubble {
    background-color: #161922;
    border: 1px solid #262b3d;
    border-radius: 12px;
}

/* Badges */
#badgeAccent {
    background-color: rgba(99, 102, 241, 0.2);
    color: #c7d2fe;
    border: 1px solid rgba(99, 102, 241, 0.4);
    border-radius: 8px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 600;
}

#badgeSuccess {
    background-color: rgba(34, 197, 94, 0.16);
    color: #86efac;
    border: 1px solid rgba(34, 197, 94, 0.35);
    border-radius: 8px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 600;
}

#badgeWarning {
    background-color: rgba(245, 158, 11, 0.16);
    color: #fcd34d;
    border: 1px solid rgba(245, 158, 11, 0.35);
    border-radius: 8px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 600;
}

#badgeDanger {
    background-color: rgba(239, 68, 68, 0.16);
    color: #fca5a5;
    border: 1px solid rgba(239, 68, 68, 0.35);
    border-radius: 8px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 600;
}

#chip {
    background-color: #1e2333;
    color: #b4bcd0;
    border: 1px solid #2e344b;
    border-radius: 8px;
    padding: 2px 8px;
    font-size: 11px;
}

/* Buttons */
QPushButton {
    background-color: #1e2333;
    border: 1px solid #2e344b;
    border-radius: 8px;
    padding: 7px 14px;
    color: #e6e8f0;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #272d40;
    border-color: #3d4563;
}

QPushButton:pressed {
    background-color: #191d2a;
}

QPushButton:disabled {
    color: #5b6278;
    background-color: #151821;
    border-color: #222634;
}

QPushButton#primaryBtn {
    background-color: #6366f1;
    border: 1px solid #6366f1;
    color: #ffffff;
    font-weight: 600;
}

QPushButton#primaryBtn:hover {
    background-color: #7477f5;
    border-color: #818cf8;
}

QPushButton#approveBtn {
    background-color: rgba(34, 197, 94, 0.18);
    border: 1px solid rgba(34, 197, 94, 0.45);
    color: #86efac;
    font-weight: 600;
}

QPushButton#approveBtn:hover {
    background-color: rgba(34, 197, 94, 0.3);
}

QPushButton#dangerBtn {
    background-color: rgba(239, 68, 68, 0.14);
    border: 1px solid rgba(239, 68, 68, 0.38);
    color: #fca5a5;
}

QPushButton#dangerBtn:hover {
    background-color: rgba(239, 68, 68, 0.25);
}

QPushButton#filterChip {
    border-radius: 14px;
    padding: 5px 12px;
    font-size: 12px;
    background-color: #161922;
    border: 1px solid #262b3d;
    color: #9ba3b8;
}

QPushButton#filterChip:hover {
    color: #e6e8f0;
    border-color: #3d4563;
}

QPushButton#filterChip[active="true"] {
    background-color: #6366f1;
    border-color: #6366f1;
    color: #ffffff;
    font-weight: 600;
}

QPushButton#quickPromptBtn {
    border-radius: 12px;
    padding: 4px 10px;
    font-size: 11px;
    background-color: #181c28;
    border: 1px solid #282e42;
    color: #9ea6bc;
}

QPushButton#quickPromptBtn:hover {
    border-color: #6366f1;
    color: #c7d2fe;
}

/* Inputs */
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox {
    background-color: #13161f;
    border: 1px solid #2a2f42;
    border-radius: 8px;
    padding: 8px 10px;
    color: #e6e8f0;
    selection-background-color: #6366f1;
}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus {
    border: 1px solid #6366f1;
}

#commandBox {
    background-color: #0d0f14;
    border: 1px solid #232838;
    border-radius: 6px;
    padding: 6px 8px;
    font-family: "Cascadia Code", "Consolas", monospace;
    font-size: 11px;
    color: #a5f3fc;
}

/* Checkbox */
QCheckBox {
    color: #b4bcd0;
    spacing: 8px;
    background: transparent;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #394160;
    background-color: #13161f;
}

QCheckBox::indicator:checked {
    background-color: #6366f1;
    border-color: #6366f1;
}

/* Table */
QTableWidget {
    background-color: #161922;
    border: 1px solid #262b3d;
    border-radius: 10px;
    gridline-color: #202536;
    alternate-background-color: #191d28;
    selection-background-color: rgba(99, 102, 241, 0.25);
    selection-color: #ffffff;
}

QHeaderView::section {
    background-color: #1b2030;
    color: #9ba3b8;
    padding: 8px 10px;
    border: none;
    border-bottom: 1px solid #262b3d;
    font-weight: 600;
    font-size: 11px;
    text-transform: uppercase;
}

QTableWidget::item {
    padding: 6px 10px;
    border: none;
}

/* Scrollbars */
QScrollArea {
    border: none;
    background: transparent;
}

QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 2px;
}

QScrollBar::handle:vertical {
    background: #2e344b;
    border-radius: 4px;
    min-height: 24px;
}

QScrollBar::handle:vertical:hover {
    background: #434b6b;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QSplitter::handle {
    background-color: #202536;
    width: 1px;
}
"""
