"""ArXiv paper search and download functionality."""

import arxiv
import httpx
import tarfile
import zipfile
import gzip
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Callable


@dataclass
class PaperInfo:
    """Information about an arXiv paper."""
    arxiv_id: str
    title: str
    authors: List[str]
    abstract: str
    published: str
    pdf_url: str

    @property
    def source_url(self) -> str:
        """Get the source archive URL."""
        # arXiv source URL format: https://arxiv.org/e-print/{id}
        return f"https://arxiv.org/e-print/{self.arxiv_id}"


class ArxivFetcher:
    """Fetches papers from arXiv."""

    def __init__(self):
        self.client = arxiv.Client()

    def search(self, query: str, max_results: int = 10) -> List[PaperInfo]:
        """Search for papers by title or keywords."""
        search = arxiv.Search(
            query=query,
            max_results=max_results,
            sort_by=arxiv.SortCriterion.Relevance
        )

        results = []
        for paper in self.client.results(search):
            # Extract arXiv ID from entry_id
            arxiv_id = paper.entry_id.split("/abs/")[-1]

            results.append(PaperInfo(
                arxiv_id=arxiv_id,
                title=paper.title,
                authors=[author.name for author in paper.authors],
                abstract=paper.summary,
                published=paper.published.strftime("%Y-%m-%d"),
                pdf_url=paper.pdf_url
            ))

        return results

    def download_source(
        self,
        paper: PaperInfo,
        output_dir: Path,
        progress_callback: Optional[Callable[[int, int], None]] = None
    ) -> Optional[Path]:
        """
        Download and extract the TeX source for a paper.

        Returns the path to the extracted directory, or None if no source available.
        """
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        # Create a clean directory name from the paper ID
        safe_id = paper.arxiv_id.replace("/", "_").replace(".", "_")
        extract_dir = output_dir / safe_id

        if extract_dir.exists():
            shutil.rmtree(extract_dir)
        extract_dir.mkdir(parents=True)

        # Download the source archive
        with tempfile.NamedTemporaryFile(delete=False, suffix='.tar.gz') as tmp_file:
            tmp_path = Path(tmp_file.name)

        try:
            with httpx.Client(follow_redirects=True, timeout=60.0) as client:
                with client.stream("GET", paper.source_url) as response:
                    if response.status_code == 404:
                        return None

                    response.raise_for_status()

                    total = int(response.headers.get('content-length', 0))
                    downloaded = 0

                    with open(tmp_path, 'wb') as f:
                        for chunk in response.iter_bytes(chunk_size=8192):
                            f.write(chunk)
                            downloaded += len(chunk)
                            if progress_callback and total > 0:
                                progress_callback(downloaded, total)

            # Try to extract the archive
            extracted = self._extract_archive(tmp_path, extract_dir)

            if not extracted:
                # Maybe it's a single .tex file (gzipped)
                extracted = self._try_single_tex(tmp_path, extract_dir)

            if not extracted:
                shutil.rmtree(extract_dir)
                return None

            # Verify we have at least one .tex file
            tex_files = list(extract_dir.rglob("*.tex"))
            if not tex_files:
                shutil.rmtree(extract_dir)
                return None

            return extract_dir

        finally:
            if tmp_path.exists():
                tmp_path.unlink()

    def _extract_archive(self, archive_path: Path, extract_dir: Path) -> bool:
        """Try to extract an archive (tar.gz, tar, or zip)."""
        # Try tar.gz / tar
        try:
            with tarfile.open(archive_path, 'r:*') as tar:
                tar.extractall(extract_dir, filter='data')
            return True
        except (tarfile.TarError, EOFError):
            pass

        # Try zip
        try:
            with zipfile.ZipFile(archive_path, 'r') as zip_ref:
                zip_ref.extractall(extract_dir)
            return True
        except zipfile.BadZipFile:
            pass

        return False

    def _try_single_tex(self, file_path: Path, extract_dir: Path) -> bool:
        """Try to handle a single gzipped .tex file."""
        try:
            with gzip.open(file_path, 'rt', encoding='utf-8', errors='replace') as f:
                content = f.read()

            # Check if it looks like TeX
            if '\\documentclass' in content or '\\begin{document}' in content:
                tex_file = extract_dir / "main.tex"
                with open(tex_file, 'w', encoding='utf-8') as f:
                    f.write(content)
                return True
        except (gzip.BadGzipFile, UnicodeDecodeError, OSError):
            pass

        # Try as plain text
        try:
            with open(file_path, 'r', encoding='utf-8', errors='replace') as f:
                content = f.read()

            if '\\documentclass' in content or '\\begin{document}' in content:
                tex_file = extract_dir / "main.tex"
                with open(tex_file, 'w', encoding='utf-8') as f:
                    f.write(content)
                return True
        except (UnicodeDecodeError, OSError):
            pass

        return False
