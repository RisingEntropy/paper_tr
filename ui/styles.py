"""QSS Styles for Paper Translator UI."""

MAIN_STYLE = """
/* Global styling */
QWidget {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    font-size: 14px;
}

QMainWindow {
    background-color: #f5f5f7;
}

/* Buttons */
QPushButton {
    background-color: #007AFF;
    color: white;
    border: none;
    border-radius: 6px;
    padding: 8px 16px;
    font-weight: 500;
    min-height: 32px;
}

QPushButton:hover {
    background-color: #0056CC;
}

QPushButton:pressed {
    background-color: #004499;
}

QPushButton:disabled {
    background-color: #C7C7CC;
}

QPushButton#secondaryButton {
    background-color: #E5E5EA;
    color: #1C1C1E;
}

QPushButton#secondaryButton:hover {
    background-color: #D1D1D6;
}

QPushButton#dangerButton {
    background-color: #FF3B30;
}

QPushButton#dangerButton:hover {
    background-color: #CC2F26;
}

/* Input fields */
QLineEdit, QTextEdit, QPlainTextEdit {
    background-color: white;
    border: 1px solid #D1D1D6;
    border-radius: 6px;
    padding: 8px;
    selection-background-color: #007AFF;
}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {
    border-color: #007AFF;
}

QLineEdit:disabled {
    background-color: #F2F2F7;
}

/* Combo box */
QComboBox {
    background-color: white;
    border: 1px solid #D1D1D6;
    border-radius: 6px;
    padding: 8px;
    min-height: 32px;
}

QComboBox:hover {
    border-color: #007AFF;
}

QComboBox::drop-down {
    border: none;
    width: 30px;
}

QComboBox::down-arrow {
    image: none;
    border-left: 5px solid transparent;
    border-right: 5px solid transparent;
    border-top: 6px solid #8E8E93;
    margin-right: 10px;
}

QComboBox QAbstractItemView {
    background-color: white;
    border: 1px solid #D1D1D6;
    border-radius: 6px;
    selection-background-color: #007AFF;
}

/* List widget */
QListWidget {
    background-color: white;
    border: 1px solid #D1D1D6;
    border-radius: 8px;
    padding: 4px;
}

QListWidget::item {
    padding: 12px;
    border-radius: 6px;
    margin: 2px 0;
}

QListWidget::item:selected {
    background-color: #007AFF;
    color: white;
}

QListWidget::item:hover:!selected {
    background-color: #F2F2F7;
}

/* Progress bar */
QProgressBar {
    border: none;
    border-radius: 4px;
    background-color: #E5E5EA;
    height: 8px;
    text-align: center;
}

QProgressBar::chunk {
    background-color: #007AFF;
    border-radius: 4px;
}

/* Labels */
QLabel {
    color: #1C1C1E;
}

QLabel#titleLabel {
    font-size: 24px;
    font-weight: 600;
    color: #1C1C1E;
}

QLabel#subtitleLabel {
    font-size: 14px;
    color: #8E8E93;
}

QLabel#sectionLabel {
    font-size: 13px;
    font-weight: 600;
    color: #8E8E93;
    text-transform: uppercase;
    letter-spacing: 0.5px;
}

/* Group box */
QGroupBox {
    background-color: white;
    border: 1px solid #E5E5EA;
    border-radius: 10px;
    margin-top: 16px;
    padding: 16px;
    font-weight: 600;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 16px;
    padding: 0 8px;
    color: #1C1C1E;
}

/* Scroll area */
QScrollArea {
    border: none;
    background-color: transparent;
}

QScrollBar:vertical {
    background-color: #F5F5F7;
    width: 8px;
    border-radius: 4px;
}

QScrollBar::handle:vertical {
    background-color: #C7C7CC;
    border-radius: 4px;
    min-height: 40px;
}

QScrollBar::handle:vertical:hover {
    background-color: #8E8E93;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}

/* Tab widget */
QTabWidget::pane {
    border: 1px solid #E5E5EA;
    border-radius: 8px;
    background-color: white;
}

QTabBar::tab {
    background-color: #E5E5EA;
    border: none;
    padding: 10px 20px;
    margin-right: 2px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
}

QTabBar::tab:selected {
    background-color: white;
}

QTabBar::tab:hover:!selected {
    background-color: #D1D1D6;
}

/* Dialog */
QDialog {
    background-color: #F5F5F7;
}

/* Message box */
QMessageBox {
    background-color: #F5F5F7;
}

QMessageBox QPushButton {
    min-width: 80px;
}

/* Tooltips */
QToolTip {
    background-color: #1C1C1E;
    color: white;
    border: none;
    border-radius: 4px;
    padding: 6px 10px;
}

/* Status bar */
QStatusBar {
    background-color: #E5E5EA;
    color: #8E8E93;
}

/* Splitter */
QSplitter::handle {
    background-color: #E5E5EA;
}

QSplitter::handle:horizontal {
    width: 1px;
}

QSplitter::handle:vertical {
    height: 1px;
}
"""

CARD_STYLE = """
QFrame#card {
    background-color: white;
    border: 1px solid #E5E5EA;
    border-radius: 12px;
    padding: 16px;
}

QFrame#card:hover {
    border-color: #007AFF;
}
"""

PAPER_ITEM_STYLE = """
QWidget#paperItem {
    background-color: white;
    border-radius: 8px;
    padding: 12px;
}

QWidget#paperItem:hover {
    background-color: #F2F2F7;
}
"""
