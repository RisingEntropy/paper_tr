"""Translation cache management."""

import json
import hashlib
from pathlib import Path
from dataclasses import dataclass, asdict
from typing import Optional, Dict
from datetime import datetime


@dataclass
class CacheEntry:
    """A cached translation entry."""
    arxiv_id: str
    target_language: str
    source_hash: str  # Hash of original TeX content
    translated_tex: str
    created_at: str
    model: str

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> 'CacheEntry':
        return cls(**data)


class TranslationCache:
    """Manages translation cache to avoid re-translating on compile failures."""

    def __init__(self, cache_dir: Optional[Path] = None):
        self._cache_dir = cache_dir

    @property
    def cache_dir(self) -> Path:
        """Get cache directory, using output_dir from config if not set."""
        if self._cache_dir is not None:
            self._cache_dir.mkdir(parents=True, exist_ok=True)
            return self._cache_dir
        # Import here to avoid circular import
        from utils.config import config_manager
        config = config_manager.load()
        cache_path = Path(config.output_dir) / ".cache"
        cache_path.mkdir(parents=True, exist_ok=True)
        return cache_path

    def _compute_hash(self, content: str) -> str:
        """Compute SHA256 hash of content."""
        return hashlib.sha256(content.encode('utf-8')).hexdigest()[:16]

    def _get_cache_key(self, arxiv_id: str, target_language: str) -> str:
        """Generate cache key from arxiv_id and target language."""
        safe_id = arxiv_id.replace("/", "_").replace(".", "_")
        safe_lang = target_language.replace(" ", "_")
        return f"{safe_id}_{safe_lang}"

    def _get_cache_file(self, cache_key: str) -> Path:
        """Get cache file path for a given key."""
        return self.cache_dir / f"{cache_key}.json"

    def get(
        self,
        arxiv_id: str,
        target_language: str,
        source_content: str
    ) -> Optional[CacheEntry]:
        """
        Get cached translation if available and valid.

        Args:
            arxiv_id: The arXiv paper ID
            target_language: Target translation language
            source_content: Original TeX content (to verify hash)

        Returns:
            CacheEntry if valid cache exists, None otherwise
        """
        cache_key = self._get_cache_key(arxiv_id, target_language)
        cache_file = self._get_cache_file(cache_key)

        if not cache_file.exists():
            return None

        try:
            with open(cache_file, 'r', encoding='utf-8') as f:
                data = json.load(f)

            entry = CacheEntry.from_dict(data)

            # Verify source hash matches (content hasn't changed)
            current_hash = self._compute_hash(source_content)
            if entry.source_hash != current_hash:
                # Source changed, invalidate cache
                cache_file.unlink()
                return None

            return entry

        except (json.JSONDecodeError, KeyError, TypeError):
            # Corrupted cache, delete it
            cache_file.unlink()
            return None

    def save(
        self,
        arxiv_id: str,
        target_language: str,
        source_content: str,
        translated_tex: str,
        model: str
    ) -> None:
        """
        Save a successful translation to cache.

        Args:
            arxiv_id: The arXiv paper ID
            target_language: Target translation language
            source_content: Original TeX content
            translated_tex: Translated TeX content
            model: Model used for translation
        """
        cache_key = self._get_cache_key(arxiv_id, target_language)
        cache_file = self._get_cache_file(cache_key)

        entry = CacheEntry(
            arxiv_id=arxiv_id,
            target_language=target_language,
            source_hash=self._compute_hash(source_content),
            translated_tex=translated_tex,
            created_at=datetime.now().isoformat(),
            model=model
        )

        with open(cache_file, 'w', encoding='utf-8') as f:
            json.dump(entry.to_dict(), f, ensure_ascii=False, indent=2)

    def delete(self, arxiv_id: str, target_language: str) -> bool:
        """Delete a cache entry."""
        cache_key = self._get_cache_key(arxiv_id, target_language)
        cache_file = self._get_cache_file(cache_key)

        if cache_file.exists():
            cache_file.unlink()
            return True
        return False

    def clear_all(self) -> int:
        """Clear all cache entries. Returns number of entries deleted."""
        count = 0
        for cache_file in self.cache_dir.glob("*.json"):
            cache_file.unlink()
            count += 1
        return count

    def list_entries(self) -> list:
        """List all cache entries with metadata."""
        entries = []
        for cache_file in self.cache_dir.glob("*.json"):
            try:
                with open(cache_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                entries.append({
                    'arxiv_id': data.get('arxiv_id', 'unknown'),
                    'target_language': data.get('target_language', 'unknown'),
                    'created_at': data.get('created_at', 'unknown'),
                    'model': data.get('model', 'unknown'),
                    'file': cache_file.name
                })
            except (json.JSONDecodeError, KeyError):
                continue
        return entries


# Global cache instance
translation_cache = TranslationCache()
