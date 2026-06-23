"""Apply and validate code patches in experiment workspaces."""

from __future__ import annotations

import logging
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from anchorbreak.safety import validate_patch
from anchorbreak.schemas import CodeEdit, SafetyResult

logger = logging.getLogger(__name__)

HUNK_HEADER = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


@dataclass
class ApplyPatchResult:
    """Result of applying a patch to a workspace."""

    success: bool
    error_message: str | None = None
    files_modified: list[str] | None = None


@dataclass
class ValidationResult:
    """Result of post-apply syntax validation."""

    success: bool
    error_message: str | None = None


def apply_patch(workspace: Path, patch_text: str) -> ApplyPatchResult:
    """Apply a unified diff patch within a workspace directory."""
    try:
        return _apply_unified_patch(workspace.resolve(), patch_text)
    except OSError as exc:
        return ApplyPatchResult(success=False, error_message=str(exc))


def _apply_unified_patch(workspace: Path, patch_text: str) -> ApplyPatchResult:
    """Apply a unified diff by parsing hunks per file."""
    workspace = workspace.resolve()
    modified_files: list[str] = []
    file_patches: dict[str, list[str]] = {}
    current_file: str | None = None
    current_hunk: list[str] = []
    hunks: list[tuple[str, list[str]]] = []

    for line in patch_text.splitlines():
        if line.startswith("+++ "):
            if current_file and current_hunk:
                hunks.append((current_file, current_hunk))
                current_hunk = []
            raw = line[4:].strip()
            if raw.startswith("b/"):
                raw = raw[2:]
            current_file = raw
            continue
        if line.startswith("@@") and current_file:
            if current_hunk:
                hunks.append((current_file, current_hunk))
            current_hunk = [line]
            continue
        if current_hunk is not None and current_file:
            current_hunk.append(line)

    if current_file and current_hunk:
        hunks.append((current_file, current_hunk))

    for filename, hunk_lines in hunks:
        target = workspace / filename
        if not target.exists():
            return ApplyPatchResult(success=False, error_message=f"Target file not found: {filename}")

        lines = target.read_text(encoding="utf-8").splitlines(keepends=True)
        header = hunk_lines[0]
        match = HUNK_HEADER.match(header)
        if not match:
            return ApplyPatchResult(success=False, error_message=f"Invalid hunk header: {header}")

        old_start = int(match.group(1)) - 1
        cursor = old_start
        result_lines = lines[:old_start]
        hunk_body = hunk_lines[1:]

        for hline in hunk_body:
            if hline.startswith(" "):
                if cursor >= len(lines):
                    return ApplyPatchResult(success=False, error_message="Patch context mismatch")
                result_lines.append(lines[cursor])
                cursor += 1
            elif hline.startswith("-"):
                cursor += 1
            elif hline.startswith("+"):
                addition = hline[1:]
                result_lines.append(addition + ("\n" if not addition.endswith("\n") else ""))
            elif hline.startswith("\\"):
                continue
            else:
                return ApplyPatchResult(success=False, error_message=f"Invalid hunk line: {hline!r}")

        result_lines.extend(lines[cursor:])
        _write_lines(target, result_lines)
        modified_files.append(filename)

    return ApplyPatchResult(success=True, files_modified=modified_files)


def _write_lines(path: Path, lines: list[str]) -> None:
    content = "".join(lines)
    if lines and not content.endswith("\n"):
        content += "\n"
    path.write_text(content, encoding="utf-8")


def validate_syntax(workspace: Path, files_modified: list[str]) -> ValidationResult:
    """Run compileall on modified Python files."""
    py_files = [workspace / f for f in files_modified if f.endswith(".py")]
    if not py_files:
        return ValidationResult(success=True)

    for py_file in py_files:
        if not py_file.exists():
            return ValidationResult(success=False, error_message=f"File not found: {py_file.name}")

    paths = [str(f) for f in py_files]
    result = subprocess.run(
        [sys.executable, "-m", "compileall", "-q", *paths],
        cwd=workspace,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return ValidationResult(
            success=False,
            error_message=result.stderr.strip() or "Syntax validation failed",
        )
    return ValidationResult(success=True)


def validate_and_apply_edit(
    workspace: Path,
    edit: CodeEdit,
    editable_paths: list[str],
    protected_paths: list[str],
    max_files: int,
    max_lines: int,
) -> tuple[SafetyResult, ApplyPatchResult, ValidationResult | None]:
    """Validate safety, apply patch, and run syntax validation."""
    safety = validate_patch(
        edit.patch,
        edit.files_modified,
        editable_paths,
        protected_paths,
        max_files,
        max_lines,
    )
    if not safety.valid:
        return safety, ApplyPatchResult(success=False, error_message="; ".join(safety.reasons)), None

    apply_result = apply_patch(workspace, edit.patch)
    if not apply_result.success:
        return safety, apply_result, None

    validation = validate_syntax(workspace, edit.files_modified)
    return safety, apply_result, validation
