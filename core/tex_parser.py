"""TeX file parsing and intelligent chunking for translation."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple, Optional


@dataclass
class TexChunk:
    """A chunk of TeX content for translation."""
    content: str
    start_pos: int
    end_pos: int
    chunk_type: str  # 'text', 'section', 'paragraph', 'abstract', etc.

    def __len__(self) -> int:
        return len(self.content)


class TexParser:
    """Parser for TeX files with intelligent chunking."""

    # Patterns that should NOT be translated
    NO_TRANSLATE_ENVS = [
        'equation', 'equation*', 'align', 'align*', 'eqnarray', 'eqnarray*',
        'gather', 'gather*', 'multline', 'multline*',
        'figure', 'figure*', 'table', 'table*', 'tabular', 'tabular*',
        'tikzpicture', 'lstlisting', 'verbatim', 'code',
        'thebibliography', 'filecontents', 'filecontents*'
    ]

    # Commands that indicate structural boundaries
    SECTION_COMMANDS = [
        r'\\part\*?',
        r'\\chapter\*?',
        r'\\section\*?',
        r'\\subsection\*?',
        r'\\subsubsection\*?',
        r'\\paragraph\*?',
        r'\\subparagraph\*?'
    ]

    def __init__(self, max_chunk_size: int = 3000):
        """
        Initialize the parser.

        Args:
            max_chunk_size: Maximum characters per chunk (rough estimate for tokens)
        """
        self.max_chunk_size = max_chunk_size

    def find_main_tex(self, source_dir: Path) -> Optional[Path]:
        """Find the main TeX file in a source directory."""
        tex_files = list(source_dir.rglob("*.tex"))

        if not tex_files:
            return None

        if len(tex_files) == 1:
            return tex_files[0]

        # Look for common main file names
        main_names = ['main.tex', 'paper.tex', 'article.tex', 'manuscript.tex']
        for name in main_names:
            for tex_file in tex_files:
                if tex_file.name.lower() == name:
                    return tex_file

        # Look for file with \documentclass
        for tex_file in tex_files:
            try:
                content = tex_file.read_text(encoding='utf-8', errors='replace')
                if r'\documentclass' in content and r'\begin{document}' in content:
                    return tex_file
            except Exception:
                continue

        # Default to first file
        return tex_files[0]

    def get_all_tex_files(self, source_dir: Path) -> List[Path]:
        """Get all TeX files that should be translated."""
        tex_files = list(source_dir.rglob("*.tex"))

        # Filter out common files that shouldn't be translated
        exclude_patterns = ['bib', 'ref', 'appendix']
        result = []

        for tex_file in tex_files:
            name_lower = tex_file.name.lower()
            # Include all tex files for now, user might want them translated
            result.append(tex_file)

        return result

    def parse_and_chunk(self, content: str) -> List[TexChunk]:
        """
        Parse TeX content and split into translatable chunks.

        Returns a list of TexChunks, preserving non-translatable sections.
        """
        chunks = []

        # First, identify regions that should not be translated
        protected_regions = self._find_protected_regions(content)

        # Split content around protected regions
        current_pos = 0
        text_parts = []

        for start, end in protected_regions:
            if current_pos < start:
                # Text before protected region
                text_parts.append((current_pos, start, 'text'))
            # Protected region
            text_parts.append((start, end, 'protected'))
            current_pos = end

        if current_pos < len(content):
            text_parts.append((current_pos, len(content), 'text'))

        # Now chunk the text parts
        for start, end, part_type in text_parts:
            part_content = content[start:end]

            if part_type == 'protected':
                chunks.append(TexChunk(
                    content=part_content,
                    start_pos=start,
                    end_pos=end,
                    chunk_type='protected'
                ))
            else:
                # Chunk translatable text
                sub_chunks = self._chunk_text(part_content, start)
                chunks.extend(sub_chunks)

        return chunks

    def _find_protected_regions(self, content: str) -> List[Tuple[int, int]]:
        """Find regions that should not be translated (math, figures, etc.)."""
        regions = []

        # Find environments that shouldn't be translated
        for env in self.NO_TRANSLATE_ENVS:
            pattern = rf'\\begin\{{{env}\}}.*?\\end\{{{env}\}}'
            for match in re.finditer(pattern, content, re.DOTALL):
                regions.append((match.start(), match.end()))

        # Find inline math: $...$ (not $$...$$)
        # Be careful not to match escaped \$
        for match in re.finditer(r'(?<!\\)\$(?!\$)(.+?)(?<!\\)\$', content):
            regions.append((match.start(), match.end()))

        # Find display math: $$...$$
        for match in re.finditer(r'\$\$.*?\$\$', content, re.DOTALL):
            regions.append((match.start(), match.end()))

        # Find \[...\] math
        for match in re.finditer(r'\\\[.*?\\\]', content, re.DOTALL):
            regions.append((match.start(), match.end()))

        # Find \(...\) math
        for match in re.finditer(r'\\\(.*?\\\)', content, re.DOTALL):
            regions.append((match.start(), match.end()))

        # Find comments (lines starting with %)
        for match in re.finditer(r'(?<!\\)%.*$', content, re.MULTILINE):
            regions.append((match.start(), match.end()))

        # Find \cite{...}, \ref{...}, \label{...}, etc.
        for match in re.finditer(r'\\(?:cite|ref|eqref|label|pageref|autoref|cref|Cref)\{[^}]*\}', content):
            regions.append((match.start(), match.end()))

        # Find \url{...} and \href{...}{...}
        for match in re.finditer(r'\\url\{[^}]*\}', content):
            regions.append((match.start(), match.end()))
        for match in re.finditer(r'\\href\{[^}]*\}\{[^}]*\}', content):
            regions.append((match.start(), match.end()))

        # Merge overlapping regions
        regions = self._merge_regions(regions)

        return regions

    def _merge_regions(self, regions: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
        """Merge overlapping regions."""
        if not regions:
            return []

        # Sort by start position
        regions = sorted(regions, key=lambda x: x[0])

        merged = [regions[0]]
        for start, end in regions[1:]:
            last_start, last_end = merged[-1]
            if start <= last_end:
                # Overlapping, merge
                merged[-1] = (last_start, max(last_end, end))
            else:
                merged.append((start, end))

        return merged

    def _chunk_text(self, content: str, base_offset: int) -> List[TexChunk]:
        """Chunk translatable text by paragraphs/sections."""
        chunks = []

        if not content.strip():
            return chunks

        # If content is small enough, return as single chunk
        if len(content) <= self.max_chunk_size:
            chunks.append(TexChunk(
                content=content,
                start_pos=base_offset,
                end_pos=base_offset + len(content),
                chunk_type='text'
            ))
            return chunks

        # Try to split by section commands first
        section_pattern = '|'.join(self.SECTION_COMMANDS)
        splits = list(re.finditer(section_pattern + r'\{', content))

        if splits:
            # Split at section boundaries
            current_pos = 0
            for match in splits:
                if current_pos < match.start():
                    part = content[current_pos:match.start()]
                    sub_chunks = self._chunk_by_paragraph(part, base_offset + current_pos)
                    chunks.extend(sub_chunks)
                current_pos = match.start()

            # Handle remaining content
            if current_pos < len(content):
                part = content[current_pos:]
                sub_chunks = self._chunk_by_paragraph(part, base_offset + current_pos)
                chunks.extend(sub_chunks)
        else:
            # No sections, chunk by paragraph
            chunks = self._chunk_by_paragraph(content, base_offset)

        return chunks

    def _chunk_by_paragraph(self, content: str, base_offset: int) -> List[TexChunk]:
        """Chunk text by paragraphs (double newlines)."""
        chunks = []

        # Split by double newlines (paragraph breaks in LaTeX)
        paragraphs = re.split(r'\n\s*\n', content)

        current_chunk = ""
        current_start = 0
        running_offset = 0

        for para in paragraphs:
            para_with_break = para + "\n\n"

            if len(current_chunk) + len(para_with_break) <= self.max_chunk_size:
                if not current_chunk:
                    current_start = running_offset
                current_chunk += para_with_break
            else:
                # Save current chunk and start new one
                if current_chunk.strip():
                    chunks.append(TexChunk(
                        content=current_chunk.rstrip() + "\n\n",
                        start_pos=base_offset + current_start,
                        end_pos=base_offset + current_start + len(current_chunk),
                        chunk_type='text'
                    ))
                current_chunk = para_with_break
                current_start = running_offset

            running_offset += len(para_with_break)

        # Don't forget the last chunk
        if current_chunk.strip():
            chunks.append(TexChunk(
                content=current_chunk,
                start_pos=base_offset + current_start,
                end_pos=base_offset + current_start + len(current_chunk),
                chunk_type='text'
            ))

        return chunks

    def reconstruct(self, original: str, chunks: List[TexChunk], translations: dict) -> str:
        """
        Reconstruct the TeX file with translated chunks.

        Args:
            original: Original TeX content
            chunks: List of chunks from parse_and_chunk
            translations: Dict mapping chunk index to translated content

        Returns:
            Reconstructed TeX content with translations
        """
        # Sort chunks by position
        sorted_chunks = sorted(enumerate(chunks), key=lambda x: x[1].start_pos)

        result = []
        current_pos = 0

        for idx, chunk in sorted_chunks:
            # Add any content between chunks (shouldn't happen but safety)
            if chunk.start_pos > current_pos:
                result.append(original[current_pos:chunk.start_pos])

            # Add translated or original content
            if chunk.chunk_type == 'protected':
                result.append(chunk.content)
            elif idx in translations:
                result.append(translations[idx])
            else:
                result.append(chunk.content)

            current_pos = chunk.end_pos

        # Add any remaining content
        if current_pos < len(original):
            result.append(original[current_pos:])

        return ''.join(result)
