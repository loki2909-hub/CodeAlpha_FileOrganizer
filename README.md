# Smart File Organizer Pro

> **CodeAlpha Python Programming Internship — Task 3: Task Automation with Python Scripts**  
> **Official Core Requirement:** Move all `.jpg` files from a source folder to a new destination folder.

![Python](https://img.shields.io/badge/Python-3.11%2B%20(Tested%203.14.6)-3776AB?logo=python&logoColor=white)
![Dependencies](https://img.shields.io/badge/Runtime%20Deps-Stdlib%20Only-success)
![Tests](https://img.shields.io/badge/Tests-93%20Passed-brightgreen)
![Coverage](https://img.shields.io/badge/Line%20%7C%20Branch%20Coverage-90.29%25%20%7C%2087.05%25-blue)

Smart File Organizer Pro is a production-quality, standard-library-only Python CLI automation utility that reliably detects `.jpg` and `.jpeg` image files in a source directory and safely organizes them into a destination directory — complete with dry-run previews, collision-safe duplicate renaming, recursive traversal guards, metadata preservation, rotating file logs, TXT/CSV/JSON audit reports, and comprehensive automated tests.

---

## Features

- **JPG/JPEG Detection (Default):** Matches `.jpg` and `.jpeg` case-insensitively (`.JPG`, `.JPEG`, `.JpG`).
- **Safe, Non-Destructive Movement:**
  - Automatically creates the destination directory if missing.
  - Never overwrites existing files; resolves duplicate filenames intelligently (`sunset_beach_1.jpg`, `sunset_beach_2.jpg`, preserving extension case).
  - Atomic hard-link + unlink fast path; safe cross-device `O_EXCL` exclusive copy fallback with `shutil.disk_usage()` check, `shutil.copystat()` metadata preservation, byte-size verification, and rollback on failure.
  - Excludes destination directories nested inside source trees and skips directory symlinks by default to prevent infinite recursion or double-moving.
- **Execution Modes:** Normal execution, `--dry-run` preview, `--recursive`, `--verbose` (with per-file progress), and `--quiet`.
- **Optional File Filtering:** Custom `--extensions`, `--min-size`, `--max-size`, `--after`, and `--before` (date/ISO-8601).
- **Observability & Audit Reports:** Console logging (ANSI color when TTY-supported), rotating file logs (`logs/file_organizer.log`), and **TXT, CSV, and JSON** execution reports in `reports/` with home-directory path redaction (`~`).
- **Zero Runtime Dependencies:** Uses only the Python Standard Library.

---

## Technology Stack

- **Language:** Python 3.11+ (built and tested on **Python 3.14.6**)
- **Standard Library:** `pathlib`, `os`, `shutil`, `argparse`, `logging` (`RotatingFileHandler`), `dataclasses`, `enum`, `datetime`, `csv`, `json`, `re`, `time`
- **Dev / QA Tools:** `pytest`, `pytest-cov`, `ruff`, `mypy` (strict mode)

---

## Project Structure

```text
CodeAlpha_FileOrganizer/
├── src/
│   └── file_organizer/
│       ├── __init__.py       # Public package exports
│       ├── __main__.py       # Supports `python -m file_organizer`
│       ├── cli.py            # Argparse CLI, banner, progress & exit codes
│       ├── config.py         # Dataclasses, defaults, parsers & path redaction
│       ├── exceptions.py     # Custom exception hierarchy with exit codes
│       ├── filters.py        # Extension, size, and modification-date filters
│       ├── logger.py         # Console + rotating file logger
│       ├── mover.py          # Collision-safe atomic move & rollback engine
│       ├── organizer.py      # Context-managed workflow orchestrator
│       ├── reporter.py       # Summary formatter & TXT/CSV/JSON writers
│       └── scanner.py        # Safe os.scandir traversal & symlink/cycle guards
├── tests/
│   ├── conftest.py           # Shared fixtures (minimal valid JFIF generator)
│   ├── unit/                 # Config, filters, scanner, mover, logger, reporter
│   └── integration/          # End-to-end organizer & CLI tests
├── sample_data/
│   ├── input/                # Mixed JPG/JPEG, uppercase, spaces, Unicode, nested & non-JPG files
│   └── expected_output/      # Expected default (non-recursive) output files
├── docs/
│   ├── ARCHITECTURE.md
│   ├── PROJECT_REPORT.md
│   ├── TESTING_REPORT.md
│   ├── USER_GUIDE.md
│   └── INTERNSHIP_DELIVERABLES.md
├── logs/
│   └── .gitkeep
├── reports/
│   └── .gitkeep
├── .gitignore
├── main.py
├── pyproject.toml
├── requirements.txt
├── requirements-dev.txt
└── README.md
```

---

## Installation & Virtual Environment Setup

```powershell
# 1. Clone the repository
git clone https://github.com/loki2909-hub/CodeAlpha_FileOrganizer.git
cd CodeAlpha_FileOrganizer

# 2. Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Runtime requires zero third-party packages!
#    Optional: install dev/testing tools
pip install -r requirements-dev.txt
pip install --no-deps -e .
```

---

## Usage & CLI Examples

```powershell
# Display help and all options
python main.py --help

# Official CodeAlpha task: move .jpg/.jpeg files to a new destination folder
python main.py --source "sample_data/input" --destination "sample_data/output"

# Safe preview without creating folders or modifying any files
python main.py --source "sample_data/input" --destination "sample_data/output" --dry-run

# Recursive scan with duplicate filename protection
python main.py --source "photos" --destination "organized" --recursive

# Verbose mode with per-file progress and debug logs
python main.py --source "photos" --destination "organized" --recursive --verbose

# Filter by file size and modification date
python main.py --source "photos" --destination "recent_hd" --recursive --min-size 100KB --max-size 10MB --after 2026-01-01

# Custom extensions
python main.py --source "assets" --destination "png_assets" --extensions .png .webp

# Run as installed module
python -m file_organizer --source "input" --destination "output"
```

### Dry-Run Explanation

`--dry-run` executes the full scan, filter evaluation, and duplicate-name reservation logic in memory **without**:
- creating the destination directory,
- moving, copying, renaming, or deleting any files.

It prints the exact destination filenames (including `_1`, `_2` renames for duplicates) that a real execution would produce.

---

## Sample Execution Output

Actual output from running the recursive demo against a copy of `sample_data/input`:

```text
+--------------------------------------------------------------+
|          Smart File Organizer Pro  v1.0.0                  |
|      Safe, Automated JPG/JPEG File Organization Utility      |
+--------------------------------------------------------------+

INFO    | Starting EXECUTE scan | source=~/AppData/Local/Temp/codealpha_fo_demo/input_recursive | destination=~/AppData/Local/Temp/codealpha_fo_demo/output_recursive | recursive=True | extensions=.jpg, .jpeg
INFO    | Moved café_morning.jpg -> café_morning.jpg (3.04 KB)
INFO    | Moved city skyline.jpeg -> city skyline.jpeg (5.04 KB)
INFO    | Moved mountain_peak.JPG -> mountain_peak.JPG (12.04 KB)
INFO    | Moved portrait_photo.JPEG -> portrait_photo.JPEG (8.05 KB)
INFO    | Moved sunset_beach.jpg -> sunset_beach.jpg (2.04 KB)
INFO    | Moved forest_trail.jpg -> forest_trail.jpg (6.04 KB)
INFO    | Moved sunset_beach.jpg -> sunset_beach_1.jpg (4.06 KB) (renamed to avoid overwrite)

================================================================
Smart File Organizer Pro v1.0.0 - Execution Summary
================================================================
Timestamp          : 2026-12-21T13:47:48
Mode               : EXECUTE
Recursive          : Yes
Extensions         : .jpg, .jpeg
Source             : ~/AppData/Local/Temp/codealpha_fo_demo/input_recursive
Destination        : ~/AppData/Local/Temp/codealpha_fo_demo/output_recursive
----------------------------------------------------------------
Total Scanned      : 11
Matching Detected  : 7
Successfully Moved : 7
Skipped Files      : 4 (unrelated: 4, filtered: 0, symlinks: 0)
Duplicate Conflicts: 1
Failed Operations  : 0
Total Data Moved   : 40.32 KB
Execution Duration : 0.1024s
================================================================
```

---

## Testing & Verification

```powershell
# Run full unit + integration suite with branch coverage
pytest -v --cov=file_organizer --cov-branch --cov-report=term-missing

# Lint, strict type check, and bytecode compilation
ruff check src tests main.py
mypy src/file_organizer main.py
python -m compileall -q src tests main.py
```

Latest verified results (Python 3.14.6 on Windows):
- **Tests:** `93 passed, 0 failed` (`3.21s`)
- **Line coverage:** `90.29%` (`800 / 886` statements)
- **Branch coverage:** `87.05%` (`195 / 224` branches)
- **Combined (`coverage.py`):** `89.64%`
- **Ruff:** `All checks passed`
- **Mypy (strict):** `Success: no issues found in 12 source files`

See [docs/TESTING_REPORT.md](docs/TESTING_REPORT.md) for the full breakdown.

---

## Limitations

- Single-threaded sequential scanning and moving (more than sufficient for local desktop libraries, though huge network shares could benefit from parallel I/O).
- Hard-link atomic moves preserve full metadata on the same volume; cross-volume moves fall back to `O_EXCL` streaming copy + `shutil.copystat()`, which may not preserve OS-specific extended attributes/ACLs on every filesystem.
- No undo/rollback manifest command yet (reports contain full source/destination paths for manual restoration).

## Future Improvements

- Optional `--undo <report.json>` command to reverse a previous move batch.
- Content-hash (`SHA-256`) deduplication mode alongside filename collision handling.
- Date-based subfolder organization (`YYYY/MM/`) option while keeping flat JPG moves as default.
- Watch mode (`watchdog` or polling) for automatic real-time folder organization.
- Packaging as a standalone executable for non-technical users.

---

## License

MIT License — developed for the **CodeAlpha Python Programming Internship**.
