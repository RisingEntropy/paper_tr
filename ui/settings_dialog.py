"""Settings dialog for API configuration."""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
    QLabel, QLineEdit, QComboBox, QPushButton,
    QGroupBox, QMessageBox, QFileDialog, QSpinBox
)
from PyQt6.QtCore import Qt

from utils.config import config_manager, APIConfig, AppConfig


class SettingsDialog(QDialog):
    """Dialog for configuring API settings."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setMinimumWidth(500)
        self.setModal(True)

        self.config = config_manager.load()
        self._setup_ui()
        self._load_values()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(20)
        layout.setContentsMargins(24, 24, 24, 24)

        # API Configuration
        api_group = QGroupBox("API Configuration")
        api_layout = QFormLayout(api_group)
        api_layout.setSpacing(12)

        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("https://api.openai.com/v1")
        api_layout.addRow("Base URL:", self.url_edit)

        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_edit.setPlaceholderText("sk-...")
        api_layout.addRow("API Key:", self.key_edit)

        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        self.model_combo.addItems([
            "gpt-4",
            "gpt-4-turbo",
            "gpt-4o",
            "gpt-4o-mini",
            "gpt-3.5-turbo",
            "claude-3-opus-20240229",
            "claude-3-sonnet-20240229",
            "claude-3-haiku-20240307",
        ])
        api_layout.addRow("Model:", self.model_combo)

        # Test connection button
        test_btn = QPushButton("Test Connection")
        test_btn.setObjectName("secondaryButton")
        test_btn.clicked.connect(self._test_connection)
        api_layout.addRow("", test_btn)

        layout.addWidget(api_group)

        # Translation Settings
        trans_group = QGroupBox("Translation Settings")
        trans_layout = QFormLayout(trans_group)
        trans_layout.setSpacing(12)

        self.language_combo = QComboBox()
        self.language_combo.setEditable(True)
        self.language_combo.addItems([
            "中文",
            "日本語",
            "한국어",
            "Deutsch",
            "Français",
            "Español",
            "Português",
            "Русский",
        ])
        trans_layout.addRow("Target Language:", self.language_combo)

        # Parallel threads setting
        self.threads_spin = QSpinBox()
        self.threads_spin.setRange(1, 16)
        self.threads_spin.setValue(4)
        self.threads_spin.setToolTip("Number of parallel API requests for translation")
        trans_layout.addRow("Parallel Threads:", self.threads_spin)

        layout.addWidget(trans_group)

        # Output Settings
        output_group = QGroupBox("Output Settings")
        output_layout = QFormLayout(output_group)
        output_layout.setSpacing(12)

        output_row = QHBoxLayout()
        self.output_edit = QLineEdit()
        self.output_edit.setPlaceholderText("~/paper_translations")
        output_row.addWidget(self.output_edit)

        browse_btn = QPushButton("Browse...")
        browse_btn.setObjectName("secondaryButton")
        browse_btn.clicked.connect(self._browse_output)
        output_row.addWidget(browse_btn)

        output_layout.addRow("Output Directory:", output_row)

        layout.addWidget(output_group)

        # Buttons
        layout.addStretch()

        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        cancel_btn = QPushButton("Cancel")
        cancel_btn.setObjectName("secondaryButton")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)

        save_btn = QPushButton("Save")
        save_btn.clicked.connect(self._save)
        btn_layout.addWidget(save_btn)

        layout.addLayout(btn_layout)

    def _load_values(self):
        """Load current configuration values."""
        self.url_edit.setText(self.config.api.base_url)
        self.key_edit.setText(self.config.api.api_key)

        # Set model
        idx = self.model_combo.findText(self.config.api.model)
        if idx >= 0:
            self.model_combo.setCurrentIndex(idx)
        else:
            self.model_combo.setCurrentText(self.config.api.model)

        # Set language
        idx = self.language_combo.findText(self.config.target_language)
        if idx >= 0:
            self.language_combo.setCurrentIndex(idx)
        else:
            self.language_combo.setCurrentText(self.config.target_language)

        # Set parallel threads
        self.threads_spin.setValue(self.config.parallel_threads)

        self.output_edit.setText(self.config.output_dir)

    def _browse_output(self):
        """Browse for output directory."""
        directory = QFileDialog.getExistingDirectory(
            self,
            "Select Output Directory",
            self.output_edit.text()
        )
        if directory:
            self.output_edit.setText(directory)

    def _test_connection(self):
        """Test the API connection."""
        from core.translator import Translator

        api_config = APIConfig(
            base_url=self.url_edit.text().strip(),
            api_key=self.key_edit.text().strip(),
            model=self.model_combo.currentText().strip()
        )

        if not api_config.is_valid():
            QMessageBox.warning(
                self,
                "Invalid Configuration",
                "Please enter both Base URL and API Key."
            )
            return

        translator = Translator(api_config)
        result = translator.test_connection()

        if result.success:
            QMessageBox.information(
                self,
                "Connection Successful",
                f"API connection successful!\n\nTest translation: {result.translated_text}"
            )
        else:
            QMessageBox.critical(
                self,
                "Connection Failed",
                f"Failed to connect to API:\n\n{result.error_message}"
            )

    def _save(self):
        """Save the configuration."""
        api_config = APIConfig(
            base_url=self.url_edit.text().strip(),
            api_key=self.key_edit.text().strip(),
            model=self.model_combo.currentText().strip()
        )

        app_config = AppConfig(
            api=api_config,
            target_language=self.language_combo.currentText().strip(),
            output_dir=self.output_edit.text().strip(),
            parallel_threads=self.threads_spin.value()
        )

        config_manager.save(app_config)
        self.accept()

    def get_config(self) -> AppConfig:
        """Get the current configuration."""
        return config_manager.load()
