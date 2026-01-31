"""Main window for Paper Translator."""

import shutil
import sys
from pathlib import Path
from typing import Optional, List

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QListWidget, QListWidgetItem,
    QProgressBar, QTextEdit, QStackedWidget, QFrame,
    QMessageBox, QFileDialog, QSplitter, QComboBox,
    QApplication, QScrollArea, QInputDialog
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QSize
from PyQt6.QtGui import QFont, QAction

from ui.styles import MAIN_STYLE
from ui.settings_dialog import SettingsDialog
from utils.config import config_manager, AppConfig
from core.arxiv_fetcher import ArxivFetcher, PaperInfo
from core.tex_parser import TexParser, TexChunk
from core.translator import Translator
from core.compiler import LatexCompiler
from core.cache import translation_cache


class SearchWorker(QThread):
    """Worker thread for arXiv search."""
    finished = pyqtSignal(list)
    error = pyqtSignal(str)

    def __init__(self, query: str):
        super().__init__()
        self.query = query
        self.fetcher = ArxivFetcher()

    def run(self):
        try:
            results = self.fetcher.search(self.query)
            self.finished.emit(results)
        except Exception as e:
            self.error.emit(str(e))


class DownloadWorker(QThread):
    """Worker thread for downloading paper source."""
    finished = pyqtSignal(object)  # Path or None
    progress = pyqtSignal(int, int)
    error = pyqtSignal(str)

    def __init__(self, paper: PaperInfo, output_dir: Path):
        super().__init__()
        self.paper = paper
        self.output_dir = output_dir
        self.fetcher = ArxivFetcher()

    def run(self):
        try:
            result = self.fetcher.download_source(
                self.paper,
                self.output_dir,
                lambda downloaded, total: self.progress.emit(downloaded, total)
            )
            self.finished.emit(result)
        except Exception as e:
            self.error.emit(str(e))


class TranslationWorker(QThread):
    """Worker thread for multi-file parallel translation."""
    progress = pyqtSignal(int, int, str)  # current, total, message
    file_done = pyqtSignal(str, dict)  # filepath, translations dict
    finished = pyqtSignal(bool, str)  # success, message
    error = pyqtSignal(str)

    def __init__(
        self,
        tex_files: dict,  # {filepath: {'content': str, 'chunks': list}}
        config: AppConfig
    ):
        super().__init__()
        self.tex_files = tex_files
        self.config = config
        self.all_translations = {}  # {filepath: {chunk_idx: translated_text}}
        self._cancelled = False
        self._error_message = None
        self._lock = None  # Will be initialized in run()

    def cancel(self):
        self._cancelled = True

    def _translate_chunk(self, work_item: tuple) -> tuple:
        """Translate a single chunk. Returns (filepath, chunk_idx, result)."""
        import threading
        filepath, chunk_idx, chunk = work_item

        if self._cancelled:
            return (filepath, chunk_idx, None)

        # Each thread needs its own Translator instance
        translator = Translator(self.config.api)
        result = translator.translate(
            chunk.content,
            self.config.target_language
        )

        return (filepath, chunk_idx, result)

    def run(self):
        from concurrent.futures import ThreadPoolExecutor, as_completed
        import threading

        try:
            self._lock = threading.Lock()

            # Count total translatable chunks across all files
            total_chunks = 0
            work_list = []  # [(filepath, chunk_idx, chunk), ...]

            for filepath, data in self.tex_files.items():
                for idx, chunk in enumerate(data['chunks']):
                    if chunk.chunk_type != 'protected':
                        work_list.append((filepath, idx, chunk))
                        total_chunks += 1
                self.all_translations[filepath] = {}

            if total_chunks == 0:
                self.finished.emit(True, "No translatable content found")
                return

            completed = 0
            num_threads = self.config.parallel_threads

            self.progress.emit(0, total_chunks, f"Starting parallel translation with {num_threads} threads...")

            with ThreadPoolExecutor(max_workers=num_threads) as executor:
                # Submit all tasks
                future_to_work = {
                    executor.submit(self._translate_chunk, work): work
                    for work in work_list
                }

                # Process completed tasks
                for future in as_completed(future_to_work):
                    if self._cancelled:
                        executor.shutdown(wait=False, cancel_futures=True)
                        self.finished.emit(False, "Translation cancelled")
                        return

                    filepath, chunk_idx, result = future.result()

                    if result is None:
                        # Cancelled
                        continue

                    if not result.success:
                        self._cancelled = True
                        executor.shutdown(wait=False, cancel_futures=True)
                        self.error.emit(f"Translation failed: {result.error_message}")
                        return

                    with self._lock:
                        self.all_translations[filepath][chunk_idx] = result.translated_text
                        completed += 1

                    filename = Path(filepath).name
                    self.progress.emit(
                        completed,
                        total_chunks,
                        f"[{filename}] Completed {completed}/{total_chunks} ({num_threads} threads)"
                    )

            # Emit file_done for each file
            for filepath, translations in self.all_translations.items():
                self.file_done.emit(filepath, translations)

            self.finished.emit(True, f"Translation completed ({num_threads} parallel threads)")

        except Exception as e:
            self.error.emit(str(e))

    def get_translations(self) -> dict:
        return self.all_translations


