# Project Report — Smart File Organizer Pro

## 1. Project Metadata

| Field | Details |
| --- | --- |
| Project Name | Smart File Organizer Pro |
| Internship Program | CodeAlpha — Python Programming Internship |
| Task | Task 3 — Task Automation with Python Scripts |
| Official Requirement | Move all `.jpg` files from a source folder to a new destination folder |
| Repository | `https://github.com/loki2909-hub/CodeAlpha_FileOrganizer` |
| Python Version | 3.14.6 (compatible with Python 3.11+) |
| Runtime Dependencies | Python Standard Library only (zero external packages) |

## 2. Problem Statement

Manually locating and moving image files (`.jpg`/`.jpeg`) out of cluttered download or project folders is repetitive, error-prone, and risks accidentally overwriting duplicate filenames or misplacing unrelated documents. Smart File Organizer Pro automates this task reliably via a safe, auditable, scriptable command-line utility.

## 3. Objectives Achieved

1. **Core Automation:** Detects `.jpg` and `.jpeg` files case-insensitively and moves them safely into an auto-created destination folder while leaving unrelated files untouched.
2. **Data Safety:** Prevents overwriting through unique filename generation (`_1`, `_2`, ...), atomic hard-link moves with `O_EXCL` cross-device fallback, disk-space checks, byte-size verification, and rollback on failure.
3. **Recursion & Path Protections:** Blocks identical source/destination paths, automatically skips destination trees nested inside source directories, avoids following directory symlinks recursively by default, and guards against cycles.
4. **Execution Flexibility:** Supports normal execution, dry-run previews, recursive scanning, verbose progress output, quiet mode, and optional filtering by extension, file size, and modification date.
5. **Auditability:** Produces console logs (optional ANSI color), rotating file logs, and structured TXT/CSV/JSON reports with user-home path redaction (`~`).
6. **Engineering Quality:** Modular package layout, frozen dataclasses, custom exception hierarchy with mapped CLI exit codes, strict `mypy` type checking, `ruff` linting, and 93 automated unit/integration tests.

## 4. Technical Architecture Summary

The package lives under `src/file_organizer/` and separates concerns into 11 cohesive modules (`config`, `exceptions`, `filters`, `scanner`, `mover`, `logger`, `reporter`, `organizer`, `cli`, `__main__`, `__init__`), invoked via `main.py`, `python -m file_organizer`, or the `file-organizer` console script. See [ARCHITECTURE.md](ARCHITECTURE.md) for the full design and flowchart.

## 5. Verification Highlights

Executed on **Windows with Python 3.14.6**:
- `pytest -q --cov=file_organizer --cov-branch`: **93 passed, 0 failed** (`3.21s`)
- **Line coverage:** `90.29%` (`800 / 886` statements)
- **Branch coverage:** `87.05%` (`195 / 224` branches)
- **Combined (`coverage.py`):** `89.64%`
- `ruff check src tests main.py`: **All checks passed**
- `mypy src/file_organizer main.py` (strict): **Success: no issues found in 12 source files**
- `python -m compileall -q src tests main.py`: **Exit code 0**
- Verified real CLI dry-run, normal non-recursive run (5 moved, 3 unrelated preserved), and recursive run with duplicate filename renaming (`sunset_beach.jpg` -> `sunset_beach_1.jpg`, 7 moved, 4 unrelated preserved).

## 6. Conclusion

Smart File Organizer Pro fulfills the CodeAlpha Task 3 core automation requirement completely and extends it with production-grade safety, observability, filtering, testing, and documentation suitable for real-world local use.
