"""LaTeX compilation using XeLaTeX in Docker."""

import subprocess
import shutil
import re
from pathlib import Path
from typing import Optional, Tuple, Callable, List
from dataclasses import dataclass


@dataclass
class CompileResult:
    """Result of a LaTeX compilation."""
    success: bool
    pdf_path: Optional[Path]
    log: str
    error_message: str = ""


@dataclass
class ErrorFix:
    """A fix for a known LaTeX error."""
    pattern: str  # Regex pattern to match in error log
    fix_type: str  # 'comment_package', 'add_option', 'replace', 'comment_line'
    target: str  # Package name, option, or replacement text
    replacement: str = ""  # For 'replace' type
    description: str = ""


class LatexCompiler:
    """Compiles LaTeX documents using XeLaTeX in Docker."""

    # Docker image for TeX Live
    DOCKER_IMAGE = "texlive/texlive:latest"

    # Package to add for Chinese support (UTF-8)
    # fontset=fandol uses Fandol fonts which are bundled with TeX Live
    CHINESE_PREAMBLE = r"""
% Added by Paper Translator for Chinese support (UTF-8)
\usepackage[UTF8, fontset=fandol]{ctex}
\usepackage{fancyhdr}
"""

    # Known error patterns and their fixes
    KNOWN_FIXES: List[ErrorFix] = [
        ErrorFix(
            pattern=r"Package microtype Error",
            fix_type="add_option",
            target="microtype",
            replacement="spacing=false",
            description="Disable microtype spacing for XeLaTeX"
        ),
        ErrorFix(
            pattern=r"Package breakurl Error",
            fix_type="comment_package",
            target="breakurl",
            description="Remove breakurl (not compatible with XeLaTeX)"
        ),
        ErrorFix(
            pattern=r"Undefined control sequence.*\\undefinedpagestyle",
            fix_type="add_package",
            target="fancyhdr",
            description="Add fancyhdr for pagestyle support"
        ),
        ErrorFix(
            pattern=r"Package inputenc Error",
            fix_type="comment_package",
            target="inputenc",
            description="Remove inputenc (XeLaTeX uses UTF-8 natively)"
        ),
        ErrorFix(
            pattern=r"Command \\relax invalid in math mode",
            fix_type="comment_package",
            target="pslatex",
            description="Remove pslatex (conflicts with XeLaTeX)"
        ),
        ErrorFix(
            pattern=r"Font .* not found|cannot find fontfile",
            fix_type="comment_package",
            target="mathptmx",
            description="Remove mathptmx (font not available)"
        ),
    ]

    def __init__(self):
        self.docker_path = self._find_docker()
        self.max_fix_attempts = 5  # Maximum auto-fix attempts

    def _find_docker(self) -> Optional[str]:
        """Find the docker executable."""
        docker = shutil.which("docker")
        if docker:
            return docker

        # Try common locations
        common_paths = [
            "/usr/local/bin/docker",
            "/usr/bin/docker",
            "/opt/homebrew/bin/docker",
        ]

        for path in common_paths:
            if Path(path).exists():
                return path

        return None

    def _is_docker_running(self) -> bool:
        """Check if Docker daemon is running."""
        if not self.docker_path:
            return False

        try:
            result = subprocess.run(
                [self.docker_path, "info"],
                capture_output=True,
                text=True,
                timeout=10
            )
            return result.returncode == 0
        except Exception:
            return False

    def is_available(self) -> Tuple[bool, str]:
        """
        Check if Docker is available and running.

        Returns:
            Tuple of (is_available, error_message)
        """
        if not self.docker_path:
            return False, "Docker is not installed. Please install Docker Desktop from https://www.docker.com/products/docker-desktop/"

        if not self._is_docker_running():
            return False, "Docker is not running. Please start Docker Desktop and try again."

        return True, ""

    def add_chinese_support(self, tex_content: str) -> str:
        """Add Chinese font support to a TeX document for UTF-8 encoding."""
        tex_content = self.remove_incompatible_packages(tex_content)

        # Check if already has CJK support
        if r'\usepackage' in tex_content and ('xeCJK}' in tex_content or 'ctex}' in tex_content):
            return tex_content

        # Find the position after \documentclass
        match = re.search(r'(\\documentclass(\[[^\]]*\])?\{[^}]*\})', tex_content)
        if match:
            insert_pos = match.end()
            return tex_content[:insert_pos] + self.CHINESE_PREAMBLE + tex_content[insert_pos:]

        return tex_content

    def remove_incompatible_packages(self, tex_content: str) -> str:
        """Remove packages that are incompatible with XeLaTeX."""
        # Remove breakurl package (not needed for XeLaTeX, causes conflicts)
        tex_content = re.sub(
            r'(^[ \t]*)\\usepackage\s*(\[[^\]]*\])?\s*\{breakurl\}',
            r'\1% \\usepackage{breakurl} % Removed for XeLaTeX compatibility',
            tex_content,
            flags=re.MULTILINE
        )

        # Remove inputenc package (not needed for XeLaTeX with UTF-8)
        tex_content = re.sub(
            r'(^[ \t]*)\\usepackage\s*(\[[^\]]*\])?\s*\{inputenc\}',
            r'\1% \\usepackage{inputenc} % Removed: XeLaTeX uses UTF-8 natively',
            tex_content,
            flags=re.MULTILINE
        )

        # Remove fontenc package (conflicts with fontspec in XeLaTeX)
        tex_content = re.sub(
            r'(^[ \t]*)\\usepackage\s*(\[[^\]]*\])?\s*\{fontenc\}',
            r'\1% \\usepackage{fontenc} % Removed: using fontspec for XeLaTeX',
            tex_content,
            flags=re.MULTILINE
        )

        return tex_content

    def apply_error_fix(self, tex_content: str, fix: ErrorFix) -> str:
        """Apply a specific error fix to the TeX content."""
        if fix.fix_type == "comment_package":
            tex_content = re.sub(
                rf'(^[ \t]*)\\usepackage\s*(\[[^\]]*\])?\s*\{{{fix.target}\}}',
                rf'\1% \\usepackage{{{fix.target}}} % Auto-fixed: {fix.description}',
                tex_content,
                flags=re.MULTILINE
            )
        elif fix.fix_type == "add_option":
            pattern_with_opts = rf'\\usepackage\[([^\]]*)\]\{{{fix.target}\}}'
            if re.search(pattern_with_opts, tex_content):
                tex_content = re.sub(
                    pattern_with_opts,
                    rf'\\usepackage[\1,{fix.replacement}]{{{fix.target}}}',
                    tex_content
                )
            else:
                pattern_no_opts = rf'\\usepackage\{{{fix.target}\}}'
                tex_content = re.sub(
                    pattern_no_opts,
                    rf'\\usepackage[{fix.replacement}]{{{fix.target}}}',
                    tex_content
                )
        elif fix.fix_type == "add_package":
            if f'\\usepackage{{{fix.target}}}' not in tex_content:
                match = re.search(r'(\\documentclass(\[[^\]]*\])?\{[^}]*\})', tex_content)
                if match:
                    insert_pos = match.end()
                    tex_content = tex_content[:insert_pos] + f'\n\\usepackage{{{fix.target}}}' + tex_content[insert_pos:]
        elif fix.fix_type == "replace":
            tex_content = re.sub(fix.target, fix.replacement, tex_content)

        return tex_content

    def try_fix_errors(self, log: str, work_dir: Path) -> bool:
        """Try to fix errors based on the compilation log."""
        fixes_applied = False

        for fix in self.KNOWN_FIXES:
            if re.search(fix.pattern, log, re.IGNORECASE):
                for pattern in ['*.tex', '*.sty', '*.cls']:
                    for file_path in work_dir.glob(pattern):
                        try:
                            content = file_path.read_text(encoding='utf-8', errors='replace')
                            new_content = self.apply_error_fix(content, fix)
                            if new_content != content:
                                file_path.write_text(new_content, encoding='utf-8')
                                fixes_applied = True
                        except Exception:
                            pass

        return fixes_applied

    def compile(
        self,
        tex_file: Path,
        output_dir: Optional[Path] = None,
        progress_callback: Optional[Callable[[str], None]] = None,
        runs: int = 3,
        auto_fix: bool = True
    ) -> CompileResult:
        """
        Compile a TeX file to PDF using XeLaTeX in Docker.

        Args:
            tex_file: Path to the main .tex file
            output_dir: Output directory for PDF (defaults to same as tex_file)
            progress_callback: Callback for progress updates
            runs: Number of compilation runs (for references)
            auto_fix: Automatically try to fix known errors and retry

        Returns:
            CompileResult with success status and PDF path
        """
        available, error_msg = self.is_available()
        if not available:
            return CompileResult(
                success=False,
                pdf_path=None,
                log="",
                error_message=error_msg
            )

        tex_file = Path(tex_file)
        if not tex_file.exists():
            return CompileResult(
                success=False,
                pdf_path=None,
                log="",
                error_message=f"TeX file not found: {tex_file}"
            )

        work_dir = tex_file.parent
        output_dir = output_dir or work_dir

        # Prepare output directory
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        # Pull Docker image if needed
        if progress_callback:
            progress_callback("Checking Docker image...")

        pull_result = self._pull_image_if_needed(progress_callback)
        if not pull_result[0]:
            return CompileResult(
                success=False,
                pdf_path=None,
                log=pull_result[1],
                error_message="Failed to pull Docker image"
            )

        all_logs = []
        fix_attempts = 0
        pdf_name = tex_file.stem + ".pdf"
        pdf_path = work_dir / pdf_name

        while True:
            for run_num in range(1, runs + 1):
                if progress_callback:
                    if fix_attempts > 0:
                        progress_callback(f"Compilation run {run_num}/{runs} (fix attempt {fix_attempts})...")
                    else:
                        progress_callback(f"Compilation run {run_num}/{runs}...")

                result = self._run_xelatex_docker(tex_file, work_dir)
                all_logs.append(f"=== Run {run_num} ===\n{result[1]}")

            # Check if PDF was generated - if so, consider it a success regardless of errors
            if pdf_path.exists():
                break

            # PDF not generated - try to auto-fix
            error_log = result[1]
            if auto_fix and fix_attempts < self.max_fix_attempts:
                if progress_callback:
                    progress_callback(f"Attempting auto-fix #{fix_attempts + 1}...")

                if self.try_fix_errors(error_log, work_dir):
                    fix_attempts += 1
                    if progress_callback:
                        progress_callback("Applied fixes, retrying compilation...")
                    continue
                else:
                    return CompileResult(
                        success=False,
                        pdf_path=None,
                        log='\n'.join(all_logs),
                        error_message=self._extract_error(error_log)
                    )
            else:
                return CompileResult(
                    success=False,
                    pdf_path=None,
                    log='\n'.join(all_logs),
                    error_message=self._extract_error(error_log)
                )

        # PDF exists - compilation successful
        if not pdf_path.exists():
            return CompileResult(
                success=False,
                pdf_path=None,
                log='\n'.join(all_logs),
                error_message="PDF file was not generated"
            )

        # Move PDF to output directory if different
        if output_dir != work_dir:
            final_pdf = output_dir / pdf_name
            shutil.copy2(pdf_path, final_pdf)
            pdf_path = final_pdf

        # Clean up auxiliary files
        self._cleanup(work_dir, tex_file.stem)

        return CompileResult(
            success=True,
            pdf_path=pdf_path,
            log='\n'.join(all_logs)
        )

    def _pull_image_if_needed(self, progress_callback: Optional[Callable[[str], None]] = None) -> Tuple[bool, str]:
        """Pull the Docker image if not already present."""
        # Check if image exists
        try:
            result = subprocess.run(
                [self.docker_path, "image", "inspect", self.DOCKER_IMAGE],
                capture_output=True,
                text=True,
                timeout=30
            )
            if result.returncode == 0:
                return True, "Image already exists"
        except Exception:
            pass

        # Pull the image
        if progress_callback:
            progress_callback(f"Pulling Docker image {self.DOCKER_IMAGE}...")

        try:
            result = subprocess.run(
                [self.docker_path, "pull", self.DOCKER_IMAGE],
                capture_output=True,
                text=True,
                timeout=600  # 10 minute timeout for pulling
            )
            return result.returncode == 0, result.stdout + result.stderr
        except subprocess.TimeoutExpired:
            return False, "Timeout while pulling Docker image"
        except Exception as e:
            return False, f"Error pulling Docker image: {str(e)}"

    def _run_xelatex_docker(self, tex_file: Path, work_dir: Path) -> Tuple[bool, str]:
        """Run xelatex in Docker container."""
        # Docker command to run xelatex
        # Mount the work directory to /workdir in the container
        cmd = [
            self.docker_path,
            "run",
            "--rm",
            "-v", f"{work_dir.absolute()}:/workdir",
            "-w", "/workdir",
            self.DOCKER_IMAGE,
            "xelatex",
            "-interaction=nonstopmode",
            "-file-line-error",
            tex_file.name
        ]

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=300  # 5 minute timeout
            )

            log = result.stdout + result.stderr
            success = result.returncode == 0

            return success, log

        except subprocess.TimeoutExpired:
            return False, "Compilation timed out after 5 minutes"
        except Exception as e:
            return False, f"Error running xelatex in Docker: {str(e)}"

    def _extract_error(self, log: str) -> str:
        """Extract the main error message from the log."""
        lines = log.split('\n')
        errors = []

        for i, line in enumerate(lines):
            if line.startswith('!') or 'Error:' in line or 'error:' in line:
                error_lines = lines[i:i+5]
                errors.append('\n'.join(error_lines))
                if len(errors) >= 3:
                    break

        if errors:
            return '\n---\n'.join(errors)

        return '\n'.join(lines[-20:])

    def _cleanup(self, work_dir: Path, base_name: str) -> None:
        """Clean up auxiliary files."""
        # Note: .bbl is NOT cleaned up - it contains bibliography content needed for references
        extensions = ['.aux', '.log', '.out', '.toc', '.lof', '.lot',
                      '.blg', '.nav', '.snm', '.vrb', '.fls',
                      '.fdb_latexmk', '.synctex.gz']

        for ext in extensions:
            aux_file = work_dir / (base_name + ext)
            if aux_file.exists():
                try:
                    aux_file.unlink()
                except Exception:
                    pass
