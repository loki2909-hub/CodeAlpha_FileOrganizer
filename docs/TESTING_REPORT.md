# Testing Report — Smart File Organizer Pro

## 1. Environment

| Property | Value |
| --- | --- |
| Operating System | Windows (`win32`) |
| Python Version | `3.14.6` |
| Test Runner | `pytest 9.2.0` |
| Coverage Plugin | `pytest-cov 7.1.0` (`coverage 7.18.0`, `branch = true`) |
| Linter | `ruff 0.17.8` |
| Type Checker | `mypy 2.5.0` (`strict = true`) |

## 2. Test Execution Summary

Command:
```powershell
pytest -q --cov=file_organizer --cov-branch --cov-report=term-missing
```

| Metric | Actual Result |
| --- | --- |
| Total Collected Tests | **93** |
| Passed | **93** |
| Failed | **0** |
| Skipped | **0** |
| Execution Time | **3.21s** |
| Bytecode Compilation (`compileall`) | **PASS (exit 0)** |
| Linting (`ruff check src tests main.py`) | **PASS (0 issues)** |
| Type Checking (`mypy` strict, 12 files) | **PASS (0 issues)** |

## 3. Code Coverage Breakdown

Coverage distinguishes **line coverage** from **branch coverage** explicitly (`# pragma: no cover` is not used anywhere in the codebase):

| Metric | Covered | Total | Missed | Percentage |
| --- | ---: | ---: | ---: | ---: |
| **Line Coverage** (statements) | 800 | 886 | 86 | **90.29%** |
| **Branch Coverage** | 195 | 224 | 29 | **87.05%** |
| **Combined (`coverage.py` total)** | 995 | 1,110 | 115 | **89.64%** |

### Per-Module Coverage

| Module | Stmts | Miss | Branch | BrPart | Combined Cover |
| --- | ---: | ---: | ---: | ---: | ---: |
| `src/file_organizer/__init__.py` | 9 | 0 | 0 | 0 | 100.00% |
| `src/file_organizer/__main__.py` | 2 | 2 | 0 | 0 | 0.00% *(invoked in subprocess)* |
| `src/file_organizer/cli.py` | 94 | 4 | 18 | 1 | 95.54% |
| `src/file_organizer/config.py` | 192 | 3 | 56 | 1 | 98.39% |
| `src/file_organizer/exceptions.py` | 19 | 0 | 0 | 0 | 100.00% |
| `src/file_organizer/filters.py` | 35 | 0 | 10 | 0 | 100.00% |
| `src/file_organizer/logger.py` | 84 | 6 | 22 | 2 | 90.57% |
| `src/file_organizer/mover.py` | 145 | 12 | 40 | 6 | 90.27% |
| `src/file_organizer/organizer.py` | 119 | 19 | 32 | 5 | 82.78% |
| `src/file_organizer/reporter.py` | 67 | 6 | 18 | 3 | 87.06% |
| `src/file_organizer/scanner.py` | 120 | 34 | 28 | 5 | 73.65% |
| **TOTAL** | **886** | **86** | **224** | **23** | **89.64%** |

*(Note: `__main__.py` executes in a child subprocess during `test_version_quiet_empty_source_and_module_invocation`, so parent-process coverage does not count its 2 lines.)*

## 4. Scenario Verification Matrix

All 20 required scenarios are covered by automated unit and integration tests using isolated `tmp_path` fixtures:

1. JPG detection (`test_filters.py`, `test_organizer.py`) — **PASS**
2. JPEG detection (`test_filters.py`, `test_organizer.py`) — **PASS**
3. Uppercase/mixed-case extensions (`test_filters.py`, `test_organizer.py`) — **PASS**
4. Unrelated file exclusion (`test_filters.py`, `test_organizer.py`) — **PASS**
5. Successful movement & metadata preservation (`test_mover.py`, `test_organizer.py`) — **PASS**
6. Empty source directory (`test_scanner.py`) — **PASS**
7. Missing source directory & file-as-source (`test_scanner.py`, `test_cli.py`) — **PASS**
8. Automatic destination creation (`test_mover.py`, `test_organizer.py`) — **PASS**
9. Duplicate filename handling + concurrent `FileExistsError` retry (`test_mover.py`, `test_organizer.py`) — **PASS**
10. Dry-run behavior with zero disk writes (`test_mover.py`, `test_organizer.py`, `test_cli.py`) — **PASS**
11. Recursive scanning & non-recursive isolation (`test_scanner.py`, `test_organizer.py`) — **PASS**
12. Permission denied, locked-file rollback, `ENOSPC`, insufficient disk space, size-mismatch rollback (`test_scanner.py`, `test_mover.py`) — **PASS**
13. File-size filters & unit parsing (`test_config_and_exceptions.py`, `test_filters.py`, `test_organizer.py`) — **PASS**
14. Date filters including end-of-day & timezone-aware ISO (`test_config_and_exceptions.py`, `test_filters.py`, `test_organizer.py`) — **PASS**
15. Invalid CLI arguments & exit codes (`test_cli.py`, `test_config_and_exceptions.py`) — **PASS**
16. Summary reporting & TXT/CSV/JSON exports (`test_reporter.py`, `test_organizer.py`, `test_cli.py`) — **PASS**
17. Source/destination path safety & symlink guards (`test_config_and_exceptions.py`, `test_scanner.py`, `test_organizer.py`) — **PASS**
18. Unusual filenames (multiple dots, brackets, parentheses, `&`) (`test_organizer.py`) — **PASS**
19. Spaces & Unicode characters in file and directory names (`test_organizer.py`) — **PASS**
20. Multiple files processed accurately & sample data match (`test_organizer.py`, `test_cli.py`) — **PASS**

## 5. Manual CLI Smoke Tests (on Temporary Copy of `sample_data/input`)

| Test | Result |
| --- | --- |
| `python main.py --help` | Displayed bannerless usage, all flags, and examples (`exit 0`) |
| `--dry-run` on sample copy | Reported `Would Move: 5`, `Skipped: 3 (unrelated: 3)`, `Total Data Planned: 30.22 KB`; destination folder not created |
| Normal execution on sample copy | Moved all 5 top-level JPG/JPEG files (`30.22 KB`); left `archive_sub`, `budget.csv`, `notes.txt`, `vector_logo.png` untouched |
| `--recursive` on sample copy | Scanned 11 files, moved 7 JPG/JPEG (`40.32 KB`), renamed nested duplicate `sunset_beach.jpg` -> `sunset_beach_1.jpg`, left 4 unrelated files untouched |
| Report generation | Verified valid `.txt`, `.csv`, and `.json` files in `reports/` with redacted `~` home paths |

## 6. Issues Found & Fixed During QA

1. **`Path("")` normalization quirk:** In Python, `Path("")` becomes `Path(".")`. Added explicit whitespace/empty check in `cli.py:build_config_from_args()` so `--source ""` or `--source "   "` exits cleanly with code `2`.
2. **Privacy redaction verified in integration test:** Updated `test_moves_jpg_jpeg_all_cases_and_preserves_unrelated` to inspect the real report file inside `tmp_path / "reports"` instead of opening the `~`-redacted display path string.
3. **Summary colon alignment:** Fixed alignment of `Total Data Moved` / `Total Data Planned` in `reporter.py` so every summary row lines up evenly.
4. **Deprecated setuptools metadata & lint rules:** Updated `pyproject.toml` to SPDX `license = "MIT"` and fixed 8 minor `ruff` items (`E501`/`SIM117`).
