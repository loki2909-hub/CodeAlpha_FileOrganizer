# User Guide — Smart File Organizer Pro

## 1. Prerequisites

- Python **3.11 or higher** (built and verified on **Python 3.14.6**).
- No third-party runtime packages are required.

## 2. Installation & Virtual Environment

```powershell
# Navigate to the project folder
cd D:\CodeAlpha\CodeAlpha_FileOrganizer

# Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Optional: install development/test tools
pip install -r requirements-dev.txt
pip install --no-build-isolation --no-deps -e .
```

## 3. Basic Usage

### Move JPG/JPEG Files (Official CodeAlpha Task)
```powershell
python main.py --source "sample_data/input" --destination "sample_data/output"
```

This command:
1. Scans `sample_data/input` (non-recursive by default).
2. Detects `.jpg` and `.jpeg` files case-insensitively (`.JPG`, `.JPEG`, etc.).
3. Creates `sample_data/output` automatically if missing.
4. Safely moves matching files without overwriting duplicates.
5. Leaves unrelated files (`.txt`, `.csv`, `.png`, etc.) untouched.
6. Writes rotating logs to `logs/file_organizer.log` and TXT/CSV/JSON reports to `reports/`.

### Dry-Run Preview (Recommended First Step)
```powershell
python main.py --source "photos" --destination "organized" --dry-run
```
Shows exactly what would be moved and which duplicate names would be renamed, without creating directories or changing any files.

### Recursive Organization
```powershell
python main.py --source "photos" --destination "organized" --recursive
```
Scans nested subdirectories. If `--destination` is inside `--source` (e.g., `photos/organized`), the destination folder is automatically excluded so files are never processed twice.

### Verbose Progress Output
```powershell
python main.py --source "photos" --destination "organized" --recursive --verbose
```

## 4. Advanced Filtering

| Option | Example | Description |
| --- | --- | --- |
| `--extensions` | `--extensions .jpg .png` | Override default `.jpg .jpeg` filter |
| `--min-size` | `--min-size 100KB` | Inclusive minimum size (`B`, `KB`, `MB`, `GB`, `TB`) |
| `--max-size` | `--max-size 10MB` | Inclusive maximum size |
| `--after` | `--after 2026-01-01` | Modified on or after date (`YYYY-MM-DD` or ISO-8601) |
| `--before` | `--before 2026-12-31` | Modified on or before date (date-only includes full day) |

Example combining filters:
```powershell
python main.py --source "photos" --destination "large_2026_jpgs" --recursive --min-size 500KB --after 2026-01-01 --dry-run
```

## 5. Logging & Reports

| Flag | Description |
| --- | --- |
| `--log-dir PATH` | Custom folder for rotating log files (default: `logs`) |
| `--no-log-file` | Disable file logging |
| `--report-dir PATH` | Custom folder for execution reports (default: `reports`) |
| `--report-formats FMT...` | Select any of `txt`, `csv`, `json` (default: all three) |
| `--no-report` | Skip generating report files |
| `--quiet` | Suppress banner and informational console output |

## 6. Exit Codes

- `0` — Success (including empty source folders and dry-runs).
- `1` — One or more file operations or directory scans failed.
- `2` — Invalid CLI arguments, missing source, or unsafe source/destination paths.
- `3` — Permission denied or destination creation failure.
- `130` — Interrupted by user (`Ctrl+C`).
