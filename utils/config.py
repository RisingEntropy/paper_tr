"""Configuration management for Paper Translator."""

import json
import os
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Optional


@dataclass
class APIConfig:
    """API configuration for GPT service."""
    base_url: str = ""
    api_key: str = ""
    model: str = "gpt-4o"

    def is_valid(self) -> bool:
        """Check if the configuration is valid."""
        return bool(self.base_url and self.api_key)


@dataclass
class AppConfig:
    """Application configuration."""
    api: APIConfig
    target_language: str = "中文"
    output_dir: str = ""  # Directory for original source files
    translated_output_dir: str = ""  # Directory for translated files
    parallel_threads: int = 4  # Number of parallel translation threads

    def __post_init__(self):
        if isinstance(self.api, dict):
            self.api = APIConfig(**self.api)
        if not self.output_dir:
            self.output_dir = str(Path.home() / "paper_translations" / "source")
        if not self.translated_output_dir:
            self.translated_output_dir = str(Path.home() / "paper_translations" / "translated")
        # Ensure parallel_threads is within valid range
        self.parallel_threads = max(1, min(16, self.parallel_threads))


class ConfigManager:
    """Manages application configuration persistence."""

    def __init__(self):
        self.config_dir = Path.home() / ".paper_translator"
        self.config_file = self.config_dir / "config.json"
        self._config: Optional[AppConfig] = None

    def load(self) -> AppConfig:
        """Load configuration from file."""
        if self._config is not None:
            return self._config

        if self.config_file.exists():
            try:
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                self._config = AppConfig(
                    api=APIConfig(**data.get('api', {})),
                    target_language=data.get('target_language', '中文'),
                    output_dir=data.get('output_dir', ''),
                    translated_output_dir=data.get('translated_output_dir', ''),
                    parallel_threads=data.get('parallel_threads', 4)
                )
            except (json.JSONDecodeError, TypeError):
                self._config = AppConfig(api=APIConfig())
        else:
            self._config = AppConfig(api=APIConfig())

        return self._config

    def save(self, config: AppConfig) -> None:
        """Save configuration to file."""
        self.config_dir.mkdir(parents=True, exist_ok=True)

        data = {
            'api': asdict(config.api),
            'target_language': config.target_language,
            'output_dir': config.output_dir,
            'translated_output_dir': config.translated_output_dir,
            'parallel_threads': config.parallel_threads
        }

        with open(self.config_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

        self._config = config

    def update_api(self, api_config: APIConfig) -> None:
        """Update API configuration."""
        config = self.load()
        config.api = api_config
        self.save(config)


# Global config manager instance
config_manager = ConfigManager()
