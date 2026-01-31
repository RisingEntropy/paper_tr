#!/usr/bin/env python3
"""
Paper Translator - Translate arXiv papers to different languages.

A PyQt6 application that:
1. Searches for papers on arXiv by title
2. Downloads the TeX source
3. Translates the content using GPT-compatible API
4. Compiles the translated document to PDF using XeLaTeX
"""

import sys
import signal
from pathlib import Path

# Add project root to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont

from ui.main_window import MainWindow


def main():
    # Enable high DPI scaling
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setApplicationName("Paper Translator")
    app.setOrganizationName("PaperTranslator")
    app.setOrganizationDomain("paper-translator.local")

    # Handle Ctrl+C gracefully
    signal.signal(signal.SIGINT, lambda *args: app.quit())
    # Timer to allow Python to process signals
    timer = QTimer()
    timer.timeout.connect(lambda: None)
    timer.start(100)

    # Set default font
    font = app.font()
    font.setPointSize(13)
    app.setFont(font)

    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