class CompileWorker(QThread):
    """Worker thread for LaTeX compilation."""
    progress = pyqtSignal(str)
    finished = pyqtSignal(bool, object, str)  # success, pdf_path, message

    def __init__(self, tex_file: Path, output_dir: Path):
        super().__init__()
        self.tex_file = tex_file
        self.output_dir = output_dir
        self.compiler = LatexCompiler()

    def _process_auxiliary_files(self):
        """Process .sty and .cls files to remove incompatible packages."""
        work_dir = self.tex_file.parent
        for pattern in ['*.sty', '*.cls']:
            for aux_file in work_dir.glob(pattern):
                try:
                    content = aux_file.read_text(encoding='utf-8', errors='replace')
                    new_content = self.compiler.remove_incompatible_packages(content)
                    if new_content != content:
                        aux_file.write_text(new_content, encoding='utf-8')
                        self.progress.emit(f"Patched: {aux_file.name}")
                except Exception:
                    pass

    def run(self):
        try:
            available, error_msg = self.compiler.is_available()
            if not available:
                self.finished.emit(False, None, error_msg)
                return

            # Process auxiliary files before compilation
            self._process_auxiliary_files()

            result = self.compiler.compile(
                self.tex_file,
                self.output_dir,
                lambda msg: self.progress.emit(msg)
            )

            self.finished.emit(result.success, result.pdf_path, result.error_message)

        except Exception as e:
            self.finished.emit(False, None, str(e))


class PaperItemWidget(QWidget):
    """Widget for displaying a paper in the list."""

    def __init__(self, paper: PaperInfo, parent=None):
        super().__init__(parent)
        self.paper = paper
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(4)

        # Title with horizontal scroll for long titles
        title_label = QLabel(self.paper.title)
        title_label.setWordWrap(False)  # Disable word wrap for scrolling
        title_font = title_label.font()
        title_font.setWeight(QFont.Weight.DemiBold)
        title_label.setFont(title_font)

        # Create horizontal scroll area for title
        title_scroll = QScrollArea()
        title_scroll.setWidget(title_label)
        title_scroll.setWidgetResizable(False)
        title_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        title_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        title_scroll.setFrameShape(QFrame.Shape.NoFrame)
        title_scroll.setFixedHeight(28)  # Fixed height for single line
        title_scroll.setStyleSheet("""
            QScrollArea { background: transparent; }
            QScrollArea > QWidget > QWidget { background: transparent; }
            QScrollBar:horizontal { height: 6px; }
        """)
        title_scroll.viewport().setStyleSheet("background: transparent;")
        title_label.setStyleSheet("background: transparent;")
        layout.addWidget(title_scroll)

        # Authors
        authors = ", ".join(self.paper.authors[:3])
        if len(self.paper.authors) > 3:
            authors += f" et al. ({len(self.paper.authors)} authors)"
        authors_label = QLabel(authors)
        authors_label.setStyleSheet("color: #666;")
        layout.addWidget(authors_label)

        # Meta info
        meta_label = QLabel(f"arXiv:{self.paper.arxiv_id} • {self.paper.published}")
        meta_label.setStyleSheet("color: #999; font-size: 12px;")
        layout.addWidget(meta_label)


class MainWindow(QMainWindow):
    """Main application window."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Paper Translator")
        self.setMinimumSize(1000, 700)

        self.config = config_manager.load()
        self.current_paper: Optional[PaperInfo] = None
        self.source_dir: Optional[Path] = None
        self.translated_dir: Optional[Path] = None  # Directory for translated files
        self.main_tex_file: Optional[Path] = None
        # Multi-file support: {filepath: {'content': str, 'chunks': list}}
        self.tex_files: dict = {}
        self.translations: dict = {}  # {filepath: {chunk_idx: translated_text}}

        self._setup_menu()
        self._setup_ui()
        self.setStyleSheet(MAIN_STYLE)

    def _setup_menu(self):
        menubar = self.menuBar()

        # File menu
        file_menu = menubar.addMenu("File")

        settings_action = QAction("Settings...", self)
        settings_action.setShortcut("Ctrl+,")
        settings_action.triggered.connect(self._show_settings)
        file_menu.addAction(settings_action)

        file_menu.addSeparator()

        quit_action = QAction("Quit", self)
        quit_action.setShortcut("Ctrl+Q")
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

    def _setup_ui(self):
        central = QWidget()
        self.setCentralWidget(central)

        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Left panel - Search and paper list
        left_panel = QWidget()
        left_panel.setMaximumWidth(400)
        left_panel.setMinimumWidth(300)
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(16, 16, 16, 16)
        left_layout.setSpacing(12)

        # Title row with settings button
        title_row = QHBoxLayout()
        title_label = QLabel("Paper Translator")
        title_label.setObjectName("titleLabel")
        title_row.addWidget(title_label)
        title_row.addStretch()

        settings_btn = QPushButton("⚙")
        settings_btn.setFixedSize(32, 32)
        settings_btn.setToolTip("Settings")
        settings_btn.setStyleSheet("""
            QPushButton {
                background-color: #E5E5EA;
                border-radius: 16px;
                font-size: 16px;
            }
            QPushButton:hover {
                background-color: #D1D1D6;
            }
        """)
        settings_btn.clicked.connect(self._show_settings)
        title_row.addWidget(settings_btn)

        left_layout.addLayout(title_row)

        subtitle_label = QLabel("Search and translate arXiv papers")
        subtitle_label.setObjectName("subtitleLabel")
        left_layout.addWidget(subtitle_label)

        # Search section
        search_label = QLabel("SEARCH")
        search_label.setObjectName("sectionLabel")
        left_layout.addWidget(search_label)

        search_row = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Enter paper title or keywords...")
        self.search_edit.returnPressed.connect(self._search)
        search_row.addWidget(self.search_edit)

        self.search_btn = QPushButton("Search")
        self.search_btn.clicked.connect(self._search)
        search_row.addWidget(self.search_btn)

        left_layout.addLayout(search_row)

        # Results list
        results_label = QLabel("RESULTS")
        results_label.setObjectName("sectionLabel")
        left_layout.addWidget(results_label)

        self.results_list = QListWidget()
        self.results_list.itemClicked.connect(self._paper_selected)
        left_layout.addWidget(self.results_list, 1)

        main_layout.addWidget(left_panel)

        # Separator
        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.VLine)
        separator.setStyleSheet("background-color: #E5E5EA;")
        main_layout.addWidget(separator)

        # Right panel - Paper details and actions
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(24, 24, 24, 24)
        right_layout.setSpacing(16)

        # Stacked widget for different states
        self.stack = QStackedWidget()

        # Empty state
        empty_widget = QWidget()
        empty_layout = QVBoxLayout(empty_widget)
        empty_layout.addStretch()
        empty_label = QLabel("Select a paper from the search results\nto begin translation")
        empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_label.setStyleSheet("color: #8E8E93; font-size: 16px;")
        empty_layout.addWidget(empty_label)
        empty_layout.addStretch()
        self.stack.addWidget(empty_widget)

        # Paper detail state
        detail_widget = QWidget()
        detail_layout = QVBoxLayout(detail_widget)
        detail_layout.setSpacing(16)

        self.paper_title = QLabel()
        self.paper_title.setWordWrap(True)
        self.paper_title.setObjectName("titleLabel")
        detail_layout.addWidget(self.paper_title)

        self.paper_authors = QLabel()
        self.paper_authors.setWordWrap(True)
        self.paper_authors.setStyleSheet("color: #666;")
        detail_layout.addWidget(self.paper_authors)

        self.paper_meta = QLabel()
        self.paper_meta.setStyleSheet("color: #999;")
        detail_layout.addWidget(self.paper_meta)

        abstract_label = QLabel("Abstract")
        abstract_label.setObjectName("sectionLabel")
        detail_layout.addWidget(abstract_label)

        self.paper_abstract = QTextEdit()
        self.paper_abstract.setReadOnly(True)
        self.paper_abstract.setMaximumHeight(150)
        detail_layout.addWidget(self.paper_abstract)

        # Translation options
        options_label = QLabel("TRANSLATION OPTIONS")
        options_label.setObjectName("sectionLabel")
        detail_layout.addWidget(options_label)

        options_row = QHBoxLayout()

        options_row.addWidget(QLabel("Target Language:"))
        self.lang_combo = QComboBox()
        self.lang_combo.setEditable(True)
        self.lang_combo.addItems([
            "中文", "日本語", "한국어", "Deutsch",
            "Français", "Español", "Português", "Русский"
        ])
        self._set_language_from_config()
        options_row.addWidget(self.lang_combo)

        options_row.addStretch()
        detail_layout.addLayout(options_row)

        # Action buttons
        action_layout = QHBoxLayout()

        self.download_btn = QPushButton("Download Source")
        self.download_btn.clicked.connect(self._download_source)
        action_layout.addWidget(self.download_btn)

        self.translate_btn = QPushButton("Translate")
        self.translate_btn.clicked.connect(self._start_translation)
        self.translate_btn.setEnabled(False)
        action_layout.addWidget(self.translate_btn)

        self.compile_btn = QPushButton("Compile PDF")
        self.compile_btn.clicked.connect(self._compile_pdf)
        self.compile_btn.setEnabled(False)
        action_layout.addWidget(self.compile_btn)

        action_layout.addStretch()
        detail_layout.addLayout(action_layout)

        # Progress section
        progress_label = QLabel("PROGRESS")
        progress_label.setObjectName("sectionLabel")
        detail_layout.addWidget(progress_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        detail_layout.addWidget(self.progress_bar)

        self.status_label = QLabel("Ready")
        self.status_label.setStyleSheet("color: #8E8E93;")
        detail_layout.addWidget(self.status_label)

        # Log output
        log_label = QLabel("LOG")
        log_label.setObjectName("sectionLabel")
        detail_layout.addWidget(log_label)

        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setStyleSheet("font-family: monospace;")
        detail_layout.addWidget(self.log_text, 1)

        # Open output button
        self.open_output_btn = QPushButton("Open Output Folder")
        self.open_output_btn.setObjectName("secondaryButton")
        self.open_output_btn.clicked.connect(self._open_output_folder)
        self.open_output_btn.setEnabled(False)
        detail_layout.addWidget(self.open_output_btn)

        self.stack.addWidget(detail_widget)

        right_layout.addWidget(self.stack)
        main_layout.addWidget(right_panel, 1)

    def _set_language_from_config(self):
        """Set language combo from config."""
        idx = self.lang_combo.findText(self.config.target_language)
        if idx >= 0:
            self.lang_combo.setCurrentIndex(idx)
        else:
            self.lang_combo.setCurrentText(self.config.target_language)

    def _show_settings(self):
        """Show settings dialog."""
        dialog = SettingsDialog(self)
        if dialog.exec():
            self.config = config_manager.load()
            self._set_language_from_config()

    def _log(self, message: str):
        """Add a message to the log."""
        self.log_text.append(message)

    def _search(self):
        """Search for papers on arXiv."""
        query = self.search_edit.text().strip()
        if not query:
            return

        self.search_btn.setEnabled(False)
        self.search_btn.setText("Searching...")
        self.results_list.clear()

        self.search_worker = SearchWorker(query)
        self.search_worker.finished.connect(self._search_finished)
        self.search_worker.error.connect(self._search_error)
        self.search_worker.start()

    def _search_finished(self, results: List[PaperInfo]):
        """Handle search results."""
        self.search_btn.setEnabled(True)
        self.search_btn.setText("Search")

        if not results:
            QMessageBox.information(
                self,
                "No Results",
                "No papers found matching your query."
            )
            return

        for paper in results:
            item = QListWidgetItem()
            widget = PaperItemWidget(paper)
            item.setData(Qt.ItemDataRole.UserRole, paper)
            item.setSizeHint(widget.sizeHint())
            self.results_list.addItem(item)
            self.results_list.setItemWidget(item, widget)

    def _search_error(self, error: str):
        """Handle search error."""
        self.search_btn.setEnabled(True)
        self.search_btn.setText("Search")
        QMessageBox.critical(self, "Search Error", f"Failed to search: {error}")

    def _paper_selected(self, item: QListWidgetItem):
        """Handle paper selection."""
        paper = item.data(Qt.ItemDataRole.UserRole)
        if not paper:
            return

        self.current_paper = paper
        self.source_dir = None
        self.translated_dir = None
        self.main_tex_file = None
        self.tex_files = {}
        self.translations = {}

        # Update UI
        self.paper_title.setText(paper.title)
        self.paper_authors.setText(", ".join(paper.authors))
        self.paper_meta.setText(f"arXiv:{paper.arxiv_id} • Published: {paper.published}")
        self.paper_abstract.setText(paper.abstract)

        self.download_btn.setEnabled(True)
        self.translate_btn.setEnabled(False)
        self.compile_btn.setEnabled(False)
        self.open_output_btn.setEnabled(False)

        self.progress_bar.setValue(0)
        self.status_label.setText("Ready - Click 'Download Source' to begin")
        self.log_text.clear()

        self.stack.setCurrentIndex(1)

    def _download_source(self):
        """Download paper source from arXiv."""
        if not self.current_paper:
            return

        # Check API configuration
        if not self.config.api.is_valid():
            QMessageBox.warning(
                self,
                "Configuration Required",
                "Please configure your API settings first.\n\nGo to File → Settings"
            )
            return

        self.download_btn.setEnabled(False)
        self.download_btn.setText("Downloading...")
        self.status_label.setText("Downloading source...")
        self._log(f"Downloading source for: {self.current_paper.title}")

        output_dir = Path(self.config.output_dir)

        self.download_worker = DownloadWorker(self.current_paper, output_dir)
        self.download_worker.progress.connect(self._download_progress)
        self.download_worker.finished.connect(self._download_finished)
        self.download_worker.error.connect(self._download_error)
        self.download_worker.start()

    def _download_progress(self, downloaded: int, total: int):
        """Handle download progress."""
        if total > 0:
            percent = int(downloaded / total * 100)
            self.progress_bar.setValue(percent)

    def _download_finished(self, result: Optional[Path]):
        """Handle download completion."""
        self.download_btn.setEnabled(True)
        self.download_btn.setText("Download Source")

        if result is None:
            self.status_label.setText("No TeX source available for this paper")
            self._log("ERROR: This paper does not have TeX source available on arXiv")
            QMessageBox.warning(
                self,
                "No Source Available",
                "This paper does not have TeX source available on arXiv.\n\n"
                "Only PDF is available for this paper."
            )
            return

        self.source_dir = result
        self._log(f"Source downloaded to: {result}")

        # Create translated output directory with the same structure
        safe_id = self.current_paper.arxiv_id.replace("/", "_").replace(".", "_")
        self.translated_dir = Path(self.config.translated_output_dir) / safe_id
        if self.translated_dir.exists():
            shutil.rmtree(self.translated_dir)
        # Copy the entire source directory to translated directory
        shutil.copytree(result, self.translated_dir)
        self._log(f"Translated files will be saved to: {self.translated_dir}")

        # Find all TeX files
        parser = TexParser()
        self.main_tex_file = parser.find_main_tex(result)

        if not self.main_tex_file:
            self.status_label.setText("No TeX file found in source")
            self._log("ERROR: No .tex file found in the downloaded source")
            return

        # Get all .tex files for translation
        all_tex_files = parser.get_all_tex_files(result)
        self._log(f"Found {len(all_tex_files)} TeX file(s)")

        try:
            self.tex_files = {}
            total_chunks = 0
            total_translatable = 0

            for tex_file in all_tex_files:
                content = tex_file.read_text(encoding='utf-8', errors='replace')
                chunks = parser.parse_and_chunk(content)
                translatable = sum(1 for c in chunks if c.chunk_type != 'protected')

                self.tex_files[str(tex_file)] = {
                    'content': content,
                    'chunks': chunks
                }
                total_chunks += len(chunks)
                total_translatable += translatable

                rel_path = tex_file.relative_to(result)
                self._log(f"  - {rel_path}: {len(chunks)} chunks ({translatable} translatable)")

            self._log(f"Total: {total_chunks} chunks ({total_translatable} translatable)")

            self.translate_btn.setEnabled(True)
            self.status_label.setText("Ready to translate")
            self.progress_bar.setValue(100)

        except Exception as e:
            self.status_label.setText(f"Error parsing TeX: {e}")
            self._log(f"ERROR: {e}")

    def _download_error(self, error: str):
        """Handle download error."""
        self.download_btn.setEnabled(True)
        self.download_btn.setText("Download Source")
        self.status_label.setText(f"Download failed: {error}")
        self._log(f"ERROR: {error}")

    def _start_translation(self):
        """Start the translation process."""
        if not self.tex_files:
            return

        # Update config with selected language
        self.config.target_language = self.lang_combo.currentText()

        # Compute combined hash for all tex files (for cache validation)
        combined_content = ''.join(
            data['content'] for data in self.tex_files.values()
        )

        # Check for cached translation
        if self.current_paper:
            cached = translation_cache.get(
                self.current_paper.arxiv_id,
                self.config.target_language,
                combined_content
            )
            if cached:
                self._log(f"Found cached translation from {cached.created_at}")
                self._log(f"Model used: {cached.model}")
                self._use_cached_translation(cached.translated_tex)
                return

        self.translate_btn.setEnabled(False)
        self.translate_btn.setText("Translating...")
        self.progress_bar.setValue(0)
        self.status_label.setText("Starting translation...")
        self._log(f"Translating {len(self.tex_files)} file(s) to: {self.config.target_language}")

        self.translation_worker = TranslationWorker(
            self.tex_files,
            self.config
        )
        self.translation_worker.progress.connect(self._translation_progress)
        self.translation_worker.file_done.connect(self._file_translated)
        self.translation_worker.finished.connect(self._translation_finished)
        self.translation_worker.error.connect(self._translation_error)
        self.translation_worker.start()

    def _use_cached_translation(self, cached_data: str):
        """Use a cached translation instead of translating again."""
        import json
        self._log("Using cached translation...")

        try:
            # Cache stores JSON with all file translations
            translations_data = json.loads(cached_data)
            compiler = LatexCompiler()

            for filepath, translated_tex in translations_data.items():
                # Remove incompatible packages from all files
                translated_tex = compiler.remove_incompatible_packages(translated_tex)
                # Add Chinese font support to main file
                if filepath == str(self.main_tex_file):
                    translated_tex = compiler.add_chinese_support(translated_tex)

                # Save translated TeX to translated_dir with original filename
                original_path = Path(filepath)
                rel_path = original_path.relative_to(self.source_dir)
                translated_file = self.translated_dir / rel_path
                translated_file.parent.mkdir(parents=True, exist_ok=True)
                translated_file.write_text(translated_tex, encoding='utf-8')

                self._log(f"  Restored: {rel_path}")

            self.compile_btn.setEnabled(True)
            self.open_output_btn.setEnabled(True)
            self.status_label.setText("Cache loaded - Ready to compile")
            self.progress_bar.setValue(100)

        except (json.JSONDecodeError, Exception) as e:
            self._log(f"Cache corrupted, will re-translate: {e}")
            # Invalidate cache and start fresh translation
            if self.current_paper:
                translation_cache.delete(
                    self.current_paper.arxiv_id,
                    self.config.target_language
                )
            self.translate_btn.setEnabled(True)
            self.translate_btn.setText("Translate")

    def _file_translated(self, filepath: str, translations: dict):
        """Handle a file being fully translated."""
        self.translations[filepath] = translations
        filename = Path(filepath).name
        self._log(f"Completed: {filename} ({len(translations)} chunks)")

    def _translation_progress(self, current: int, total: int, message: str):
        """Handle translation progress."""
        percent = int(current / total * 100)
        self.progress_bar.setValue(percent)
        self.status_label.setText(message)

    def _translation_finished(self, success: bool, message: str):
        """Handle translation completion."""
        import json

        self.translate_btn.setEnabled(True)
        self.translate_btn.setText("Translate")

        if not success:
            self.status_label.setText(message)
            self._log(f"Translation stopped: {message}")
            return

        self.translations = self.translation_worker.get_translations()
        total_chunks = sum(len(t) for t in self.translations.values())
        self._log(f"Translation complete: {len(self.translations)} file(s), {total_chunks} chunks translated")

        # Reconstruct and save translated TeX files
        try:
            parser = TexParser()
            compiler = LatexCompiler()
            translated_files = {}  # {filepath: translated_content} for cache

            for filepath, file_translations in self.translations.items():
                file_data = self.tex_files[filepath]
                translated_tex = parser.reconstruct(
                    file_data['content'],
                    file_data['chunks'],
                    file_translations
                )

                # Store raw translation for cache
                translated_files[filepath] = translated_tex

                # Remove incompatible packages from all files
                translated_tex = compiler.remove_incompatible_packages(translated_tex)
                # Add Chinese font support only to main file
                if filepath == str(self.main_tex_file):
                    translated_tex = compiler.add_chinese_support(translated_tex)

                # Save translated TeX to translated_dir with original filename
                original_path = Path(filepath)
                rel_path = original_path.relative_to(self.source_dir)
                translated_file = self.translated_dir / rel_path
                translated_file.parent.mkdir(parents=True, exist_ok=True)
                translated_file.write_text(translated_tex, encoding='utf-8')

                self._log(f"  Saved: {rel_path}")

            # Save to cache (store all files as JSON)
            if self.current_paper:
                combined_content = ''.join(
                    data['content'] for data in self.tex_files.values()
                )
                translation_cache.save(
                    arxiv_id=self.current_paper.arxiv_id,
                    target_language=self.config.target_language,
                    source_content=combined_content,
                    translated_tex=json.dumps(translated_files, ensure_ascii=False),
                    model=self.config.api.model
                )
                self._log("Translation cached for future use")

            self.compile_btn.setEnabled(True)
            self.open_output_btn.setEnabled(True)
            self.status_label.setText("Translation complete - Ready to compile")
            self.progress_bar.setValue(100)

        except Exception as e:
            self.status_label.setText(f"Error saving translation: {e}")
            self._log(f"ERROR: {e}")

    def _translation_error(self, error: str):
        """Handle translation error."""
        self.translate_btn.setEnabled(True)
        self.translate_btn.setText("Translate")
        self.status_label.setText(f"Translation error: {error}")
        self._log(f"ERROR: {error}")

    def _compile_pdf(self):
        """Compile the translated TeX to PDF."""
        if not self.source_dir or not self.translated_dir:
            return

        # Find all .tex files in translated directory
        tex_files = list(self.translated_dir.glob("**/*.tex"))
        if not tex_files:
            QMessageBox.warning(
                self,
                "No TeX Files",
                "No .tex files found in the translated directory."
            )
            return

        # Let user choose the main file
        tex_names = [str(f.relative_to(self.translated_dir)) for f in tex_files]

        # Try to pre-select the previously detected main file
        default_index = 0
        if self.main_tex_file:
            try:
                rel_path = self.main_tex_file.relative_to(self.source_dir)
                if str(rel_path) in tex_names:
                    default_index = tex_names.index(str(rel_path))
            except ValueError:
                pass

        selected, ok = QInputDialog.getItem(
            self,
            "Select Main TeX File",
            "Choose the main LaTeX file to compile:",
            tex_names,
            default_index,
            False  # not editable
        )

        if not ok or not selected:
            return

        translated_file = self.translated_dir / selected

        if not translated_file.exists():
            QMessageBox.warning(
                self,
                "File Not Found",
                f"Selected file not found: {selected}"
            )
            return

        self.compile_btn.setEnabled(False)
        self.compile_btn.setText("Compiling...")
        self.progress_bar.setValue(0)
        self.status_label.setText("Compiling PDF...")
        self._log(f"Starting XeLaTeX compilation: {translated_file.name}")

        self.compile_worker = CompileWorker(translated_file, self.translated_dir)
        self.compile_worker.progress.connect(self._compile_progress)
        self.compile_worker.finished.connect(self._compile_finished)
        self.compile_worker.start()

    def _compile_progress(self, message: str):
        """Handle compile progress."""
        self._log(message)

    def _compile_finished(self, success: bool, pdf_path: Optional[Path], message: str):
        """Handle compile completion."""
        self.compile_btn.setEnabled(True)
        self.compile_btn.setText("Compile PDF")

        if success and pdf_path:
            self.progress_bar.setValue(100)
            self.status_label.setText(f"Compilation successful: {pdf_path.name}")
            self._log(f"PDF successfully created: {pdf_path}")
            # Automatically open the PDF
            import subprocess
            subprocess.run(["open", str(pdf_path)])
        else:
            self.status_label.setText(f"Compilation failed")
            self._log(f"Compilation failed: {message}")
            QMessageBox.warning(
                self,
                "Compilation Failed",
                f"Failed to compile PDF:\n\n{message}"
            )

    def _open_output_folder(self):
        """Open the output folder in Finder."""
        if self.translated_dir:
            import subprocess
            subprocess.run(["open", str(self.translated_dir)])
